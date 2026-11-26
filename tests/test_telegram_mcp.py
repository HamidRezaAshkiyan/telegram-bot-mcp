"""Unit tests for telegram_bot_mcp."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from telegram_bot_mcp.config import TelegramConfig, load_config
from telegram_bot_mcp.telegram_client import (
    TOPIC_ICON_COLORS,
    TelegramBotClient,
    UpdateStateStore,
    build_input_rich_message,
    chunk_text,
    format_incoming_message,
    is_authorized_message,
    resolve_topic_icon_color,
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

    def test_format_incoming_message_with_topic(self) -> None:
        update = {
            "update_id": 42,
            "message": {
                "message_id": 7,
                "message_thread_id": 99,
                "is_topic_message": True,
                "date": 1700000000,
                "text": "Add task to Notion",
            },
        }
        formatted = format_incoming_message(update)
        assert formatted is not None
        self.assertEqual(formatted["update_id"], 42)
        self.assertEqual(formatted["message_id"], 7)
        self.assertEqual(formatted["message_thread_id"], 99)
        self.assertTrue(formatted["is_topic_message"])
        self.assertEqual(formatted["text"], "Add task to Notion")
        self.assertFalse(formatted["is_edited"])


class TestRichMessageAndTopics(unittest.TestCase):
    def test_build_input_rich_message_markdown(self) -> None:
        rm = build_input_rich_message(markdown="# Hello\n**bold**", is_rtl=True)
        self.assertEqual(rm, {"markdown": "# Hello\n**bold**", "is_rtl": True})

    def test_build_input_rich_message_requires_exactly_one(self) -> None:
        with self.assertRaises(ValueError):
            build_input_rich_message()
        with self.assertRaises(ValueError):
            build_input_rich_message(markdown="a", html="<b>a</b>")

    def test_resolve_topic_icon_color(self) -> None:
        self.assertEqual(resolve_topic_icon_color("blue"), TOPIC_ICON_COLORS["blue"])
        self.assertEqual(resolve_topic_icon_color(7322096), 7322096)
        self.assertIsNone(resolve_topic_icon_color(None))
        with self.assertRaises(ValueError):
            resolve_topic_icon_color("orange")
        with self.assertRaises(ValueError):
            resolve_topic_icon_color(12345)


class TestClientApiPayloads(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = TelegramConfig(
            bot_token="123:TEST",
            allowed_user_id=583946323,
            state_file=Path(tempfile.mkdtemp()) / "state.json",
        )
        self.client = TelegramBotClient(self.cfg)

    def test_send_rich_message_payload(self) -> None:
        self.client._request = MagicMock(
            return_value={"message_id": 10, "message_thread_id": 77, "date": 1700000001}
        )
        res = self.client.send_rich_message(
            markdown="# Title\n- item 1",
            message_thread_id=77,
            is_rtl=True,
            reply_to_message_id=5,
        )
        self.client._request.assert_called_once_with(
            "sendRichMessage",
            {
                "chat_id": 583946323,
                "rich_message": {"markdown": "# Title\n- item 1", "is_rtl": True},
                "disable_notification": False,
                "message_thread_id": 77,
                "reply_parameters": {"message_id": 5},
            },
        )
        self.assertEqual(res[0]["format"], "rich_markdown")
        self.assertEqual(res[0]["message_thread_id"], 77)

    def test_send_message_draft_thinking_and_rich(self) -> None:
        self.client._request = MagicMock(return_value=True)

        # Empty text -> Thinking... placeholder via sendMessageDraft
        r1 = self.client.send_message_draft(draft_id=1, text="", message_thread_id=77)
        self.assertEqual(r1["mode"], "thinking_placeholder")
        self.client._request.assert_called_with(
            "sendMessageDraft",
            {"chat_id": 583946323, "draft_id": 1, "text": "", "message_thread_id": 77},
        )

        # Rich markdown draft -> sendRichMessageDraft
        r2 = self.client.send_message_draft(
            draft_id=1,
            text="**Streaming**...",
            message_thread_id=77,
            can_stop=True,
        )
        self.assertEqual(r2["mode"], "rich_markdown")
        self.client._request.assert_called_with(
            "sendRichMessageDraft",
            {
                "chat_id": 583946323,
                "draft_id": 1,
                "rich_message": {"markdown": "**Streaming**..."},
                "message_thread_id": 77,
                "can_stop": True,
            },
        )

        with self.assertRaises(ValueError):
            self.client.send_message_draft(draft_id=0, text="hi")

    def test_create_forum_topic_payload(self) -> None:
        self.client._request = MagicMock(
            return_value={
                "message_thread_id": 124,
                "name": "Notion Tasks",
                "icon_color": 7322096,
            }
        )
        res = self.client.create_forum_topic(name="Notion Tasks", icon_color="blue")
        self.client._request.assert_called_once_with(
            "createForumTopic",
            {"chat_id": 583946323, "name": "Notion Tasks", "icon_color": 7322096},
        )
        self.assertEqual(res["message_thread_id"], 124)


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
