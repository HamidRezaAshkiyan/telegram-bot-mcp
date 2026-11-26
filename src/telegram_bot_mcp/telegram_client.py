"""Telegram Bot API client with single-user auth, rich messages, single-call streaming, and topics."""

from __future__ import annotations

import json
import logging
import math
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from .config import TelegramConfig

logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

MAX_MESSAGE_LENGTH = 4096
MAX_RICH_MESSAGE_LENGTH = 32768

# Official Telegram Bot API preset RGB icon colors for createForumTopic
TOPIC_ICON_COLORS: dict[str, int] = {
    "blue": 7322096,     # 0x6FB9F0
    "yellow": 16766590,  # 0xFFD67E
    "purple": 13338331,  # 0xCB86DB
    "green": 9367192,    # 0x8EEE98
    "pink": 16749490,    # 0xFF93B2
    "red": 16478047,     # 0xFB6F5F
}
VALID_TOPIC_ICON_COLOR_INTS = set(TOPIC_ICON_COLORS.values())


def resolve_topic_icon_color(color: int | str | None) -> int | None:
    """Resolve a color name or RGB integer to a valid Telegram topic icon_color."""
    if color is None or color == "":
        return None
    if isinstance(color, str):
        key = color.strip().lower()
        if key in TOPIC_ICON_COLORS:
            return TOPIC_ICON_COLORS[key]
        try:
            color = int(key, 0)
        except ValueError as exc:
            raise ValueError(
                f"Invalid icon_color {color!r}. Use one of {list(TOPIC_ICON_COLORS)} "
                f"or {sorted(VALID_TOPIC_ICON_COLOR_INTS)}."
            ) from exc
    if color not in VALID_TOPIC_ICON_COLOR_INTS:
        raise ValueError(
            f"Invalid icon_color {color}. Must be one of {sorted(VALID_TOPIC_ICON_COLOR_INTS)} "
            f"or color names {list(TOPIC_ICON_COLORS)}."
        )
    return color


def chunk_text(text: str, max_len: int = MAX_MESSAGE_LENGTH) -> list[str]:
    """Split text into chunks <= max_len, preferring newline or space boundaries."""
    if not text:
        return [""]
    if len(text) <= max_len:
        return [text]

    chunks: list[str] = []
    remaining = text
    while remaining:
        if len(remaining) <= max_len:
            chunks.append(remaining)
            break
        split_at = remaining.rfind("\n", 0, max_len + 1)
        if split_at < max_len // 2:
            split_at = remaining.rfind(" ", 0, max_len + 1)
        if split_at <= 0:
            split_at = max_len
        chunks.append(remaining[:split_at].rstrip())
        remaining = remaining[split_at:].lstrip()
    return [c for c in chunks if c]


def build_stream_steps(
    text: str,
    max_steps: int = 10,
    min_chunk_chars: int = 40,
) -> list[str]:
    """Build progressive prefixes of `text` aligned to whitespace/newline boundaries.

    Returns intermediate draft prefixes (excluding the full final text, which is
    persisted separately via sendRichMessage).
    """
    stripped = text.strip()
    if len(stripped) <= min_chunk_chars:
        return []

    target_steps = max(2, min(max_steps, 25))
    step_size = max(min_chunk_chars, math.ceil(len(stripped) / target_steps))

    prefixes: list[str] = []
    pos = step_size
    while pos < len(stripped):
        # Snap forward slightly to whitespace/newline so words aren't cut in half
        boundary = pos
        lookahead_limit = min(len(stripped), pos + 30)
        while boundary < lookahead_limit and not stripped[boundary].isspace():
            boundary += 1
        if boundary >= len(stripped):
            break
        prefix = stripped[:boundary].rstrip()
        if prefix and (not prefixes or prefix != prefixes[-1]):
            prefixes.append(prefix)
        pos = boundary + step_size
    return prefixes


def is_authorized_message(
    message: dict[str, Any], allowed_user_id: int
) -> bool:
    """Allow only private chat messages sent by the configured user ID."""
    sender = message.get("from") or {}
    chat = message.get("chat") or {}
    return (
        chat.get("type") == "private"
        and sender.get("id") == allowed_user_id
        and chat.get("id") == allowed_user_id
    )


