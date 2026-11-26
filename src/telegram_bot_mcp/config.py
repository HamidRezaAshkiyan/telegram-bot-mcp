"""Configuration loading and validation for telegram-bot-mcp."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

DEFAULT_STATE_FILE = Path.home() / ".config" / "telegram-bot-mcp" / "state.json"


@dataclass(frozen=True)
class TelegramConfig:
    bot_token: str
    allowed_user_id: int
    state_file: Path
    proxy_url: str | None = None
    api_base_url: str = "https://api.telegram.org"


def load_config(env_file: str | Path | None = None) -> TelegramConfig:
    """Load configuration from environment variables and optional .env file."""
    explicit_env = env_file or os.environ.get("TELEGRAM_ENV_FILE")
    if explicit_env:
        env_path = Path(explicit_env).expanduser()
        if env_path.is_file():
            load_dotenv(env_path, override=False)
    else:
        # Fallback: check .env in current working directory or repo root
        cwd_env = Path.cwd() / ".env"
        repo_env = Path(__file__).resolve().parents[2] / ".env"
        for candidate in (cwd_env, repo_env):
            if candidate.is_file():
                load_dotenv(candidate, override=False)
                break

    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not bot_token:
        raise ValueError(
            "TELEGRAM_BOT_TOKEN is required. Set it in the environment or .env file."
        )

    raw_user_id = os.environ.get("TELEGRAM_ALLOWED_USER_ID", "").strip()
    if not raw_user_id:
        raise ValueError(
            "TELEGRAM_ALLOWED_USER_ID is required. Set your numeric Telegram user ID."
        )
    try:
        allowed_user_id = int(raw_user_id)
    except ValueError as exc:
        raise ValueError(
            f"TELEGRAM_ALLOWED_USER_ID must be a positive integer, got {raw_user_id!r}"
        ) from exc
    if allowed_user_id <= 0:
        raise ValueError("TELEGRAM_ALLOWED_USER_ID must be a positive integer.")

    raw_state = os.environ.get("TELEGRAM_STATE_FILE", "").strip()
    state_file = Path(raw_state).expanduser() if raw_state else DEFAULT_STATE_FILE

    proxy_url = os.environ.get("TELEGRAM_PROXY_URL", "").strip() or None
    api_base_url = (
        os.environ.get("TELEGRAM_API_BASE_URL", "https://api.telegram.org")
        .strip()
        .rstrip("/")
    )

    return TelegramConfig(
        bot_token=bot_token,
        allowed_user_id=allowed_user_id,
        state_file=state_file,
        proxy_url=proxy_url,
        api_base_url=api_base_url,
    )
