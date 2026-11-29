# AGENTS.md — telegram-bot-mcp

## Overview
Security-first, single-user Telegram Bot MCP server (`MCPServer` over stdio) for Google Antigravity and Gemini agents. Supports Telegram Rich Messages (`sendRichMessage`), threaded bot chats / forum topics (`createForumTopic` + `message_thread_id`), persistent `update_id` cursor tracking, interactive reply waiting, and file uploads.

## Tech Stack & Requirements
- **Language / Runtime:** Python 3.11+
- **Dependencies:** `mcp>=2.0.0`, `httpx[socks]>=0.27.0`, `python-dotenv>=1.0.0`
- **Transport:** MCP stdio (`python -m telegram_bot_mcp`)

## Repository Structure
```text
telegram-bot-mcp/
├── pyproject.toml
├── .env.example
├── src/telegram_bot_mcp/
│   ├── __init__.py
│   ├── __main__.py        # stdio entry point
│   ├── config.py          # Env / .env loader & validation
│   ├── telegram_client.py # Bot API wrapper (rich messages, single-call streaming, topics, auth, state)
│   └── server.py          # MCPServer tool definitions (13 tools)
├── tests/
│   └── test_telegram_mcp.py
└── worker/                # Cloudflare Worker (TypeScript, Streamable HTTP MCP, 11 tools)
    ├── wrangler.toml
    ├── package.json
    ├── tsconfig.json
    ├── .dev.vars.example
    ├── README.md
    ├── AGENTS.md
    └── src/
        ├── index.ts       # Worker fetch handler, constant-time auth, CORS, Streamable HTTP
        ├── mcp.ts         # JSON-RPC 2.0 MCP methods & tool definitions
        └── telegram.ts    # Telegram Bot API client (rich messages, topics, single-user auth)
```

## Development & Test Commands
```bash
# Install editable
python3.12 -m venv .venv
.venv/bin/pip install -e .

# Run unit tests
.venv/bin/python -m unittest discover -s tests -v
```

## Security Invariants
- Never commit `.env` or any bot tokens.
- Never relax `is_authorized_message()` — both `chat.type == "private"` and `from.id == chat.id == TELEGRAM_ALLOWED_USER_ID` must hold.
- Keep `httpx`/`httpcore` loggers at `WARNING` so request URLs containing the bot token are never logged.
- Keep `state.json` permissions restricted (`0600`).