def format_incoming_message(update: dict[str, Any]) -> dict[str, Any] | None:
    """Extract normalized fields (including thread/topic info) from a Telegram update."""
    msg = update.get("message") or update.get("edited_message")
    if not isinstance(msg, dict):
        return None

    timestamp = msg.get("date")
    iso_date = (
        datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat()
        if isinstance(timestamp, (int, float))
        else None
    )
    reply_to = msg.get("reply_to_message") or {}
    text = msg.get("text") or msg.get("caption") or ""

    return {
        "update_id": update.get("update_id"),
        "message_id": msg.get("message_id"),
        "message_thread_id": msg.get("message_thread_id"),
        "is_topic_message": bool(msg.get("is_topic_message")),
        "date_utc": iso_date,
        "text": text,
        "is_edited": "edited_message" in update,
        "reply_to_message_id": reply_to.get("message_id"),
        "has_photo": bool(msg.get("photo")),
        "has_document": bool(msg.get("document")),
        "has_voice": bool(msg.get("voice")),
    }


def build_input_rich_message(
    *,
    markdown: str | None = None,
    html: str | None = None,
    is_rtl: bool = False,
    skip_entity_detection: bool = False,
) -> dict[str, Any]:
    """Build a Telegram InputRichMessage dict (exactly one of markdown or html)."""
    if bool(markdown is not None) == bool(html is not None):
        raise ValueError("Provide exactly one of 'markdown' or 'html'.")

    rich_message: dict[str, Any] = {}
    if markdown is not None:
        rich_message["markdown"] = markdown
    else:
        rich_message["html"] = html

    if is_rtl:
        rich_message["is_rtl"] = True
    if skip_entity_detection:
        rich_message["skip_entity_detection"] = True
    return rich_message


