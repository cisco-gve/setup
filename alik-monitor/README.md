# Alik Test Page Monitor

A lightweight cloud agent that watches the static page at [http://3.126.91.15/alik-test/](http://3.126.91.15/alik-test/) and alerts you when its content changes.

## What it monitors

The monitor fetches:

- The main HTML page
- Same-origin CSS and JavaScript files linked from that page
- Same-origin images referenced in `<img>` tags (e.g. `images/owner.png`)
- Same-origin API endpoints loaded via `fetch()` in JavaScript (e.g. `api/content.php` for prices and services)

It stores a SHA-256 fingerprint of all tracked resources. When any resource changes, you receive an alert with **before → after** details for services, prices, blog posts, and other text content.

## Run locally

```bash
cd alik-monitor
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Create the initial baseline
python monitor.py --init-only

# Check for changes
python monitor.py
```

## Notification options

Configure at least one channel so you are informed when a change is detected.

| Channel | Environment variable | Notes |
|---------|---------------------|-------|
| Webhook | `WEBHOOK_URL` | Works with Slack, Discord, Teams, or any HTTP endpoint |
| ntfy.sh | `NTFY_TOPIC` | Simple push notifications; subscribe at [ntfy.sh](https://ntfy.sh) |
| GitHub Issue | Automatic in Actions | Created when `GITHUB_TOKEN` is available |

Copy `config.example.env` and export the variables you need:

```bash
export WEBHOOK_URL="https://hooks.slack.com/services/..."
# or
export NTFY_TOPIC="your-unique-topic-name"
```

## Cloud deployment (GitHub Actions)

This repository includes a scheduled workflow at `.github/workflows/alik-page-monitor.yml` that:

1. Runs every 30 minutes
2. Compares the live page against `alik-monitor/state.json`
3. Sends alerts when content changes
4. Commits an updated baseline after a detected change

### Setup

1. Merge this branch into `master`.
2. In your GitHub repository, go to **Settings → Secrets and variables → Actions**.
3. Add one or more secrets:
   - `WEBHOOK_URL` — optional webhook for Slack/Discord/custom alerts
   - `NTFY_TOPIC` — optional ntfy.sh topic name
   - `NTFY_SERVER` — optional custom ntfy server (defaults to `https://ntfy.sh`)
4. Enable GitHub Actions for the repository if not already enabled.
5. Trigger the workflow manually once via **Actions → Alik Page Monitor → Run workflow** to initialize the baseline.

After setup, you will be notified whenever the page content changes.

## Manual trigger

You can also run the workflow on demand from the GitHub Actions tab using **workflow_dispatch**.

## Exit codes

| Code | Meaning |
|------|---------|
| `0` | No change (or baseline initialized) |
| `2` | Change detected |

## Files

| File | Purpose |
|------|---------|
| `monitor.py` | Core monitoring and notification logic |
| `state.json` | Stored baseline fingerprint (updated after changes) |
| `requirements.txt` | Python dependencies |
| `config.example.env` | Example environment configuration |
