/**
 * Telegram Bot API client for Cloudflare Workers.
 * Single-user private chat auth, Rich Messages (sendRichMessage), and Threaded Topics (createForumTopic).
 */

export const MAX_MESSAGE_LENGTH = 4096;
export const MAX_RICH_MESSAGE_LENGTH = 32768;

export const TOPIC_ICON_COLORS: Record<string, number> = {
  blue: 7322096, // 0x6FB9F0
  yellow: 16766590, // 0xFFD67E
  purple: 13338331, // 0xCB86DB
  green: 9367192, // 0x8EEE98
  pink: 16749490, // 0xFF93B2
  red: 16478047, // 0xFB6F5F
};

const VALID_TOPIC_ICON_COLOR_INTS = new Set<number>(Object.values(TOPIC_ICON_COLORS));

export interface TelegramConfig {
  botToken: string;
  allowedUserId: number;
  apiBaseUrl?: string;
}

export interface SentMessageInfo {
  message_id: number;
  message_thread_id?: number;
  date?: number;
  length: number;
  format: string;
}

export function resolveTopicIconColor(color?: string | number | null): number | undefined {
  if (color === undefined || color === null || color === "") {
    return undefined;
  }
  let resolved: number;
  if (typeof color === "string") {
    const key = color.trim().toLowerCase();
    if (key in TOPIC_ICON_COLORS) {
      return TOPIC_ICON_COLORS[key];
    }
    const parsed = Number(key);
    if (!Number.isInteger(parsed)) {
      throw new Error(
        `Invalid icon_color "${color}". Use one of: ${Object.keys(TOPIC_ICON_COLORS).join(", ")}.`
      );
    }
    resolved = parsed;
  } else {
    resolved = color;
  }

  if (!VALID_TOPIC_ICON_COLOR_INTS.has(resolved)) {
    throw new Error(
      `Invalid icon_color ${resolved}. Must be one of: ${Object.keys(TOPIC_ICON_COLORS).join(", ")}.`
    );
  }
  return resolved;
}

export function chunkText(text: string, maxLen: number = MAX_MESSAGE_LENGTH): string[] {
  if (!text) return [""];
  if (text.length <= maxLen) return [text];

  const chunks: string[] = [];
  let remaining = text;
  while (remaining.length > 0) {
    if (remaining.length <= maxLen) {
      chunks.push(remaining);
      break;
    }
    let splitAt = remaining.lastIndexOf("\n", maxLen);
    if (splitAt < Math.floor(maxLen / 2)) {
      splitAt = remaining.lastIndexOf(" ", maxLen);
    }
    if (splitAt <= 0) {
      splitAt = maxLen;
    }
    const part = remaining.slice(0, splitAt).trimEnd();
    if (part) chunks.push(part);
    remaining = remaining.slice(splitAt).trimStart();
  }
  return chunks.length > 0 ? chunks : [""];
}

export function isAuthorizedMessage(
  message: Record<string, unknown>,
  allowedUserId: number
): boolean {
  const sender = (message.from ?? {}) as Record<string, unknown>;
  const chat = (message.chat ?? {}) as Record<string, unknown>;
  return (
    chat.type === "private" &&
    sender.id === allowedUserId &&
    chat.id === allowedUserId
  );
}

export class TelegramBotClient {
  private readonly baseUrl: string;
  private readonly allowedUserId: number;

  constructor(config: TelegramConfig) {
    if (!config.botToken?.trim()) {
      throw new Error("TELEGRAM_BOT_TOKEN is not configured.");
    }
    if (!Number.isInteger(config.allowedUserId) || config.allowedUserId <= 0) {
      throw new Error("TELEGRAM_ALLOWED_USER_ID must be a positive integer.");
    }
    const apiBase = (config.apiBaseUrl ?? "https://api.telegram.org").replace(/\/+$/, "");
    this.baseUrl = `${apiBase}/bot${config.botToken.trim()}`;
    this.allowedUserId = config.allowedUserId;
  }

