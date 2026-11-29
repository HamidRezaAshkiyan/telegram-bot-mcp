/**
 * Cloudflare Worker entry point for the Telegram Bot MCP Server (Streamable HTTP).
 */

import { handleJsonRpcMessage, type JsonRpcRequest, type JsonRpcResponse } from "./mcp";
import { TelegramBotClient } from "./telegram";

export interface Env {
  TELEGRAM_BOT_TOKEN: string;
  TELEGRAM_ALLOWED_USER_ID: string;
  MCP_AUTH_TOKEN: string;
  TELEGRAM_API_BASE_URL?: string;
}

const CORS_HEADERS: Record<string, string> = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "POST, GET, DELETE, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type, Authorization, Accept, Mcp-Session-Id, MCP-Protocol-Version",
  "Access-Control-Expose-Headers": "Mcp-Session-Id",
};

function jsonResponse(body: unknown, status = 200, extraHeaders: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      ...CORS_HEADERS,
      ...extraHeaders,
    },
  });
}

function timingSafeEqualString(a: string, b: string): boolean {
  const enc = new TextEncoder();
  const bufA = enc.encode(a);
  const bufB = enc.encode(b);
  if (bufA.byteLength !== bufB.byteLength) {
    return false;
  }
  return crypto.subtle.timingSafeEqual(bufA, bufB);
}

function extractAuthAndCheckPath(request: Request, expectedToken: string): {
  isMcpPath: boolean;
  authorized: boolean;
} {
  const url = new URL(request.url);
  const pathname = url.pathname.replace(/\/+$/, "") || "/";

  // Route 1: /mcp with Authorization: Bearer <token>
  if (pathname === "/mcp") {
    const authHeader = request.headers.get("Authorization") ?? "";
    const match = authHeader.match(/^Bearer\s+(.+)$/i);
    const provided = match?.[1]?.trim() ?? "";
    return {
      isMcpPath: true,
      authorized: provided.length > 0 && timingSafeEqualString(provided, expectedToken),
    };
  }

  // Route 2: /mcp/<token> (for MCP clients that only configure a URL without custom headers)
  if (pathname.startsWith("/mcp/")) {
    const pathToken = decodeURIComponent(pathname.slice("/mcp/".length));
    return {
      isMcpPath: true,
      authorized: pathToken.length > 0 && timingSafeEqualString(pathToken, expectedToken),
    };
  }

  return { isMcpPath: false, authorized: false };
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: CORS_HEADERS });
    }

    const url = new URL(request.url);
    const pathname = url.pathname.replace(/\/+$/, "") || "/";

    if (pathname === "/" || pathname === "/health") {
      return jsonResponse({
        ok: true,
        service: "telegram-bot-mcp-worker",
        transport: "streamable-http",
      });
    }

    if (!env.MCP_AUTH_TOKEN?.trim()) {
      return jsonResponse(
        { error: "Server misconfigured: MCP_AUTH_TOKEN secret is missing." },
        500
      );
    }

    const { isMcpPath, authorized } = extractAuthAndCheckPath(request, env.MCP_AUTH_TOKEN.trim());
    if (!isMcpPath) {
      return jsonResponse({ error: "Not found" }, 404);
    }
    if (!authorized) {
      return jsonResponse({ error: "Unauthorized" }, 401);
    }

    if (request.method === "GET") {
      return new Response("Method Not Allowed (stateless Streamable HTTP)", {
        status: 405,
        headers: { Allow: "POST, DELETE, OPTIONS", ...CORS_HEADERS },
      });
    }

    if (request.method === "DELETE") {
      return new Response(null, { status: 204, headers: CORS_HEADERS });
    }

    if (request.method !== "POST") {
      return jsonResponse({ error: "Method not allowed" }, 405);
    }

    let payload: unknown;
    try {
      payload = await request.json();
    } catch {
      return jsonResponse(
        {
          jsonrpc: "2.0",
          id: null,
          error: { code: -32700, message: "Parse error: invalid JSON" },
        },
        400
      );
    }

    const allowedUserId = Number.parseInt(env.TELEGRAM_ALLOWED_USER_ID ?? "", 10);
    let client: TelegramBotClient;
    try {
      client = new TelegramBotClient({
        botToken: env.TELEGRAM_BOT_TOKEN,
        allowedUserId,
        apiBaseUrl: env.TELEGRAM_API_BASE_URL,
      });
    } catch (err) {
      return jsonResponse(
        {
          jsonrpc: "2.0",
          id: null,
          error: {
            code: -32000,
            message: err instanceof Error ? err.message : "Telegram config error",
          },
        },
        500
      );
    }

    // Handle single request or JSON-RPC batch
    if (Array.isArray(payload)) {
      const responses: JsonRpcResponse[] = [];
      for (const item of payload) {
        const res = await handleJsonRpcMessage(item as JsonRpcRequest, client);
        if (res !== null) responses.push(res);
      }
      if (responses.length === 0) {
        return new Response(null, { status: 202, headers: CORS_HEADERS });
      }
      return jsonResponse(responses, 200);
    }

    const response = await handleJsonRpcMessage(payload as JsonRpcRequest, client);
    if (response === null) {
      return new Response(null, { status: 202, headers: CORS_HEADERS });
    }
    return jsonResponse(response, 200);
  },
};
