# Bot Extractor Pro
Arabic-first Telegram bot for public GitHub repository discovery and source inspection.

## Requirements
- Python 3.11+
- Telegram bot token from BotFather
- GitHub token optional (recommended for higher API limits)

## Setup
1. Copy `.env.example` to `.env` and fill in `BOT_TOKEN`.
2. Install: `python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt`
3. Run: `python main.py`

## Important hosting note
This starter includes a local deployment-manager foundation and SSH/server preflight guidance. It does not execute arbitrary uploaded projects automatically. Before enabling deployments, configure an isolated runner (separate unprivileged OS user/container, resource limits, per-project directories, and secret handling). Never run untrusted ZIP contents as root.

## Features
- Arabic inline-button menu
- Public GitHub repository search
- Repository metadata/tree/language/README inspection
- ZIP static inspection with archive path and size limits
- Public Telegram username information only when Bot API permits
- Local server preflight and project-management menu placeholders

Command detection is best-effort static analysis; dynamically registered commands may not be detected.