  private async request<T = unknown>(
    method: string,
    payload: Record<string, unknown> = {}
  ): Promise<T> {
    const resp = await fetch(`${this.baseUrl}/${method}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    const body = (await resp.json().catch(() => null)) as
      | { ok?: boolean; result?: T; description?: string; error_code?: number }
      | null;

    if (!body || !body.ok) {
      const code = body?.error_code ?? resp.status;
      const desc = body?.description ?? `HTTP ${resp.status}`;
      throw new Error(`Telegram API error (${code}): ${desc}`);
    }
    return body.result as T;
  }

  private async requestMultipart<T = unknown>(
    method: string,
    formData: FormData
  ): Promise<T> {
    const resp = await fetch(`${this.baseUrl}/${method}`, {
      method: "POST",
      body: formData,
    });

    const body = (await resp.json().catch(() => null)) as
      | { ok?: boolean; result?: T; description?: string; error_code?: number }
      | null;

    if (!body || !body.ok) {
      const code = body?.error_code ?? resp.status;
      const desc = body?.description ?? `HTTP ${resp.status}`;
      throw new Error(`Telegram API error (${code}): ${desc}`);
    }
    return body.result as T;
  }

  async getMe(): Promise<Record<string, unknown>> {
    const info = await this.request<Record<string, unknown>>("getMe");
    return {
      id: info.id,
      username: info.username,
      first_name: info.first_name,
      has_topics_enabled: info.has_topics_enabled ?? false,
      allows_users_to_create_topics: info.allows_users_to_create_topics ?? false,
      can_read_all_group_messages: info.can_read_all_group_messages ?? false,
    };
  }

  async sendRichMessage(opts: {
    markdown?: string;
    html?: string;
    message_thread_id?: number;
    is_rtl?: boolean;
    skip_entity_detection?: boolean;
    reply_to_message_id?: number;
    disable_notification?: boolean;
    fallback_to_plain?: boolean;
  }): Promise<SentMessageInfo[]> {
    const hasMarkdown = opts.markdown !== undefined && opts.markdown !== null;
    const hasHtml = opts.html !== undefined && opts.html !== null;
    if (hasMarkdown === hasHtml) {
      throw new Error("Provide exactly one of 'markdown' or 'html'.");
    }

    const content = hasMarkdown ? opts.markdown! : opts.html!;
    const chunks = chunkText(content, MAX_RICH_MESSAGE_LENGTH);
    const sent: SentMessageInfo[] = [];
    const fallback = opts.fallback_to_plain ?? true;

    for (let idx = 0; idx < chunks.length; idx++) {
      const chunk = chunks[idx];
      const richMessage: Record<string, unknown> = hasMarkdown
        ? { markdown: chunk }
        : { html: chunk };
      if (opts.is_rtl) richMessage.is_rtl = true;
      if (opts.skip_entity_detection) richMessage.skip_entity_detection = true;

      const payload: Record<string, unknown> = {
        chat_id: this.allowedUserId,
        rich_message: richMessage,
        disable_notification: Boolean(opts.disable_notification),
      };
      if (opts.message_thread_id !== undefined) {
        payload.message_thread_id = opts.message_thread_id;
      }
      if (opts.reply_to_message_id !== undefined && idx === 0) {
        payload.reply_parameters = { message_id: opts.reply_to_message_id };
      }

      try {
        const result = await this.request<Record<string, unknown>>("sendRichMessage", payload);
        sent.push({
          message_id: result.message_id as number,
          message_thread_id: result.message_thread_id as number | undefined,
          date: result.date as number | undefined,
          length: chunk.length,
          format: hasMarkdown ? "rich_markdown" : "rich_html",
        });
      } catch (err) {
        if (!fallback) throw err;
        const plainResults = await this.sendMessage({
          text: chunk,
          parse_mode: "",
          message_thread_id: opts.message_thread_id,
          reply_to_message_id: idx === 0 ? opts.reply_to_message_id : undefined,
          disable_notification: opts.disable_notification,
        });
        sent.push(...plainResults);
      }
    }

    return sent;
  }

  async sendMessage(opts: {
    text: string;
    parse_mode?: string;
    message_thread_id?: number;
    reply_to_message_id?: number;
    disable_notification?: boolean;
  }): Promise<SentMessageInfo[]> {
    const chunks = chunkText(opts.text, MAX_MESSAGE_LENGTH);
    const sent: SentMessageInfo[] = [];
    const parseMode = opts.parse_mode?.trim() || undefined;

    for (let idx = 0; idx < chunks.length; idx++) {
      const chunk = chunks[idx];
      const payload: Record<string, unknown> = {
        chat_id: this.allowedUserId,
        text: chunk,
        disable_notification: Boolean(opts.disable_notification),
      };
      if (parseMode) payload.parse_mode = parseMode;
      if (opts.message_thread_id !== undefined) {
        payload.message_thread_id = opts.message_thread_id;
      }
      if (opts.reply_to_message_id !== undefined && idx === 0) {
        payload.reply_parameters = { message_id: opts.reply_to_message_id };
      }

      let result: Record<string, unknown>;
      let usedFormat = parseMode ?? "plain";
      try {
        result = await this.request<Record<string, unknown>>("sendMessage", payload);
      } catch (err) {
        if (parseMode) {
          delete payload.parse_mode;
          result = await this.request<Record<string, unknown>>("sendMessage", payload);
          usedFormat = "plain_fallback";
        } else {
          throw err;
        }
      }

      sent.push({
        message_id: result.message_id as number,
        message_thread_id: result.message_thread_id as number | undefined,
        date: result.date as number | undefined,
        length: chunk.length,
        format: usedFormat,
      });
    }

    return sent;
  }

  async createForumTopic(opts: {
    name: string;
    icon_color?: string | number;
    icon_custom_emoji_id?: string;
  }): Promise<Record<string, unknown>> {
    const cleanName = opts.name.trim();
    if (!cleanName || cleanName.length > 128) {
      throw new Error("Topic name must be between 1 and 128 characters.");
    }

    const payload: Record<string, unknown> = {
      chat_id: this.allowedUserId,
      name: cleanName,
    };
    const resolvedColor = resolveTopicIconColor(opts.icon_color);
    if (resolvedColor !== undefined) payload.icon_color = resolvedColor;
    if (opts.icon_custom_emoji_id) {
      payload.icon_custom_emoji_id = opts.icon_custom_emoji_id;
    }

    const result = await this.request<Record<string, unknown>>("createForumTopic", payload);
    return {
      message_thread_id: result.message_thread_id,
      name: result.name,
      icon_color: result.icon_color,
      icon_custom_emoji_id: result.icon_custom_emoji_id,
    };
  }

  async editForumTopic(opts: {
    message_thread_id: number;
    name?: string;
    icon_custom_emoji_id?: string;
  }): Promise<boolean> {
    const payload: Record<string, unknown> = {
      chat_id: this.allowedUserId,
      message_thread_id: opts.message_thread_id,
    };
    if (opts.name !== undefined) {
      if (opts.name.length > 128) {
        throw new Error("Topic name must be at most 128 characters.");
      }
      payload.name = opts.name;
    }
    if (opts.icon_custom_emoji_id !== undefined) {
      payload.icon_custom_emoji_id = opts.icon_custom_emoji_id;
    }
    return Boolean(await this.request<boolean>("editForumTopic", payload));
  }

  async closeForumTopic(message_thread_id: number): Promise<boolean> {
    return Boolean(
      await this.request<boolean>("closeForumTopic", {
        chat_id: this.allowedUserId,
        message_thread_id,
      })
    );
  }

  async reopenForumTopic(message_thread_id: number): Promise<boolean> {
    return Boolean(
      await this.request<boolean>("reopenForumTopic", {
        chat_id: this.allowedUserId,
        message_thread_id,
      })
    );
  }

  async deleteForumTopic(message_thread_id: number): Promise<boolean> {
    return Boolean(
      await this.request<boolean>("deleteForumTopic", {
        chat_id: this.allowedUserId,
        message_thread_id,
      })
    );
  }

  async getForumTopicIconStickers(): Promise<Array<{ emoji?: unknown; custom_emoji_id?: unknown }>> {
    const stickers = await this.request<Array<Record<string, unknown>>>(
      "getForumTopicIconStickers"
    );
    return (stickers ?? []).map((s) => ({
      emoji: s.emoji,
      custom_emoji_id: s.custom_emoji_id,
    }));
  }

  async sendDocument(opts: {
    document_url?: string;
    file_id?: string;
    content_base64?: string;
    content_text?: string;
    filename?: string;
    mime_type?: string;
    caption?: string;
    parse_mode?: string;
    message_thread_id?: number;
    reply_to_message_id?: number;
    disable_content_type_detection?: boolean;
    disable_notification?: boolean;
  }): Promise<Record<string, unknown>> {
    const sources = [
      opts.document_url !== undefined && opts.document_url !== "",
      opts.file_id !== undefined && opts.file_id !== "",
      opts.content_base64 !== undefined && opts.content_base64 !== "",
      opts.content_text !== undefined,
    ].filter(Boolean);

    if (sources.length !== 1) {
      throw new Error(
        "Provide exactly one document source: 'document_url', 'file_id', 'content_base64', or 'content_text'."
      );
    }

    const caption = opts.caption ? opts.caption.slice(0, 1024) : undefined;
    const parseMode = opts.parse_mode?.trim() || undefined;

    const uploadMultipart = async (
      blob: Blob,
      filename: string,
      deliveryMethod: string
    ): Promise<Record<string, unknown>> => {
      const form = new FormData();
      form.append("chat_id", String(this.allowedUserId));
      form.append("document", blob, filename);
      if (caption) form.append("caption", caption);
      if (parseMode) form.append("parse_mode", parseMode);
      if (opts.message_thread_id !== undefined) {
        form.append("message_thread_id", String(opts.message_thread_id));
      }
      if (opts.reply_to_message_id !== undefined) {
        form.append("reply_parameters", JSON.stringify({ message_id: opts.reply_to_message_id }));
      }
      if (opts.disable_content_type_detection) {
        form.append("disable_content_type_detection", "true");
      }
      if (opts.disable_notification) {
        form.append("disable_notification", "true");
      }

      const result = await this.requestMultipart<Record<string, unknown>>("sendDocument", form);
      return formatDocumentResult(result, filename, deliveryMethod);
    };

    if (opts.content_text !== undefined) {
      const filename = opts.filename?.trim() || "document.txt";
      const blob = new Blob([opts.content_text], {
        type: opts.mime_type?.trim() || "text/plain; charset=utf-8",
      });
      return await uploadMultipart(blob, filename, "multipart_text");
    }

    if (opts.content_base64 !== undefined) {
      const filename = opts.filename?.trim();
      if (!filename) {
        throw new Error("'filename' is required when using 'content_base64' (e.g., 'report.pdf' or 'track.mp3').");
      }
      const bytes = decodeBase64(opts.content_base64);
      const blob = new Blob([bytes], {
        type: opts.mime_type?.trim() || "application/octet-stream",
      });
      return await uploadMultipart(blob, filename, "multipart_base64");
    }

    const documentRef = (opts.file_id ?? opts.document_url)!.trim();
    const payload: Record<string, unknown> = {
      chat_id: this.allowedUserId,
      document: documentRef,
      disable_notification: Boolean(opts.disable_notification),
    };
    if (caption) payload.caption = caption;
    if (parseMode) payload.parse_mode = parseMode;
    if (opts.message_thread_id !== undefined) {
      payload.message_thread_id = opts.message_thread_id;
    }
    if (opts.reply_to_message_id !== undefined) {
      payload.reply_parameters = { message_id: opts.reply_to_message_id };
    }
    if (opts.disable_content_type_detection) {
      payload.disable_content_type_detection = true;
    }

    try {
      const result = await this.request<Record<string, unknown>>("sendDocument", payload);
      return formatDocumentResult(
        result,
        opts.filename?.trim(),
        opts.file_id ? "file_id" : "telegram_url"
      );
    } catch (err) {
      // If Telegram could not fetch document_url directly (e.g. redirects, headers, MIME),
      // fetch it from the Worker and upload via multipart/form-data.
      if (!opts.document_url) throw err;
      const fetched = await fetch(opts.document_url);
      if (!fetched.ok) {
        throw new Error(
          `Telegram rejected URL and Worker fetch failed (${fetched.status}): ${
            err instanceof Error ? err.message : String(err)
          }`
        );
      }
      const contentType =
        opts.mime_type?.trim() ||
        fetched.headers.get("content-type")?.split(";")[0]?.trim() ||
        "application/octet-stream";
      const buf = await fetched.arrayBuffer();
      const filename = opts.filename?.trim() || inferFilenameFromUrl(opts.document_url);
      const blob = new Blob([buf], { type: contentType });
      return await uploadMultipart(blob, filename, "worker_fetch_multipart");
    }
  }

  async getUpdates(opts: {
    limit?: number;
    offset?: number;
    message_thread_id?: number;
  }): Promise<Record<string, unknown>> {
    const payload: Record<string, unknown> = {
      limit: Math.max(1, Math.min(opts.limit ?? 20, 100)),
      timeout: 0,
      allowed_updates: ["message", "edited_message"],
    };
    if (opts.offset !== undefined) {
      payload.offset = opts.offset;
    }

    const updates = await this.request<Array<Record<string, unknown>>>("getUpdates", payload);

    const authorized: Array<Record<string, unknown>> = [];
    const otherThread: Array<Record<string, unknown>> = [];
    let ignoredCount = 0;
    let highestUpdateId: number | null = null;

    for (const update of updates ?? []) {
      const uid = update.update_id;
      if (typeof uid === "number" && (highestUpdateId === null || uid > highestUpdateId)) {
        highestUpdateId = uid;
      }

      const rawMsg = (update.message ?? update.edited_message) as
        | Record<string, unknown>
        | undefined;
      if (!rawMsg || typeof rawMsg !== "object") continue;

      if (!isAuthorizedMessage(rawMsg, this.allowedUserId)) {
        ignoredCount++;
        continue;
      }

      const ts = rawMsg.date;
      const replyTo = (rawMsg.reply_to_message ?? {}) as Record<string, unknown>;
      const formatted: Record<string, unknown> = {
        update_id: uid,
        message_id: rawMsg.message_id,
        message_thread_id: rawMsg.message_thread_id ?? null,
        is_topic_message: Boolean(rawMsg.is_topic_message),
        date_utc: typeof ts === "number" ? new Date(ts * 1000).toISOString() : null,
        text: (rawMsg.text ?? rawMsg.caption ?? "") as string,
        is_edited: "edited_message" in update,
        reply_to_message_id: replyTo.message_id ?? null,
      };

      if (
        opts.message_thread_id !== undefined &&
        formatted.message_thread_id !== opts.message_thread_id
      ) {
        otherThread.push(formatted);
        continue;
      }
      authorized.push(formatted);
    }

    const response: Record<string, unknown> = {
      messages: authorized,
      count: authorized.length,
      ignored_unauthorized_count: ignoredCount,
      last_update_id: highestUpdateId,
    };
    if (opts.message_thread_id !== undefined) {
      response.filtered_thread_id = opts.message_thread_id;
      response.other_thread_messages = otherThread;
    }
    return response;
  }
}

function decodeBase64(input: string): Uint8Array {
  const stripped = input.replace(/^data:[^;]+;base64,/i, "").replace(/\s+/g, "");
  const binary = atob(stripped);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) {
    bytes[i] = binary.charCodeAt(i);
  }
  return bytes;
}

function inferFilenameFromUrl(rawUrl: string): string {
  try {
    const pathname = new URL(rawUrl).pathname;
    const segment = pathname.split("/").filter(Boolean).pop();
    if (segment && segment.includes(".")) {
      return decodeURIComponent(segment).slice(0, 128);
    }
  } catch {
    // fallback below
  }
  return "document.bin";
}

function formatDocumentResult(
  result: Record<string, unknown>,
  fallbackFilename: string | undefined,
  deliveryMethod: string
): Record<string, unknown> {
  const doc = (result.document ?? result.audio ?? result.video ?? {}) as Record<string, unknown>;
  return {
    ok: true,
    message_id: result.message_id,
    message_thread_id: result.message_thread_id ?? null,
    date: result.date,
    file_id: doc.file_id ?? null,
    file_unique_id: doc.file_unique_id ?? null,
    file_name: doc.file_name ?? fallbackFilename ?? null,
    mime_type: doc.mime_type ?? null,
    file_size: doc.file_size ?? null,
    delivery_method: deliveryMethod,
  };
}
