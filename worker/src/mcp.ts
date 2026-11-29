/**
 * Model Context Protocol (MCP) Streamable HTTP JSON-RPC 2.0 handler.
 */

import { TelegramBotClient } from "./telegram";

export interface JsonRpcRequest {
  jsonrpc: "2.0";
  id?: string | number | null;
  method: string;
  params?: Record<string, unknown>;
}

export interface JsonRpcResponse {
  jsonrpc: "2.0";
  id: string | number | null;
  result?: unknown;
  error?: {
    code: number;
    message: string;
    data?: unknown;
  };
}

const SUPPORTED_PROTOCOL_VERSIONS = new Set(["2025-06-18", "2025-03-26", "2024-11-05"]);

const SERVER_INFO = {
  name: "telegram-bot-mcp-worker",
  version: "1.0.0",
};

const SERVER_INSTRUCTIONS =
  "Cloudflare Worker Telegram Bot MCP server with Rich Markdown and Threaded Topics support. " +
  "Use telegram_send_in_new_thread to create a new topic thread and send a formatted message in one step " +
  "(great for daily job news or standalone updates). Use telegram_create_topic + telegram_send_rich_message " +
  "or telegram_send_message when continuing an existing thread via message_thread_id.";

export const MCP_TOOLS = [
  {
    name: "telegram_get_bot_info",
    description:
      "Verify bot connectivity and return bot details (including whether threaded topics mode is enabled).",
    inputSchema: {
      type: "object",
      properties: {},
      additionalProperties: false,
    },
  },
  {
    name: "telegram_send_in_new_thread",
    description:
      "Create a brand-new Telegram topic/thread in your private bot chat and send a Rich Markdown message inside it in one call. Ideal for daily job news digests or fresh conversations.",
    inputSchema: {
      type: "object",
      properties: {
        topic_name: {
          type: "string",
          description: "Title for the new Telegram thread/topic (1-128 chars).",
        },
        text: {
          type: "string",
          description:
            "Message content (defaults to Telegram Rich Markdown: **bold**, headings, lists, tables, links).",
        },
        icon_color: {
          type: "string",
          enum: ["blue", "yellow", "purple", "green", "pink", "red"],
          description: "Optional topic icon color.",
        },
        icon_custom_emoji_id: {
          type: "string",
          description: "Optional custom emoji ID from telegram_get_topic_icon_stickers.",
        },
        parse_mode: {
          type: "string",
          enum: ["rich", "rich_html", "MarkdownV2", "HTML", ""],
          description: 'Formatting mode (default: "rich" for Telegram Rich Markdown).',
        },
        is_rtl: {
          type: "boolean",
          description: "Set true for right-to-left text (e.g., Persian/Arabic).",
        },
        disable_notification: {
          type: "boolean",
          description: "Send silently if true.",
        },
      },
      required: ["topic_name", "text"],
      additionalProperties: false,
    },
  },
  {
    name: "telegram_create_topic",
    description:
      "Create a new threaded topic (createForumTopic) in your private bot chat and return its message_thread_id.",
    inputSchema: {
      type: "object",
      properties: {
        name: {
          type: "string",
          description: "Topic title (1-128 characters).",
        },
        icon_color: {
          type: "string",
          enum: ["blue", "yellow", "purple", "green", "pink", "red"],
          description: "Optional topic icon color.",
        },
        icon_custom_emoji_id: {
          type: "string",
          description: "Optional custom emoji ID from telegram_get_topic_icon_stickers.",
        },
      },
      required: ["name"],
      additionalProperties: false,
    },
  },
  {
    name: "telegram_send_rich_message",
    description:
      "Send a Telegram Rich Message (up to 32,768 chars) with full Markdown or HTML formatting (headings, lists, tables, code blocks, RTL).",
    inputSchema: {
      type: "object",
      properties: {
        markdown: { type: "string", description: "Rich Markdown content." },
        html: {
          type: "string",
          description: "Rich HTML content (provide either markdown or html, not both).",
        },
        message_thread_id: {
          type: "integer",
          description: "Optional topic/thread ID for threaded bot chats.",
        },
        is_rtl: { type: "boolean", description: "Set true for right-to-left languages." },
        skip_entity_detection: {
          type: "boolean",
          description: "Disable automatic URL/email/hashtag detection.",
        },
        reply_to_message_id: {
          type: "integer",
          description: "Optional Telegram message ID to reply to.",
        },
        disable_notification: { type: "boolean", description: "Send silently if true." },
      },
      additionalProperties: false,
    },
  },
  {
    name: "telegram_send_message",
    description:
      'Send a Telegram message to the authorized user. Defaults to Telegram Rich Markdown (parse_mode="rich").',
    inputSchema: {
      type: "object",
      properties: {
        text: { type: "string", description: "Message text to send." },
        parse_mode: {
          type: "string",
          enum: ["rich", "rich_html", "MarkdownV2", "HTML", ""],
          description: 'Default "rich".',
        },
        message_thread_id: {
          type: "integer",
          description: "Optional topic/thread ID for threaded bot chats.",
        },
        is_rtl: { type: "boolean", description: "Set true for right-to-left text." },
        reply_to_message_id: {
          type: "integer",
          description: "Optional Telegram message ID to reply to.",
        },
        disable_notification: { type: "boolean", description: "Send silently if true." },
      },
      required: ["text"],
      additionalProperties: false,
    },
  },
  {
    name: "telegram_edit_topic",
    description: "Rename or update the icon of an existing topic in your private bot chat.",
    inputSchema: {
      type: "object",
      properties: {
        message_thread_id: { type: "integer", description: "Topic/thread ID to edit." },
        name: { type: "string", description: "New topic title (0-128 chars)." },
        icon_custom_emoji_id: {
          type: "string",
          description: 'New custom emoji ID, or "" to remove the icon.',
        },
      },
      required: ["message_thread_id"],
      additionalProperties: false,
    },
  },
  {
    name: "telegram_close_topic",
    description: "Close an open topic in your private bot chat.",
    inputSchema: {
      type: "object",
      properties: {
        message_thread_id: { type: "integer", description: "Topic/thread ID to close." },
      },
      required: ["message_thread_id"],
      additionalProperties: false,
    },
  },
  {
    name: "telegram_reopen_topic",
    description: "Reopen a closed topic in your private bot chat.",
    inputSchema: {
      type: "object",
      properties: {
        message_thread_id: { type: "integer", description: "Topic/thread ID to reopen." },
      },
      required: ["message_thread_id"],
      additionalProperties: false,
    },
  },
  {
    name: "telegram_delete_topic",
    description: "Delete a topic and all its messages in your private bot chat.",
    inputSchema: {
      type: "object",
      properties: {
        message_thread_id: { type: "integer", description: "Topic/thread ID to delete." },
      },
      required: ["message_thread_id"],
      additionalProperties: false,
    },
  },
  {
    name: "telegram_get_topic_icon_stickers",
    description: "List custom emoji stickers allowed as topic icons.",
    inputSchema: {
      type: "object",
      properties: {},
      additionalProperties: false,
    },
  },
  {
    name: "telegram_send_document",
    description:
      "Send a general file/document (PDF, music/audio MP3/WAV, ZIP, CSV, Markdown, JSON, images, etc.) via Telegram Bot API sendDocument (up to 50 MB). Provide exactly one of: document_url (public HTTP/HTTPS URL, with automatic Worker fetch fallback), content_base64 (base64-encoded binary + filename), content_text (plain/UTF-8 text + filename), or file_id (existing Telegram file_id). Optionally pass message_thread_id or new_thread_name to post into a thread.",
    inputSchema: {
      type: "object",
      properties: {
        document_url: {
          type: "string",
          description: "Public HTTP/HTTPS URL of the file to send (e.g., PDF, MP3, ZIP).",
        },
        content_base64: {
          type: "string",
          description:
            "Base64-encoded binary file content (optional data: URI prefix allowed). Requires filename.",
        },
        content_text: {
          type: "string",
          description:
            "UTF-8 text file content (e.g., Markdown, CSV, JSON, HTML, code). Defaults to filename 'document.txt' if omitted.",
        },
        file_id: {
          type: "string",
          description: "Existing Telegram file_id to resend without re-uploading.",
        },
        filename: {
          type: "string",
          description:
            "Filename with extension (e.g., 'report.pdf', 'song.mp3', 'jobs.md'). Required for content_base64.",
        },
        mime_type: {
          type: "string",
          description:
            "Optional MIME type (e.g., 'application/pdf', 'audio/mpeg', 'text/markdown').",
        },
        caption: {
          type: "string",
          description: "Optional document caption (up to 1024 characters).",
        },
        parse_mode: {
          type: "string",
          enum: ["HTML", "MarkdownV2", ""],
          description: "Optional parse_mode for caption formatting.",
        },
        message_thread_id: {
          type: "integer",
          description: "Optional existing topic/thread ID to send the document into.",
        },
        new_thread_name: {
          type: "string",
          description:
            "Optional title to create a brand-new Telegram topic/thread and send the document inside it (ignored if message_thread_id is provided).",
        },
        icon_color: {
          type: "string",
          enum: ["blue", "yellow", "purple", "green", "pink", "red"],
          description: "Optional icon color when creating a new thread via new_thread_name.",
        },
        reply_to_message_id: {
          type: "integer",
          description: "Optional Telegram message ID to reply to.",
        },
        disable_content_type_detection: {
          type: "boolean",
          description:
            "Disables automatic server-side content type detection for uploaded files.",
        },
        disable_notification: {
          type: "boolean",
          description: "Send silently if true.",
        },
      },
      additionalProperties: false,
    },
  },
  {
    name: "telegram_get_updates",
    description:
      "Fetch recent private messages from the authorized Telegram user (optionally filtered by message_thread_id).",
    inputSchema: {
      type: "object",
      properties: {
        limit: { type: "integer", description: "Max updates to fetch (1-100, default 20)." },
        offset: {
          type: "integer",
          description: "Optional Telegram update_id offset (pass last_update_id + 1).",
        },
        message_thread_id: {
          type: "integer",
          description: "Optional topic/thread ID to filter matching messages.",
        },
      },
      additionalProperties: false,
    },
  },
] as const;

