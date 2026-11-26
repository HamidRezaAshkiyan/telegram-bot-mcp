"""MCP server exposing Telegram Bot tools (rich Markdown, streaming drafts, topics) over stdio."""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

from .config import load_config
from .telegram_client import TelegramBotClient

mcp = MCPServer(
    "telegram-bot",
    instructions=(
        "Single-user Telegram Bot MCP server with Rich Markdown, Streaming Drafts, and "
        "Threaded Topics support. "
        "Use telegram_send_rich_message (or telegram_send_message) for formatted Markdown "
        "responses (supports headings, lists, tables, code blocks, spoilers, math, RTL). "
        "Use telegram_send_message_draft to stream ephemeral partial updates while generating "
        "(pass empty text for a 'Thinking...' placeholder, reuse the same non-zero draft_id "
        "for smooth animation, then finalize with telegram_send_rich_message or "
        "telegram_send_message). "
        "Use telegram_create_topic / telegram_edit_topic / telegram_close_topic / "
        "telegram_reopen_topic / telegram_delete_topic and pass message_thread_id to talk "
        "in threaded bot chats."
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
    """Verify bot connectivity and return bot details (including whether topics mode is enabled)."""
    info = _get_client().get_me()
    return {
        "id": info.get("id"),
        "username": info.get("username"),
        "first_name": info.get("first_name"),
        "has_topics_enabled": info.get("has_topics_enabled"),
        "allows_users_to_create_topics": info.get("allows_users_to_create_topics"),
        "can_read_all_group_messages": info.get("can_read_all_group_messages"),
    }


@mcp.tool()
def telegram_send_rich_message(
    markdown: str | None = None,
    html: str | None = None,
    message_thread_id: int | None = None,
    is_rtl: bool = False,
    skip_entity_detection: bool = False,
    reply_to_message_id: int | None = None,
    disable_notification: bool = False,
) -> dict[str, Any]:
    """Send a Telegram Rich Message (up to 32,768 chars) with full Markdown or HTML formatting.

    Supports headings, lists, tables, block quotes, collapsible blocks, code blocks,
    spoilers, math formulas, and RTL layout.

    Args:
        markdown: Rich Markdown content (use standard Markdown: **bold**, *italic*, headings, lists, tables, ```code```).
        html: Rich HTML content (provide either markdown or html, not both).
        message_thread_id: Optional topic/thread ID for threaded bot chats.
        is_rtl: Set True for right-to-left languages (e.g., Persian/Arabic).
        skip_entity_detection: Set True to disable automatic URL/email/hashtag detection.
        reply_to_message_id: Optional Telegram message ID to reply to.
        disable_notification: Send silently if True.
    """
    sent = _get_client().send_rich_message(
        markdown=markdown,
        html=html,
        message_thread_id=message_thread_id,
        is_rtl=is_rtl,
        skip_entity_detection=skip_entity_detection,
        reply_to_message_id=reply_to_message_id,
        disable_notification=disable_notification,
    )
    return {
        "ok": True,
        "chunks_sent": len(sent),
        "messages": sent,
    }


@mcp.tool()
def telegram_send_message(
    text: str,
    parse_mode: str = "rich",
    message_thread_id: int | None = None,
    is_rtl: bool = False,
    reply_to_message_id: int | None = None,
    disable_notification: bool = False,
) -> dict[str, Any]:
    """Send a Telegram message to the authorized user.

    Defaults to Telegram Rich Markdown (`parse_mode="rich"`) so standard Markdown
    (**bold**, headings, tables, lists, code blocks) renders cleanly. Pass
    `parse_mode="MarkdownV2"`, `"HTML"`, or `""` for classic `sendMessage`.

    Args:
        text: Message text to send.
        parse_mode: "rich" (default, uses sendRichMessage Markdown), "rich_html", "MarkdownV2", "HTML", or "" for plain text.
        message_thread_id: Optional topic/thread ID for threaded bot chats.
        is_rtl: Set True for right-to-left text (applies to rich modes).
        reply_to_message_id: Optional Telegram message ID to reply to.
        disable_notification: Send silently if True.
    """
    mode = (parse_mode or "").strip()
    if mode.lower() in ("rich", "rich_markdown", "markdown"):
        sent = _get_client().send_rich_message(
            markdown=text,
            message_thread_id=message_thread_id,
            is_rtl=is_rtl,
            reply_to_message_id=reply_to_message_id,
            disable_notification=disable_notification,
        )
    elif mode.lower() == "rich_html":
        sent = _get_client().send_rich_message(
            html=text,
            message_thread_id=message_thread_id,
            is_rtl=is_rtl,
            reply_to_message_id=reply_to_message_id,
            disable_notification=disable_notification,
        )
    else:
        sent = _get_client().send_message(
            text=text,
            parse_mode=mode or None,
            message_thread_id=message_thread_id,
            reply_to_message_id=reply_to_message_id,
            disable_notification=disable_notification,
        )
    return {
        "ok": True,
        "chunks_sent": len(sent),
        "messages": sent,
    }


@mcp.tool()
def telegram_send_message_draft(
    draft_id: int,
    text: str = "",
    message_thread_id: int | None = None,
    use_rich_markdown: bool = True,
    parse_mode: str = "",
    is_rtl: bool = False,
    can_stop: bool = False,
    keep_on_stop: bool = False,
) -> dict[str, Any]:
    """Stream an ephemeral partial message draft while generating a response.

    Pass empty text ("") to show Telegram's animated "Thinking..." placeholder.
    Reuse the same non-zero `draft_id` across consecutive calls to animate updates
    smoothly. Drafts last ~30 seconds — always call `telegram_send_rich_message` or
    `telegram_send_message` with the final text to persist the message in chat.

    Args:
        draft_id: Non-zero integer identifying this stream (e.g., 1, 2, or a timestamp).
        text: Partial message text so far, or "" for a "Thinking..." placeholder.
        message_thread_id: Optional topic/thread ID for threaded bot chats.
        use_rich_markdown: If True (default) and parse_mode is empty, uses sendRichMessageDraft with Markdown.
        parse_mode: Optional classic parse_mode ("MarkdownV2" or "HTML") to use sendMessageDraft instead.
        is_rtl: Set True for right-to-left rich drafts.
        can_stop: Show a Stop button allowing the user to cancel generation.
        keep_on_stop: Keep the partial draft visible if the user presses Stop.
    """
    return _get_client().send_message_draft(
        draft_id=draft_id,
        text=text,
        parse_mode=parse_mode or None,
        message_thread_id=message_thread_id,
        use_rich_markdown=use_rich_markdown,
        is_rtl=is_rtl,
        can_stop=can_stop,
        keep_on_stop=keep_on_stop,
    )


@mcp.tool()
def telegram_create_topic(
    name: str,
    icon_color: str | None = None,
    icon_custom_emoji_id: str | None = None,
) -> dict[str, Any]:
    """Create a new threaded topic in your private bot chat (requires Threaded Mode enabled in @BotFather).

    Returns the topic's `message_thread_id` so you can pass it to send/stream/reply tools.

    Args:
        name: Topic title (1-128 characters).
        icon_color: Optional color name ("blue", "yellow", "purple", "green", "pink", "red") or RGB int.
        icon_custom_emoji_id: Optional custom emoji ID from telegram_get_topic_icon_stickers.
    """
    return _get_client().create_forum_topic(
        name=name,
        icon_color=icon_color,
        icon_custom_emoji_id=icon_custom_emoji_id,
    )


@mcp.tool()
def telegram_edit_topic(
    message_thread_id: int,
    name: str | None = None,
    icon_custom_emoji_id: str | None = None,
) -> dict[str, Any]:
    """Rename or change the icon of an existing topic in your private bot chat.

    Args:
        message_thread_id: Topic/thread ID to edit.
        name: New topic title (0-128 chars). Omit to keep current name.
        icon_custom_emoji_id: New custom emoji ID, or "" to remove the icon.
    """
    ok = _get_client().edit_forum_topic(
        message_thread_id=message_thread_id,
        name=name,
        icon_custom_emoji_id=icon_custom_emoji_id,
    )
    return {"ok": ok, "message_thread_id": message_thread_id}


@mcp.tool()
def telegram_close_topic(message_thread_id: int) -> dict[str, Any]:
    """Close an open topic in your private bot chat."""
    ok = _get_client().close_forum_topic(message_thread_id=message_thread_id)
    return {"ok": ok, "message_thread_id": message_thread_id}


@mcp.tool()
def telegram_reopen_topic(message_thread_id: int) -> dict[str, Any]:
    """Reopen a closed topic in your private bot chat."""
    ok = _get_client().reopen_forum_topic(message_thread_id=message_thread_id)
    return {"ok": ok, "message_thread_id": message_thread_id}


@mcp.tool()
def telegram_delete_topic(message_thread_id: int) -> dict[str, Any]:
    """Delete a topic and all its messages in your private bot chat."""
    ok = _get_client().delete_forum_topic(message_thread_id=message_thread_id)
    return {"ok": ok, "message_thread_id": message_thread_id}


@mcp.tool()
def telegram_get_topic_icon_stickers() -> dict[str, Any]:
    """List custom emoji stickers allowed as topic icons in telegram_create_topic / telegram_edit_topic."""
    stickers = _get_client().get_forum_topic_icon_stickers()
    return {"count": len(stickers), "stickers": stickers}


@mcp.tool()
def telegram_get_updates(
    limit: int = 20,
    timeout: int = 0,
    mark_as_read: bool = True,
    message_thread_id: int | None = None,
) -> dict[str, Any]:
    """Fetch new private messages from the authorized Telegram user since the last check.

    Each message includes `message_thread_id` and `is_topic_message` for threaded chats.

    Args:
        limit: Max number of updates to fetch (1-100).
        timeout: Long-polling timeout in seconds (0-50). Use 0 for an instant check.
        mark_as_read: If True, advances the saved update_id cursor so messages aren't repeated.
        message_thread_id: Optional topic/thread ID to separate matching thread messages.
    """
    return _get_client().get_updates(
        limit=limit,
        timeout=timeout,
        mark_as_read=mark_as_read,
        message_thread_id=message_thread_id,
    )


@mcp.tool()
def telegram_wait_for_reply(
    prompt: str | None = None,
    timeout_seconds: int = 120,
    message_thread_id: int | None = None,
    use_rich_markdown: bool = True,
) -> dict[str, Any]:
    """Optionally send a prompt and wait for the authorized user's reply on Telegram.

    Args:
        prompt: Optional question or status message to send before waiting.
        timeout_seconds: Maximum time to wait for a reply (5-300 seconds).
        message_thread_id: Optional topic/thread ID to post into and wait on.
        use_rich_markdown: Format the prompt with Telegram Rich Markdown (default True).
    """
    return _get_client().wait_for_reply(
        prompt=prompt,
        timeout_seconds=timeout_seconds,
        message_thread_id=message_thread_id,
        use_rich_markdown=use_rich_markdown,
    )


@mcp.tool()
def telegram_send_document(
    file_path: str,
    caption: str | None = None,
    message_thread_id: int | None = None,
    disable_notification: bool = False,
) -> dict[str, Any]:
    """Send a local file to the authorized user on Telegram.

    Args:
        file_path: Absolute path to the local file to upload.
        caption: Optional caption (up to 1024 chars).
        message_thread_id: Optional topic/thread ID for threaded bot chats.
        disable_notification: Send silently if True.
    """
    return _get_client().send_document(
        file_path=file_path,
        caption=caption,
        message_thread_id=message_thread_id,
        disable_notification=disable_notification,
    )
