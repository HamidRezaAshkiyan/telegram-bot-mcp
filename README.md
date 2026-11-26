# telegram-bot-mcp

Security-first, single-user **Telegram Bot MCP server** designed for **Google Antigravity** and Gemini agents.

Lets your AI agents read private messages from you on Telegram, reply back, wait for your input mid-task, send files, and combine with other MCPs (like Notion) or scheduled automations (cronjobs).

## Features

- **Strict single-user private-chat auth:** Only accepts private messages where both `from.id` and `chat.id` match `TELEGRAM_ALLOWED_USER_ID`. All other chats/users are silently ignored.
- **Persistent `update_id` cursor:** Tracks the last processed update in `~/.config/telegram-bot-mcp/state.json` (mode `0600`) so cron/polling runs never process the same message twice.
- **Auto-chunking & Markdown fallback:** Automatically splits replies longer than Telegram's 4096-character limit and falls back to plain text if Markdown escaping fails.
- **Optional proxy support:** Supports HTTP and SOCKS5 proxies via `TELEGRAM_PROXY_URL`.
- **Zero secrets in `mcp_config.json`:** Loads credentials from a local `.env` file (`chmod 600`) via `TELEGRAM_ENV_FILE`.

## Exposed MCP Tools

| Tool | Description |
| :--- | :--- |
| `telegram_get_bot_info` | Calls `getMe` to verify connectivity and return bot details. |
| `telegram_send_message` | Sends a message to the authorized user (auto-chunked > 4096 chars). |
| `telegram_get_updates` | Fetches unread private messages from the authorized user since the last check. |
| `telegram_wait_for_reply` | Optionally sends a prompt and long-polls until the authorized user replies. |
| `telegram_send_document` | Uploads and sends a local file to the authorized user. |

## Setup

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e .

cp .env.example .env
chmod 600 .env
# Edit .env with your TELEGRAM_BOT_TOKEN and TELEGRAM_ALLOWED_USER_ID
```

## Connect to Google Antigravity

Add to `~/.gemini/config/mcp_config.json`:

```json
{
  "mcpServers": {
    "telegram-bot": {
      "command": "/absolute/path/to/telegram-bot-mcp/.venv/bin/python",
      "args": ["-m", "telegram_bot_mcp"],
      "env": {
        "TELEGRAM_ENV_FILE": "/absolute/path/to/telegram-bot-mcp/.env"
      }
    }
  }
}
```

## Run Tests

```bash
.venv/bin/python -m unittest discover -s tests -v
```
