"""MCP server exposing Telegram Bot tools over stdio."""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

from .config import load_config
from .telegram_client import TelegramBotClient

mcp = MCPServer(
    "telegram-bot",
    instructions=(
        "Single-user Telegram Bot MCP server. Use telegram_get_updates to read new "
        "private messages from the authorized user, telegram_send_message to reply "
        "or send notifications, telegram_wait_for_reply to ask a question and wait "
        "for a response, and telegram_send_document to send files."
    ),
)

_client: TelegramBotClient | None = None


def _get_client() -> TelegramBotClient:
    global _client
    if _client is None:
        _client = TelegramBotClient(load_config())
    return _client


@mcp.tool()
def telegram_get_bot_info() -> dict[str, Any]:
    """Verify bot connectivity and return basic bot info (username, id, name)."""
    info = _get_client().get_me()
    return {
        "id": info.get("id"),
        "username": info.get("username"),
        "first_name": info.get("first_name"),
        "can_read_all_group_messages": info.get("can_read_all_group_messages"),
    }


@mcp.tool()
def telegram_send_message(
    text: str,
    parse_mode: str = "Markdown",
    reply_to_message_id: int | None = None,
    disable_notification: bool = False,
) -> dict[str, Any]:
    """Send a Telegram message to the authorized user (auto-chunks > 4096 chars).

    Args:
        text: Message text to send.
        parse_mode: Telegram parse mode ("Markdown", "HTML", or "" for plain text).
        reply_to_message_id: Optional Telegram message ID to reply to.
        disable_notification: Send silently if True.
    """
    sent = _get_client().send_message(
        text=text,
        parse_mode=parse_mode or None,
        reply_to_message_id=reply_to_message_id,
        disable_notification=disable_notification,
    )
    return {
        "ok": True,
        "chunks_sent": len(sent),
        "messages": sent,
    }


@mcp.tool()
def telegram_get_updates(
    limit: int = 20,
    timeout: int = 0,
    mark_as_read: bool = True,
) -> dict[str, Any]:
    """Fetch new private messages from the authorized Telegram user since the last check.

    Args:
        limit: Max number of updates to fetch (1-100).
        timeout: Long-polling timeout in seconds (0-50). Use 0 for an instant check.
        mark_as_read: If True, advances the saved update_id cursor so messages aren't repeated.
    """
    return _get_client().get_updates(
        limit=limit,
        timeout=timeout,
        mark_as_read=mark_as_read,
    )


@mcp.tool()
def telegram_wait_for_reply(
    prompt: str | None = None,
    timeout_seconds: int = 120,
) -> dict[str, Any]:
    """Optionally send a prompt to the authorized user and wait for their reply on Telegram.

    Args:
        prompt: Optional question or status message to send before waiting.
        timeout_seconds: Maximum time to wait for a reply (5-300 seconds).
    """
    return _get_client().wait_for_reply(
        prompt=prompt,
        timeout_seconds=timeout_seconds,
    )


@mcp.tool()
def telegram_send_document(
    file_path: str,
    caption: str | None = None,
    disable_notification: bool = False,
) -> dict[str, Any]:
    """Send a local file to the authorized user on Telegram.

    Args:
        file_path: Absolute path to the local file to upload.
        caption: Optional caption (up to 1024 chars).
        disable_notification: Send silently if True.
    """
    return _get_client().send_document(
        file_path=file_path,
        caption=caption,
        disable_notification=disable_notification,
    )