class UpdateStateStore:
    """Persists the last processed Telegram update_id to a local JSON file."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def get_last_update_id(self) -> int | None:
        if not self.path.is_file():
            return None
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            val = data.get("last_update_id")
            return int(val) if isinstance(val, int) else None
        except (OSError, json.JSONDecodeError, ValueError):
            return None

    def set_last_update_id(self, update_id: int) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "last_update_id": update_id,
            "updated_at_utc": datetime.now(tz=timezone.utc).isoformat(),
        }
        tmp_path = self.path.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        try:
            os.chmod(tmp_path, 0o600)
        except OSError:
            pass
        tmp_path.replace(self.path)


class TelegramBotClient:
    """Thin, secure client for the Telegram Bot API."""

    def __init__(self, config: TelegramConfig) -> None:
        self.config = config
        self.state = UpdateStateStore(config.state_file)
        self._base = f"{config.api_base_url}/bot{config.bot_token}"

    def _make_client(self, timeout: float = 30.0) -> httpx.Client:
        kwargs: dict[str, Any] = {"timeout": timeout}
        if self.config.proxy_url:
            kwargs["proxy"] = self.config.proxy_url
        return httpx.Client(**kwargs)

    def _request(
        self,
        method: str,
        payload: dict[str, Any] | None = None,
        files: dict[str, Any] | None = None,
        timeout: float = 30.0,
        client: httpx.Client | None = None,
    ) -> Any:
        url = f"{self._base}/{method}"
        if client is not None:
            if files is not None:
                resp = client.post(url, data=payload or {}, files=files)
            else:
                resp = client.post(url, json=payload or {})
        else:
            with self._make_client(timeout=timeout) as temp_client:
                if files is not None:
                    resp = temp_client.post(url, data=payload or {}, files=files)
                else:
                    resp = temp_client.post(url, json=payload or {})
        try:
            body = resp.json()
        except ValueError:
            resp.raise_for_status()
            raise
        if not body.get("ok"):
            desc = body.get("description", "Unknown Telegram API error")
            code = body.get("error_code", resp.status_code)
            raise RuntimeError(f"Telegram API error ({code}): {desc}")
        return body.get("result")

    def get_me(self) -> dict[str, Any]:
        return self._request("getMe")

    # ------------------------------------------------------------------
    # Rich Messages & Standard Messages
    # ------------------------------------------------------------------

    def send_rich_message(
        self,
        *,
        markdown: str | None = None,
        html: str | None = None,
        message_thread_id: int | None = None,
        is_rtl: bool = False,
        skip_entity_detection: bool = False,
        reply_to_message_id: int | None = None,
        disable_notification: bool = False,
        fallback_to_plain: bool = True,
    ) -> list[dict[str, Any]]:
        """Send a Telegram Rich Message (up to 32,768 chars per chunk, headings/tables/lists/code)."""
        if bool(markdown is not None) == bool(html is not None):
            raise ValueError("Provide exactly one of 'markdown' or 'html'.")

        content = markdown if markdown is not None else (html or "")
        is_markdown = markdown is not None
        chunks = chunk_text(content, max_len=MAX_RICH_MESSAGE_LENGTH)
        sent: list[dict[str, Any]] = []

        for idx, chunk in enumerate(chunks):
            rich_msg = build_input_rich_message(
                markdown=chunk if is_markdown else None,
                html=None if is_markdown else chunk,
                is_rtl=is_rtl,
                skip_entity_detection=skip_entity_detection,
            )
            payload: dict[str, Any] = {
                "chat_id": self.config.allowed_user_id,
                "rich_message": rich_msg,
                "disable_notification": disable_notification,
            }
            if message_thread_id is not None:
                payload["message_thread_id"] = message_thread_id
            if reply_to_message_id is not None and idx == 0:
                payload["reply_parameters"] = {"message_id": reply_to_message_id}

            try:
                result = self._request("sendRichMessage", payload)
                sent.append(
                    {
                        "message_id": result.get("message_id"),
                        "message_thread_id": result.get("message_thread_id"),
                        "date": result.get("date"),
                        "length": len(chunk),
                        "format": "rich_markdown" if is_markdown else "rich_html",
                    }
                )
            except RuntimeError:
                if not fallback_to_plain:
                    raise
                fallback_results = self.send_message(
                    text=chunk,
                    parse_mode=None,
                    message_thread_id=message_thread_id,
                    reply_to_message_id=reply_to_message_id if idx == 0 else None,
                    disable_notification=disable_notification,
                )
                sent.extend(fallback_results)
        return sent

    def send_message(
        self,
        text: str,
        parse_mode: str | None = "MarkdownV2",
        message_thread_id: int | None = None,
        reply_to_message_id: int | None = None,
        disable_notification: bool = False,
    ) -> list[dict[str, Any]]:
        """Send a standard text message (auto-chunks > 4096 chars, plain-text fallback)."""
        chunks = chunk_text(text, max_len=MAX_MESSAGE_LENGTH)
        sent: list[dict[str, Any]] = []
        for idx, chunk in enumerate(chunks):
            payload: dict[str, Any] = {
                "chat_id": self.config.allowed_user_id,
                "text": chunk,
                "disable_notification": disable_notification,
            }
            if parse_mode:
                payload["parse_mode"] = parse_mode
            if message_thread_id is not None:
                payload["message_thread_id"] = message_thread_id
            if reply_to_message_id is not None and idx == 0:
                payload["reply_parameters"] = {"message_id": reply_to_message_id}

            try:
                result = self._request("sendMessage", payload)
                used_format = parse_mode or "plain"
            except RuntimeError:
                if parse_mode:
                    payload.pop("parse_mode", None)
                    result = self._request("sendMessage", payload)
                    used_format = "plain_fallback"
                else:
                    raise
            sent.append(
                {
                    "message_id": result.get("message_id"),
                    "message_thread_id": result.get("message_thread_id"),
                    "date": result.get("date"),
                    "length": len(chunk),
                    "format": used_format,
                }
            )
        return sent

    def stream_rich_message(
        self,
        markdown: str,
        *,
        message_thread_id: int | None = None,
        is_rtl: bool = False,
        reply_to_message_id: int | None = None,
        disable_notification: bool = False,
        steps: int = 10,
        step_delay_ms: int = 180,
        show_thinking: bool = False,
    ) -> dict[str, Any]:
        """Automatically stream a full Rich Markdown message via animated drafts, then persist it.

        Reuses a single HTTP keep-alive connection for low-latency draft frames and
        gracefully persists the full message via sendRichMessage even if a draft fails.
        """
        draft_id = (int(time.time() * 1000) % 2_000_000_000) or 1
        delay_sec = max(0.05, min(step_delay_ms, 1000) / 1000.0)
        chunks = chunk_text(markdown, max_len=MAX_RICH_MESSAGE_LENGTH)
        first_chunk = chunks[0]
        prefixes = build_stream_steps(first_chunk, max_steps=steps)

        drafts_sent = 0
        with self._make_client(timeout=30.0) as http_client:
            if show_thinking:
                think_payload: dict[str, Any] = {
                    "chat_id": self.config.allowed_user_id,
                    "draft_id": draft_id,
                    "text": "",
                }
                if message_thread_id is not None:
                    think_payload["message_thread_id"] = message_thread_id
                try:
                    self._request("sendMessageDraft", think_payload, client=http_client)
                    drafts_sent += 1
                    time.sleep(delay_sec)
                except RuntimeError:
                    pass

            for prefix in prefixes:
                draft_payload: dict[str, Any] = {
                    "chat_id": self.config.allowed_user_id,
                    "draft_id": draft_id,
                    "rich_message": build_input_rich_message(
                        markdown=prefix,
                        is_rtl=is_rtl,
                    ),
                }
                if message_thread_id is not None:
                    draft_payload["message_thread_id"] = message_thread_id
                try:
                    self._request(
                        "sendRichMessageDraft",
                        draft_payload,
                        client=http_client,
                    )
                    drafts_sent += 1
                    time.sleep(delay_sec)
                except RuntimeError:
                    # Stop drafting on any API/rate-limit error and persist final message
                    break

        sent = self.send_rich_message(
            markdown=markdown,
            message_thread_id=message_thread_id,
            is_rtl=is_rtl,
            reply_to_message_id=reply_to_message_id,
            disable_notification=disable_notification,
        )
        return {
            "ok": True,
            "draft_id": draft_id,
            "drafts_sent": drafts_sent,
            "chunks_sent": len(sent),
            "messages": sent,
        }

    # ------------------------------------------------------------------
    # Threaded Bot Chats / Forum Topics
    # ------------------------------------------------------------------

    def create_forum_topic(
        self,
        name: str,
        icon_color: int | str | None = None,
        icon_custom_emoji_id: str | None = None,
    ) -> dict[str, Any]:
        """Create a new topic in the private bot chat (requires threaded/topics mode)."""
        clean_name = name.strip()
        if not clean_name or len(clean_name) > 128:
            raise ValueError("Topic name must be between 1 and 128 characters.")

        payload: dict[str, Any] = {
            "chat_id": self.config.allowed_user_id,
            "name": clean_name,
        }
        resolved_color = resolve_topic_icon_color(icon_color)
        if resolved_color is not None:
            payload["icon_color"] = resolved_color
        if icon_custom_emoji_id:
            payload["icon_custom_emoji_id"] = icon_custom_emoji_id

        result = self._request("createForumTopic", payload)
        return {
            "message_thread_id": result.get("message_thread_id"),
            "name": result.get("name"),
            "icon_color": result.get("icon_color"),
            "icon_custom_emoji_id": result.get("icon_custom_emoji_id"),
        }

    def edit_forum_topic(
        self,
        message_thread_id: int,
        name: str | None = None,
        icon_custom_emoji_id: str | None = None,
    ) -> bool:
        payload: dict[str, Any] = {
            "chat_id": self.config.allowed_user_id,
            "message_thread_id": message_thread_id,
        }
        if name is not None:
            if len(name) > 128:
                raise ValueError("Topic name must be at most 128 characters.")
            payload["name"] = name
        if icon_custom_emoji_id is not None:
            payload["icon_custom_emoji_id"] = icon_custom_emoji_id
        return bool(self._request("editForumTopic", payload))

    def close_forum_topic(self, message_thread_id: int) -> bool:
        return bool(
            self._request(
                "closeForumTopic",
                {
                    "chat_id": self.config.allowed_user_id,
                    "message_thread_id": message_thread_id,
                },
            )
        )

    def reopen_forum_topic(self, message_thread_id: int) -> bool:
        return bool(
            self._request(
                "reopenForumTopic",
                {
                    "chat_id": self.config.allowed_user_id,
                    "message_thread_id": message_thread_id,
                },
            )
        )

    def delete_forum_topic(self, message_thread_id: int) -> bool:
        return bool(
            self._request(
                "deleteForumTopic",
                {
                    "chat_id": self.config.allowed_user_id,
                    "message_thread_id": message_thread_id,
                },
            )
        )

    def get_forum_topic_icon_stickers(self) -> list[dict[str, Any]]:
        stickers = self._request("getForumTopicIconStickers")
        return [
            {
                "emoji": s.get("emoji"),
                "custom_emoji_id": s.get("custom_emoji_id"),
            }
            for s in stickers
            if isinstance(s, dict)
        ]

    # ------------------------------------------------------------------
    # Documents & Updates
    # ------------------------------------------------------------------

    def send_document(
        self,
        file_path: str | Path,
        caption: str | None = None,
        message_thread_id: int | None = None,
        disable_notification: bool = False,
    ) -> dict[str, Any]:
        path = Path(file_path).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"File not found: {path}")

        payload: dict[str, Any] = {
            "chat_id": str(self.config.allowed_user_id),
            "disable_notification": "true" if disable_notification else "false",
        }
        if caption:
            payload["caption"] = caption[:1024]
        if message_thread_id is not None:
            payload["message_thread_id"] = str(message_thread_id)

        with path.open("rb") as fh:
            result = self._request(
                "sendDocument",
                payload=payload,
                files={"document": (path.name, fh)},
                timeout=60.0,
            )
        return {
            "message_id": result.get("message_id"),
            "message_thread_id": result.get("message_thread_id"),
            "file_name": path.name,
            "date": result.get("date"),
        }

    def get_updates(
        self,
        limit: int = 20,
        timeout: int = 0,
        mark_as_read: bool = True,
        message_thread_id: int | None = None,
    ) -> dict[str, Any]:
        last_id = self.state.get_last_update_id()
        payload: dict[str, Any] = {
            "limit": max(1, min(limit, 100)),
            "timeout": max(0, min(timeout, 50)),
            "allowed_updates": ["message", "edited_message"],
        }
        if last_id is not None:
            payload["offset"] = last_id + 1

        updates = self._request(
            "getUpdates",
            payload=payload,
            timeout=float(payload["timeout"]) + 15.0,
        )

        authorized_messages: list[dict[str, Any]] = []
        other_thread_messages: list[dict[str, Any]] = []
        ignored_count = 0
        highest_update_id = last_id

        for update in updates:
            uid = update.get("update_id")
            if isinstance(uid, int) and (
                highest_update_id is None or uid > highest_update_id
            ):
                highest_update_id = uid

            raw_msg = update.get("message") or update.get("edited_message")
            if not isinstance(raw_msg, dict):
                continue

            if not is_authorized_message(raw_msg, self.config.allowed_user_id):
                ignored_count += 1
                continue

            formatted = format_incoming_message(update)
            if formatted is None:
                continue

            if (
                message_thread_id is not None
                and formatted.get("message_thread_id") != message_thread_id
            ):
                other_thread_messages.append(formatted)
                continue

            authorized_messages.append(formatted)

        if mark_as_read and highest_update_id is not None and highest_update_id != last_id:
            self.state.set_last_update_id(highest_update_id)

        response: dict[str, Any] = {
            "messages": authorized_messages,
            "count": len(authorized_messages),
            "ignored_unauthorized_count": ignored_count,
            "last_update_id": highest_update_id,
        }
        if message_thread_id is not None:
            response["filtered_thread_id"] = message_thread_id
            response["other_thread_messages"] = other_thread_messages
        return response

    def wait_for_reply(
        self,
        prompt: str | None = None,
        timeout_seconds: int = 120,
        poll_interval: int = 10,
        message_thread_id: int | None = None,
        use_rich_markdown: bool = True,
    ) -> dict[str, Any]:
        """Optionally send a prompt and long-poll until the authorized user replies."""
        if prompt:
            if use_rich_markdown:
                self.send_rich_message(
                    markdown=prompt,
                    message_thread_id=message_thread_id,
                )
            else:
                self.send_message(
                    text=prompt,
                    parse_mode=None,
                    message_thread_id=message_thread_id,
                )

        deadline = time.monotonic() + max(5, min(timeout_seconds, 300))
        poll_secs = max(1, min(poll_interval, 30))

        while True:
            remaining = int(deadline - time.monotonic())
            if remaining <= 0:
                return {"timed_out": True, "messages": []}

            result = self.get_updates(
                limit=10,
                timeout=min(poll_secs, remaining),
                mark_as_read=True,
                message_thread_id=message_thread_id,
            )
            if result["messages"]:
                return {
                    "timed_out": False,
                    "messages": result["messages"],
                }
