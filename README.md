# Cloud AI

Private Telegram chat bot for an Anthropic-compatible API.

## Setup

Use Python 3.10+ and install dependencies in a virtual environment:

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
```

Set environment variables locally: BOT_TOKEN, OWNER_ID, ANTHROPIC_BASE_URL, CLAUDE_MODEL, CLAUDE_KEYS (JSON object mapping names to keys). Never commit credentials. Use the provider's documented endpoint and model identifier.

Run `python bot.py`. Send `/start` in a private Telegram chat. API selection and conversation history are in memory and reset on restart. This version does not execute shell commands, render video, or perform self-updates.
