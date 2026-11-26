"""Entry point for running telegram-bot-mcp over stdio."""

from __future__ import annotations

import logging

from .server import mcp


def main() -> None:
    # Prevent httpx/httpcore from logging request URLs containing the bot token
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
