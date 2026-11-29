# AGENTS.md — telegram-bot-mcp-worker

## Overview
Cloudflare Worker implementation of a single-user **Telegram Bot MCP server** over **Streamable HTTP** (JSON-RPC 2.0). Exposes Telegram Rich Messages (`sendRichMessage`), Threaded Topics (`createForumTopic` + `message_thread_id`), and a single-call `telegram_send_in_new_thread` tool.

## Tech Stack
- **Runtime:** Cloudflare Workers (TypeScript, Wrangler v4)
- **Transport:** MCP Streamable HTTP (`POST /mcp` with `Authorization: Bearer <MCP_AUTH_TOKEN>` or `POST /mcp/<MCP_AUTH_TOKEN>`)

## Structure
```text
telegram-bot-mcp-worker/
├── wrangler.toml
├── package.json
├── tsconfig.json
├── src/
│   ├── index.ts     # Worker fetch handler, auth, CORS, Streamable HTTP routing
│   ├── mcp.ts       # MCP JSON-RPC 2.0 methods (initialize, tools/list, tools/call)
│   └── telegram.ts  # Telegram Bot API client (rich messages, topics, single-user auth)
└── AGENTS.md
```

## Commands
```bash
npm install
npm run typecheck
npx wrangler deploy
```

## Secrets (Cloudflare Worker Secrets — never commit)
- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_ALLOWED_USER_ID`
- `MCP_AUTH_TOKEN`