async function executeTool(
  client: TelegramBotClient,
  name: string,
  args: Record<string, unknown>
): Promise<unknown> {
  switch (name) {
    case "telegram_get_bot_info":
      return await client.getMe();

    case "telegram_send_in_new_thread": {
      const topicName = String(args.topic_name ?? "");
      const text = String(args.text ?? "");
      const topic = await client.createForumTopic({
        name: topicName,
        icon_color: args.icon_color as string | number | undefined,
        icon_custom_emoji_id: args.icon_custom_emoji_id as string | undefined,
      });
      const threadId = topic.message_thread_id as number;
      const mode = String(args.parse_mode ?? "rich").trim().toLowerCase();

      let messages;
      if (mode === "rich" || mode === "rich_markdown" || mode === "markdown") {
        messages = await client.sendRichMessage({
          markdown: text,
          message_thread_id: threadId,
          is_rtl: Boolean(args.is_rtl),
          disable_notification: Boolean(args.disable_notification),
        });
      } else if (mode === "rich_html") {
        messages = await client.sendRichMessage({
          html: text,
          message_thread_id: threadId,
          is_rtl: Boolean(args.is_rtl),
          disable_notification: Boolean(args.disable_notification),
        });
      } else {
        messages = await client.sendMessage({
          text,
          parse_mode: String(args.parse_mode ?? ""),
          message_thread_id: threadId,
          disable_notification: Boolean(args.disable_notification),
        });
      }

      return {
        ok: true,
        topic,
        message_thread_id: threadId,
        chunks_sent: messages.length,
        messages,
      };
    }

    case "telegram_create_topic":
      return await client.createForumTopic({
        name: String(args.name ?? ""),
        icon_color: args.icon_color as string | number | undefined,
        icon_custom_emoji_id: args.icon_custom_emoji_id as string | undefined,
      });

    case "telegram_send_rich_message": {
      const messages = await client.sendRichMessage({
        markdown: args.markdown as string | undefined,
        html: args.html as string | undefined,
        message_thread_id: args.message_thread_id as number | undefined,
        is_rtl: Boolean(args.is_rtl),
        skip_entity_detection: Boolean(args.skip_entity_detection),
        reply_to_message_id: args.reply_to_message_id as number | undefined,
        disable_notification: Boolean(args.disable_notification),
      });
      return { ok: true, chunks_sent: messages.length, messages };
    }

    case "telegram_send_message": {
      const text = String(args.text ?? "");
      const mode = String(args.parse_mode ?? "rich").trim().toLowerCase();
      let messages;
      if (mode === "rich" || mode === "rich_markdown" || mode === "markdown") {
        messages = await client.sendRichMessage({
          markdown: text,
          message_thread_id: args.message_thread_id as number | undefined,
          is_rtl: Boolean(args.is_rtl),
          reply_to_message_id: args.reply_to_message_id as number | undefined,
          disable_notification: Boolean(args.disable_notification),
        });
      } else if (mode === "rich_html") {
        messages = await client.sendRichMessage({
          html: text,
          message_thread_id: args.message_thread_id as number | undefined,
          is_rtl: Boolean(args.is_rtl),
          reply_to_message_id: args.reply_to_message_id as number | undefined,
          disable_notification: Boolean(args.disable_notification),
        });
      } else {
        messages = await client.sendMessage({
          text,
          parse_mode: String(args.parse_mode ?? ""),
          message_thread_id: args.message_thread_id as number | undefined,
          reply_to_message_id: args.reply_to_message_id as number | undefined,
          disable_notification: Boolean(args.disable_notification),
        });
      }
      return { ok: true, chunks_sent: messages.length, messages };
    }

    case "telegram_edit_topic": {
      const threadId = Number(args.message_thread_id);
      const ok = await client.editForumTopic({
        message_thread_id: threadId,
        name: args.name as string | undefined,
        icon_custom_emoji_id: args.icon_custom_emoji_id as string | undefined,
      });
      return { ok, message_thread_id: threadId };
    }

    case "telegram_close_topic": {
      const threadId = Number(args.message_thread_id);
      return { ok: await client.closeForumTopic(threadId), message_thread_id: threadId };
    }

    case "telegram_reopen_topic": {
      const threadId = Number(args.message_thread_id);
      return { ok: await client.reopenForumTopic(threadId), message_thread_id: threadId };
    }

    case "telegram_delete_topic": {
      const threadId = Number(args.message_thread_id);
      return { ok: await client.deleteForumTopic(threadId), message_thread_id: threadId };
    }

    case "telegram_get_topic_icon_stickers": {
      const stickers = await client.getForumTopicIconStickers();
      return { count: stickers.length, stickers };
    }

    case "telegram_send_document": {
      let threadId = args.message_thread_id as number | undefined;
      let createdTopic: Record<string, unknown> | undefined;
      if (threadId === undefined && typeof args.new_thread_name === "string" && args.new_thread_name.trim()) {
        createdTopic = await client.createForumTopic({
          name: args.new_thread_name,
          icon_color: args.icon_color as string | number | undefined,
        });
        threadId = createdTopic.message_thread_id as number;
      }

      const result = await client.sendDocument({
        document_url: args.document_url as string | undefined,
        file_id: args.file_id as string | undefined,
        content_base64: args.content_base64 as string | undefined,
        content_text: args.content_text as string | undefined,
        filename: args.filename as string | undefined,
        mime_type: args.mime_type as string | undefined,
        caption: args.caption as string | undefined,
        parse_mode: args.parse_mode as string | undefined,
        message_thread_id: threadId,
        reply_to_message_id: args.reply_to_message_id as number | undefined,
        disable_content_type_detection: Boolean(args.disable_content_type_detection),
        disable_notification: Boolean(args.disable_notification),
      });

      return createdTopic ? { ...result, topic: createdTopic } : result;
    }

    case "telegram_get_updates":
      return await client.getUpdates({
        limit: args.limit as number | undefined,
        offset: args.offset as number | undefined,
        message_thread_id: args.message_thread_id as number | undefined,
      });

    default:
      throw new Error(`Unknown tool: ${name}`);
  }
}

