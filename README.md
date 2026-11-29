# telegram-bot-mcp

Security-first, single-user **Telegram Bot MCP server** designed for **Google Antigravity** and Gemini agents.

Supports Telegram's modern Bot API capabilities:
- **Rich Message Formatting (`sendRichMessage`):** Full Markdown & HTML formatting up to **32,768 characters** per message (headings, lists, tables, code blocks, spoilers, collapsible quotes, math formulas, and native RTL support).
- **Single-Call Automatic Streaming (`telegram_stream_message`):** Pass the full Markdown message in **one** MCP tool call; the server slices it on word/line boundaries, animates progressive drafts over a reused keep-alive HTTP connection (`sendRichMessageDraft`), and persists the final message with `sendRichMessage`.
- **Threaded Bot Chats (`createForumTopic` & `message_thread_id`):** Create, rename, close, reopen, and delete topics right inside your private chat with the bot (requires **Threaded Mode** enabled in `@BotFather`), and route messages, files, and updates per thread.
- **Strict single-user private-chat auth:** Only accepts private messages where both `from.id` and `chat.id` match `TELEGRAM_ALLOWED_USER_ID`. All other chats/users are silently ignored.
- **Persistent `update_id` cursor:** Tracks the last processed update in `~/.config/telegram-bot-mcp/state.json` (mode `0600`) so cron/polling runs never process the same message twice.
- **Zero secrets in `mcp_config.json`:** Loads credentials from a local `.env` file (`chmod 600`) via `TELEGRAM_ENV_FILE`.

## Exposed MCP Tools

| Tool | Description |
| :--- | :--- |
| `telegram_get_bot_info` | Calls `getMe` to verify connectivity and check whether `has_topics_enabled` is active. |
| `telegram_send_rich_message` | Sends a Telegram Rich Message (`sendRichMessage`) using full Markdown or HTML (up to 32,768 chars, supports `message_thread_id`, `is_rtl`). |
| `telegram_send_message` | Sends a message (defaults to Rich Markdown; also supports `rich_html`, `MarkdownV2`, `HTML`, or plain text) with `message_thread_id`. |
| `telegram_stream_message` | Accepts a full Markdown message in one call, automatically animates progressive drafts (`sendRichMessageDraft`), and persists the final message (`sendRichMessage`). |
| `telegram_create_topic` | Creates a new topic (`createForumTopic`) in your private bot chat and returns its `message_thread_id`. |
| `telegram_edit_topic` | Renames or updates the icon of an existing topic (`editForumTopic`). |
| `telegram_close_topic` | Closes an open topic (`closeForumTopic`). |
| `telegram_reopen_topic` | Reopens a closed topic (`reopenForumTopic`). |
| `telegram_delete_topic` | Deletes a topic and its messages (`deleteForumTopic`). |
| `telegram_get_topic_icon_stickers` | Lists custom emoji stickers usable as topic icons (`getForumTopicIconStickers`). |
| `telegram_get_updates` | Fetches unread private messages (with `message_thread_id` & `is_topic_message`) since the last check. |
| `telegram_wait_for_reply` | Optionally sends a Rich Markdown prompt and long-polls for your reply (supports `message_thread_id`). |
| `telegram_send_document` | Uploads and sends a local file to the authorized user (supports `message_thread_id`). |

## Enable Threaded Bot Chats in Telegram

To use `telegram_create_topic` in your private chat with your bot:
1. Open `@BotFather` in Telegram.
2. Run `/mybots` → select your bot → **Bot Settings** → **Threaded Mode** (or **Topics**) → **Turn On**.
3. Call `telegram_get_bot_info` to confirm `has_topics_enabled: true`.

## Deployment Modes

This repository supports **two ways** to run the Telegram Bot MCP server:

1. **Local Python Server (stdio — root directory):** Best for local machine usage with file uploads (`telegram_send_document`), persistent `update_id` cursor, and single-call animated streaming (`telegram_stream_message`).
2. **Cloudflare Worker (Streamable HTTP — [`worker/`](./worker/README.md)):** Serverless, always-online remote MCP server over HTTPS with `telegram_send_in_new_thread` for one-call threaded digests (e.g., daily job news).

### Quick Start — Cloudflare Worker (Remote Streamable HTTP)

```bash
cd worker
npm install
npx wrangler deploy
npx wrangler secret put TELEGRAM_BOT_TOKEN
npx wrangler secret put TELEGRAM_ALLOWED_USER_ID
npx wrangler secret put MCP_AUTH_TOKEN
```

Then add to `~/.gemini/config/mcp_config.json` (`chmod 600`):

```json
{
  "mcpServers": {
    "telegram-bot-cf": {
      "url": "https://<your-worker>.workers.dev/mcp/<YOUR_MCP_AUTH_TOKEN>"
    }
  }
}
```

See [`worker/README.md`](./worker/README.md) for full deployment, `Authorization: Bearer` header usage, `curl` tests, and tool details.

---

## Setup (Local Python stdio)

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
