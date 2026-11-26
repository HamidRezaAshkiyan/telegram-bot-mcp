"""Telegram Bot API client with single-user auth filtering and offset persistence."""

from __future__ import annotations

import json
import logging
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
    """Extract normalized fields from a Telegram update's message."""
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
        "date_utc": iso_date,
        "text": text,
        "is_edited": "edited_message" in update,
        "reply_to_message_id": reply_to.get("message_id"),
        "has_photo": bool(msg.get("photo")),
        "has_document": bool(msg.get("document")),
        "has_voice": bool(msg.get("voice")),
    }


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
    ) -> Any:
        url = f"{self._base}/{method}"
        with self._make_client(timeout=timeout) as client:
            if files is not None:
                resp = client.post(url, data=payload or {}, files=files)
            else:
                resp = client.post(url, json=payload or {})
            resp.raise_for_status()
            body = resp.json()
        if not body.get("ok"):
            desc = body.get("description", "Unknown Telegram API error")
            code = body.get("error_code", "unknown")
            raise RuntimeError(f"Telegram API error ({code}): {desc}")
        return body.get("result")

    def get_me(self) -> dict[str, Any]:
        return self._request("getMe")

    def send_message(
        self,
        text: str,
        parse_mode: str | None = "Markdown",
        reply_to_message_id: int | None = None,
        disable_notification: bool = False,
    ) -> list[dict[str, Any]]:
        chunks = chunk_text(text)
        sent: list[dict[str, Any]] = []
        for idx, chunk in enumerate(chunks):
            payload: dict[str, Any] = {
                "chat_id": self.config.allowed_user_id,
                "text": chunk,
                "disable_notification": disable_notification,
            }
            if parse_mode:
                payload["parse_mode"] = parse_mode
            if reply_to_message_id and idx == 0:
                payload["reply_to_message_id"] = reply_to_message_id

            try:
                result = self._request("sendMessage", payload)
            except (httpx.HTTPStatusError, RuntimeError):
                if parse_mode:
                    # Retry without parse_mode in case of Markdown escaping issues
                    payload.pop("parse_mode", None)
                    result = self._request("sendMessage", payload)
                else:
                    raise
            sent.append(
                {
                    "message_id": result.get("message_id"),
                    "date": result.get("date"),
                    "length": len(chunk),
                }
            )
        return sent

    def send_document(
        self,
        file_path: str | Path,
        caption: str | None = None,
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

        with path.open("rb") as fh:
            result = self._request(
                "sendDocument",
                payload=payload,
                files={"document": (path.name, fh)},
                timeout=60.0,
            )
        return {
            "message_id": result.get("message_id"),
            "file_name": path.name,
            "date": result.get("date"),
        }

    def get_updates(
        self,
        limit: int = 20,
        timeout: int = 0,
        mark_as_read: bool = True,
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
            if formatted is not None:
                authorized_messages.append(formatted)

        if mark_as_read and highest_update_id is not None and highest_update_id != last_id:
            self.state.set_last_update_id(highest_update_id)

        return {
            "messages": authorized_messages,
            "count": len(authorized_messages),
            "ignored_unauthorized_count": ignored_count,
            "last_update_id": highest_update_id,
        }

    def wait_for_reply(
        self,
        prompt: str | None = None,
        timeout_seconds: int = 120,
        poll_interval: int = 10,
    ) -> dict[str, Any]:
        """Optionally send a prompt and long-poll until the authorized user replies."""
        if prompt:
            self.send_message(prompt)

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
            )
            if result["messages"]:
                return {
                    "timed_out": False,
                    "messages": result["messages"],
                }
