"""Writes the log to bot.log. Messages and contact details are never logged by our code."""

import logging

from bot.config import PROJECT_DIR


def set_up_logging() -> None:
    """Our code logs every reply. Other packages log only warnings and errors."""
    logging.basicConfig(
        filename=PROJECT_DIR / "bot.log",
        encoding="utf-8",
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    logging.getLogger("bot").setLevel(logging.INFO)
