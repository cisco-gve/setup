#!/usr/bin/env python3
"""Monitor a static web page and alert when its content changes."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Iterable
from urllib.parse import urljoin, urlparse

import requests

DEFAULT_URL = "http://3.126.91.15/alik-test/"
DEFAULT_STATE_FILE = Path(__file__).resolve().parent / "state.json"
REQUEST_TIMEOUT = 30
USER_AGENT = "alik-page-monitor/1.0 (+https://github.com/cisco-gve/setup)"
FETCH_URL_RE = re.compile(r"""fetch\s*\(\s*['"]([^'"]+)['"]""")


class AssetLinkParser(HTMLParser):
    """Collect same-origin assets linked from HTML."""

    def __init__(self, base_url: str) -> None:
        super().__init__()
        self.base_url = base_url
        self.assets: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag not in {"link", "script", "img"}:
            return

        attr_map = {name: value for name, value in attrs if value}
        href = attr_map.get("href") or attr_map.get("src")
        if not href:
            return

        if tag == "link" and attr_map.get("rel", "").lower() != "stylesheet":
            return

        absolute = urljoin(self.base_url, href)
        if _is_same_origin(self.base_url, absolute):
            self.assets.append(absolute)


@dataclass
class ResourceSnapshot:
    url: str
    status_code: int
    sha256: str
    size_bytes: int


@dataclass
class PageSnapshot:
    checked_at: str
    page_url: str
    resources: list[ResourceSnapshot]

    @property
    def combined_hash(self) -> str:
        digest = hashlib.sha256()
        for resource in sorted(self.resources, key=lambda item: item.url):
            digest.update(resource.url.encode("utf-8"))
            digest.update(resource.sha256.encode("utf-8"))
        return digest.hexdigest()


def _is_same_origin(base_url: str, candidate_url: str) -> bool:
    base = urlparse(base_url)
    candidate = urlparse(candidate_url)
    return base.scheme == candidate.scheme and base.netloc == candidate.netloc


def _normalize_url(url: str) -> str:
    parsed = urlparse(url)
    path = parsed.path or "/"
    if not path.endswith("/") and "." not in Path(path).name:
        path = f"{path}/"
    return parsed._replace(path=path, fragment="").geturl()


def _discover_fetch_urls(page_url: str, *sources: str) -> list[str]:
    discovered: list[str] = []
    for source in sources:
        for match in FETCH_URL_RE.finditer(source):
            absolute = urljoin(page_url, match.group(1))
            if _is_same_origin(page_url, absolute):
                discovered.append(absolute)
    return discovered


def _extra_monitor_urls(page_url: str) -> list[str]:
    raw = os.environ.get("MONITOR_EXTRA_URLS", "").strip()
    if not raw:
        return []
    urls: list[str] = []
    for item in raw.split(","):
        candidate = item.strip()
        if not candidate:
            continue
        absolute = urljoin(page_url, candidate)
        if _is_same_origin(page_url, absolute):
            urls.append(absolute)
    return urls


def _fetch_resource(session: requests.Session, url: str) -> tuple[ResourceSnapshot, bytes]:
    response = session.get(
        url,
        timeout=REQUEST_TIMEOUT,
        headers={"Cache-Control": "no-cache", "Pragma": "no-cache"},
    )
    content = response.content
    snapshot = ResourceSnapshot(
        url=url,
        status_code=response.status_code,
        sha256=hashlib.sha256(content).hexdigest(),
        size_bytes=len(content),
    )
    return snapshot, content


def collect_snapshot(session: requests.Session, page_url: str) -> PageSnapshot:
    page_url = _normalize_url(page_url)
    page_response = session.get(
        page_url,
        timeout=REQUEST_TIMEOUT,
        headers={"Cache-Control": "no-cache", "Pragma": "no-cache"},
    )
    page_response.raise_for_status()
    page_content = page_response.content
    page = ResourceSnapshot(
        url=page_url,
        status_code=page_response.status_code,
        sha256=hashlib.sha256(page_content).hexdigest(),
        size_bytes=len(page_content),
    )

    parser = AssetLinkParser(page_url)
    parser.feed(page_response.text)

    asset_urls = sorted(set(parser.assets))
    resources_by_url: dict[str, ResourceSnapshot] = {page_url: page}
    js_sources: list[str] = []

    for asset_url in asset_urls:
        if asset_url == page_url:
            continue
        resource, content = _fetch_resource(session, asset_url)
        resources_by_url[asset_url] = resource
        if asset_url.endswith(".js"):
            js_sources.append(content.decode("utf-8", errors="replace"))

    discovered_urls = _discover_fetch_urls(page_url, page_response.text, *js_sources)
    discovered_urls.extend(_extra_monitor_urls(page_url))

    for api_url in sorted(set(discovered_urls)):
        if api_url in resources_by_url:
            continue
        resource, _content = _fetch_resource(session, api_url)
        resources_by_url[api_url] = resource

    return PageSnapshot(
        checked_at=datetime.now(timezone.utc).isoformat(),
        page_url=page_url,
        resources=sorted(resources_by_url.values(), key=lambda item: item.url),
    )


def load_state(path: Path) -> dict | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def save_state(path: Path, snapshot: PageSnapshot) -> None:
    payload = {
        "checked_at": snapshot.checked_at,
        "page_url": snapshot.page_url,
        "combined_hash": snapshot.combined_hash,
        "resources": [asdict(resource) for resource in snapshot.resources],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _resource_changes(previous: dict, current: PageSnapshot) -> list[str]:
    previous_by_url = {item["url"]: item for item in previous.get("resources", [])}
    changes: list[str] = []

    for resource in current.resources:
        old = previous_by_url.get(resource.url)
        if old is None:
            changes.append(f"added: {resource.url} ({resource.size_bytes} bytes)")
        elif old.get("sha256") != resource.sha256:
            old_size = old.get("size_bytes", "?")
            changes.append(
                f"changed: {resource.url} "
                f"({old_size} -> {resource.size_bytes} bytes)"
            )

    current_urls = {resource.url for resource in current.resources}
    for url, old in previous_by_url.items():
        if url not in current_urls:
            changes.append(f"removed: {url}")

    return changes


def build_change_message(previous: dict, current: PageSnapshot) -> str:
    changes = _resource_changes(previous, current)
    lines = [
        "Page change detected",
        f"URL: {current.page_url}",
        f"Checked at: {current.checked_at}",
        f"Previous hash: {previous.get('combined_hash', 'unknown')}",
        f"Current hash: {current.combined_hash}",
        "",
        "Changed resources:",
    ]
    lines.extend(f"- {change}" for change in changes)
    return "\n".join(lines)


def notify_webhook(webhook_url: str, message: str, page_url: str) -> None:
    payload = {
        "text": message,
        "content": message,
        "page_url": page_url,
        "source": "alik-page-monitor",
    }
    response = requests.post(webhook_url, json=payload, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()


def notify_ntfy(topic: str, message: str, title: str) -> None:
    server = os.environ.get("NTFY_SERVER", "https://ntfy.sh").rstrip("/")
    headers = {"Title": title[:250], "Priority": "high", "Tags": "warning,rotating_light"}
    response = requests.post(
        f"{server}/{topic}",
        data=message.encode("utf-8"),
        headers=headers,
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()


def notify_github_issue(repo: str, title: str, body: str, token: str) -> None:
    api_url = f"https://api.github.com/repos/{repo}/issues"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    response = requests.post(
        api_url,
        headers=headers,
        json={"title": title, "body": body, "labels": ["page-monitor", "alert"]},
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()


def send_notifications(message: str, page_url: str) -> list[str]:
    sent: list[str] = []
    errors: list[str] = []

    webhook_url = os.environ.get("WEBHOOK_URL", "").strip()
    if webhook_url:
        try:
            notify_webhook(webhook_url, message, page_url)
            sent.append("webhook")
        except requests.RequestException as exc:
            errors.append(f"webhook failed: {exc}")

    ntfy_topic = os.environ.get("NTFY_TOPIC", "").strip()
    if ntfy_topic:
        try:
            notify_ntfy(ntfy_topic, message, "Alik test page changed")
            sent.append("ntfy")
        except requests.RequestException as exc:
            errors.append(f"ntfy failed: {exc}")

    github_repo = os.environ.get("GITHUB_REPOSITORY", "").strip()
    github_token = os.environ.get("GITHUB_TOKEN", "").strip()
    if github_repo and github_token:
        try:
            notify_github_issue(
                github_repo,
                f"Page change detected: {page_url}",
                message,
                github_token,
            )
            sent.append("github_issue")
        except requests.RequestException as exc:
            errors.append(f"github_issue failed: {exc}")

    for error in errors:
        print(f"WARNING: {error}", file=sys.stderr)

    return sent


def run(page_url: str, state_file: Path, initialize: bool) -> int:
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})

    snapshot = collect_snapshot(session, page_url)
    previous = load_state(state_file)

    if initialize:
        save_state(state_file, snapshot)
        print(f"Initialized baseline for {page_url}")
        print(f"Combined hash: {snapshot.combined_hash}")
        print(f"Tracked resources: {len(snapshot.resources)}")
        return 0

    if previous is None:
        save_state(state_file, snapshot)
        print(f"Initialized baseline for {page_url}")
        print(f"Combined hash: {snapshot.combined_hash}")
        print(f"Tracked resources: {len(snapshot.resources)}")
        return 0

    if snapshot.combined_hash == previous.get("combined_hash"):
        print(f"No changes detected for {page_url}")
        print(f"Combined hash: {snapshot.combined_hash}")
        return 0

    message = build_change_message(previous, snapshot)
    print(message)

    sent = send_notifications(message, page_url)
    if sent:
        print(f"Notifications sent via: {', '.join(sent)}")
    else:
        print(
            "WARNING: Change detected but no notification channel configured. "
            "Set WEBHOOK_URL, NTFY_TOPIC, or run in GitHub Actions with GITHUB_TOKEN.",
            file=sys.stderr,
        )

    if initialize or os.environ.get("AUTO_UPDATE_BASELINE", "true").lower() == "true":
        save_state(state_file, snapshot)
        print("Baseline updated.")

    return 2


def parse_args(argv: Iterable[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--url",
        default=os.environ.get("MONITOR_URL", DEFAULT_URL),
        help="Page URL to monitor",
    )
    parser.add_argument(
        "--state-file",
        type=Path,
        default=Path(os.environ.get("STATE_FILE", DEFAULT_STATE_FILE)),
        help="JSON file used to store the last known page snapshot",
    )
    parser.add_argument(
        "--init-only",
        action="store_true",
        help="Only initialize the baseline without sending notifications",
    )
    return parser.parse_args(argv)


def main(argv: Iterable[str] | None = None) -> int:
    args = parse_args(argv)
    return run(args.url, args.state_file, initialize=args.init_only)


if __name__ == "__main__":
    raise SystemExit(main())
