"""Unit tests for telegram_bot_mcp."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from telegram_bot_mcp.config import load_config
from telegram_bot_mcp.telegram_client import (
    UpdateStateStore,
    chunk_text,
    format_incoming_message,
    is_authorized_message,
)


class TestChunkText(unittest.TestCase):
    def test_short_text_unchanged(self) -> None:
        self.assertEqual(chunk_text("hello", 100), ["hello"])

    def test_splits_on_newline_boundary(self) -> None:
        text = "line1\nline2\nline3"
        chunks = chunk_text(text, max_len=11)
        self.assertEqual(chunks, ["line1\nline2", "line3"])

    def test_hard_splits_long_word(self) -> None:
        text = "a" * 25
        chunks = chunk_text(text, max_len=10)
        self.assertEqual(chunks, ["a" * 10, "a" * 10, "a" * 5])


class TestAuthAndFormatting(unittest.TestCase):
    def test_authorizes_private_chat_matching_user(self) -> None:
        msg = {
            "from": {"id": 583946323},
            "chat": {"id": 583946323, "type": "private"},
            "text": "hi",
        }
        self.assertTrue(is_authorized_message(msg, 583946323))

    def test_rejects_other_user(self) -> None:
        msg = {
            "from": {"id": 999999},
            "chat": {"id": 999999, "type": "private"},
            "text": "hi",
        }
        self.assertFalse(is_authorized_message(msg, 583946323))

    def test_rejects_group_chat_even_from_allowed_user(self) -> None:
        msg = {
            "from": {"id": 583946323},
            "chat": {"id": -100123456, "type": "supergroup"},
            "text": "hi",
        }
        self.assertFalse(is_authorized_message(msg, 583946323))

    def test_format_incoming_message(self) -> None:
        update = {
            "update_id": 42,
            "message": {
                "message_id": 7,
                "date": 1700000000,
                "text": "Add task to Notion",
            },
        }
        formatted = format_incoming_message(update)
        assert formatted is not None
        self.assertEqual(formatted["update_id"], 42)
        self.assertEqual(formatted["message_id"], 7)
        self.assertEqual(formatted["text"], "Add task to Notion")
        self.assertFalse(formatted["is_edited"])


class TestStateStore(unittest.TestCase):
    def test_roundtrip_state(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = UpdateStateStore(Path(tmp) / "state.json")
            self.assertIsNone(store.get_last_update_id())
            store.set_last_update_id(12345)
            self.assertEqual(store.get_last_update_id(), 12345)


class TestConfigLoading(unittest.TestCase):
    def test_loads_from_env_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            env_path.write_text(
                "TELEGRAM_BOT_TOKEN=123:ABC\nTELEGRAM_ALLOWED_USER_ID=555\n",
                encoding="utf-8",
            )
            with patch.dict(os.environ, {}, clear=True):
                cfg = load_config(env_file=env_path)
                self.assertEqual(cfg.bot_token, "123:ABC")
                self.assertEqual(cfg.allowed_user_id, 555)

    def test_rejects_missing_token(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ValueError):
                load_config(env_file=Path("/nonexistent/.env"))


if __name__ == "__main__":
    unittest.main()
