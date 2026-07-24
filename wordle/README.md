# Wordle — Unlimited

A Wordle-style word game hosted at `/wordle` on the same nginx server as the alik-test site.

## Features

- Unlimited games — play as many times as you want
- Random 5-letter word each round
- Physical and on-screen keyboard
- Standard Wordle scoring (green / yellow / gray)
- Dark theme, mobile-friendly

## Local preview

```bash
cd wordle
python3 -m http.server 8080
```

Open http://localhost:8080/wordle/ if served from repo root, or http://localhost:8080/ if run from inside `wordle/`.

## Deploy to AWS (3.126.91.15)

Deployment uses GitHub Actions over SSH. Add these repository secrets under **Settings → Secrets → Actions**:

| Secret | Example value |
|--------|----------------|
| `SSH_HOST` | `3.126.91.15` |
| `SSH_USER` | `ubuntu` (or your EC2 user) |
| `SSH_PRIVATE_KEY` | Contents of your `.pem` private key |
| `SSH_DEPLOY_PATH` | `/var/www/html` (nginx document root; sibling to `alik-test/`) |

After secrets are configured, push to `master` or run **Deploy Wordle** manually from the Actions tab.

The workflow copies the `wordle/` folder to `$SSH_DEPLOY_PATH/wordle/` so the game is available at:

```
http://3.126.91.15/wordle/
```

### nginx

If the default nginx root already serves `/alik-test/`, no extra config is needed — `/wordle/` works as a sibling directory. Example layout:

```
/var/www/html/
  alik-test/
  wordle/
```

If you use a custom root, set `SSH_DEPLOY_PATH` to match.