export async function handleJsonRpcMessage(
  msg: JsonRpcRequest,
  client: TelegramBotClient
): Promise<JsonRpcResponse | null> {
  // JSON-RPC notifications have no `id` and expect no response body.
  const isNotification = msg.id === undefined;
  const id = msg.id ?? null;

  if (msg.jsonrpc !== "2.0" || typeof msg.method !== "string") {
    return {
      jsonrpc: "2.0",
      id,
      error: { code: -32600, message: "Invalid JSON-RPC 2.0 request" },
    };
  }

  if (msg.method === "notifications/initialized" || msg.method === "notifications/cancelled") {
    return null;
  }

  if (msg.method === "ping") {
    return isNotification ? null : { jsonrpc: "2.0", id, result: {} };
  }

  if (msg.method === "initialize") {
    const requestedVersion =
      typeof msg.params?.protocolVersion === "string" ? msg.params.protocolVersion : "2025-03-26";
    const protocolVersion = SUPPORTED_PROTOCOL_VERSIONS.has(requestedVersion)
      ? requestedVersion
      : "2025-03-26";

    return {
      jsonrpc: "2.0",
      id,
      result: {
        protocolVersion,
        capabilities: {
          tools: { listChanged: false },
        },
        serverInfo: SERVER_INFO,
        instructions: SERVER_INSTRUCTIONS,
      },
    };
  }

  if (msg.method === "tools/list") {
    return {
      jsonrpc: "2.0",
      id,
      result: { tools: MCP_TOOLS },
    };
  }

  if (msg.method === "tools/call") {
    const toolName = typeof msg.params?.name === "string" ? msg.params.name : "";
    const toolArgs = (
      msg.params?.arguments && typeof msg.params.arguments === "object"
        ? msg.params.arguments
        : {}
    ) as Record<string, unknown>;

    if (!toolName) {
      return {
        jsonrpc: "2.0",
        id,
        error: { code: -32602, message: "Missing required parameter: name" },
      };
    }

    try {
      const data = await executeTool(client, toolName, toolArgs);
      return {
        jsonrpc: "2.0",
        id,
        result: {
          content: [
            {
              type: "text",
              text: JSON.stringify(data, null, 2),
            },
          ],
          structuredContent: data,
          isError: false,
        },
      };
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      return {
        jsonrpc: "2.0",
        id,
        result: {
          content: [{ type: "text", text: `Error: ${message}` }],
          isError: true,
        },
      };
    }
  }

  if (isNotification) return null;

  return {
    jsonrpc: "2.0",
    id,
    error: { code: -32601, message: `Method not found: ${msg.method}` },
  };
}
