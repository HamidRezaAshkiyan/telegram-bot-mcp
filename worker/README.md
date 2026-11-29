# Telegram Bot MCP — Cloudflare Worker (Streamable HTTP)

Serverless, single-user **Telegram Bot MCP server** deployed on **Cloudflare Workers** over **MCP Streamable HTTP** (JSON-RPC 2.0).

Supports:
- **One-call new-thread messaging (`telegram_send_in_new_thread`):** Creates a brand-new topic in your private bot chat and posts a Rich Markdown message inside it in a single MCP tool call (ideal for daily digests, job news, or standalone updates).
- **Telegram Rich Messages (`sendRichMessage`):** Full Markdown & HTML formatting up to 32,768 characters per chunk (headings, lists, tables, code blocks, RTL) with automatic plain-text fallback.
- **Threaded Bot Chats (`createForumTopic` & `message_thread_id`):** Create, rename, close, reopen, and delete topics right inside your private chat with the bot.
- **Constant-time authentication:** Every `/mcp` request is verified against `MCP_AUTH_TOKEN` using `crypto.subtle.timingSafeEqual`, plus single-user private-chat filtering on `getUpdates`.

---

## Prerequisites

1. **Node.js 18+** and a **Cloudflare account** logged in via Wrangler (`npx wrangler login`).
2. A **Telegram Bot Token** from `@BotFather` with **Threaded Mode** enabled:
   - Open `@BotFather` → `/mybots` → select your bot → **Bot Settings** → **Threaded Mode** (or **Topics**) → **Turn On**.
3. Your numeric **Telegram User ID** (e.g., from `@userinfobot`).

---

## Deploy to Cloudflare Workers

```bash
cd worker
npm install
npm run typecheck
npx wrangler deploy
```

Generate a strong `MCP_AUTH_TOKEN` and upload all three required secrets to Cloudflare:

```bash
# Generate a 64-char hex auth token
openssl rand -hex 32

# Upload secrets to Cloudflare (interactive prompts)
npx wrangler secret put TELEGRAM_BOT_TOKEN
npx wrangler secret put TELEGRAM_ALLOWED_USER_ID
npx wrangler secret put MCP_AUTH_TOKEN
```

> **Never** put tokens in `wrangler.toml` or commit `.dev.vars`.

---

## Connect to Google Antigravity / Gemini

Add the deployed Streamable HTTP endpoint to `~/.gemini/config/mcp_config.json` (restrict file permissions with `chmod 600 ~/.gemini/config/mcp_config.json`):

```json
{
  "mcpServers": {
    "telegram-bot-cf": {
      "url": "https://<your-worker>.workers.dev/mcp/<YOUR_MCP_AUTH_TOKEN>"
    }
  }
}
```

Reload MCP servers in **Additional Options (...) > MCP Servers** (or start a new session).

### Alternative: `Authorization: Bearer` Header

For MCP clients that support custom headers (or direct HTTP calls), point at `/mcp` and pass `Authorization: Bearer <YOUR_MCP_AUTH_TOKEN>`:

```bash
curl -sS -X POST "https://<your-worker>.workers.dev/mcp" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <YOUR_MCP_AUTH_TOKEN>" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```

---

## Quick Verification with `curl`

```bash
# 1. Health check (public, no auth required)
curl -sS "https://<your-worker>.workers.dev/health"

# 2. Send a message in a brand-new Telegram thread
curl -sS -X POST "https://<your-worker>.workers.dev/mcp/<YOUR_MCP_AUTH_TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{
    "jsonrpc": "2.0",
    "id": 1,
    "method": "tools/call",
    "params": {
      "name": "telegram_send_in_new_thread",
      "arguments": {
        "topic_name": "Daily Job News",
        "icon_color": "blue",
        "text": "## Today'\''s Jobs\n\n- **Senior .NET Engineer** — Berlin (Visa Sponsored)"
      }
    }
  }'
```

---

## Exposed MCP Tools

| Tool | Description |
| :--- | :--- |
| `telegram_get_bot_info` | Calls `getMe` to verify connectivity and check whether `has_topics_enabled` is active. |
| `telegram_send_in_new_thread` | Creates a new topic and sends a Rich Markdown/HTML message inside it in one call. |
| `telegram_create_topic` | Creates a new topic (`createForumTopic`) and returns its `message_thread_id`. |
| `telegram_send_rich_message` | Sends a Telegram Rich Message (`sendRichMessage`, Markdown or HTML, up to 32,768 chars). |
| `telegram_send_message` | Sends a message (defaults to Rich Markdown; also supports `rich_html`, `MarkdownV2`, `HTML`, or plain text). |
| `telegram_edit_topic` | Renames or changes the icon of an existing topic (`editForumTopic`). |
| `telegram_close_topic` | Closes an open topic (`closeForumTopic`). |
| `telegram_reopen_topic` | Reopens a closed topic (`reopenForumTopic`). |
| `telegram_delete_topic` | Deletes a topic and its messages (`deleteForumTopic`). |
| `telegram_get_topic_icon_stickers` | Lists custom emoji stickers allowed as topic icons. |
| `telegram_send_document` | Sends any file (PDF, MP3/WAV, ZIP, CSV, Markdown, etc.) via `document_url`, `content_base64`, `content_text`, or `file_id`, into an existing or new thread. |
| `telegram_get_updates` | Fetches recent private messages from the authorized user (with optional `message_thread_id` filter). |

---

## Local Development

```bash
cp .dev.vars.example .dev.vars
chmod 600 .dev.vars
# Fill in TELEGRAM_BOT_TOKEN, TELEGRAM_ALLOWED_USER_ID, and MCP_AUTH_TOKEN
npm run dev
```
