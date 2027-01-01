"""Settings, read from environment variables or the .env file."""

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_DIR = Path(__file__).parent.parent
load_dotenv(PROJECT_DIR / ".env")

CHROMA_DIR = PROJECT_DIR / "chroma_db"

LLM_MODEL = os.getenv("LLM_MODEL") or "gemini-3.5-flash-lite"
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL") or "gemini-embedding-2"


class ConfigError(Exception):
    """A setting is missing or wrong. The message says how to fix it."""


def check_provider(name: str) -> None:
    """Only Gemini is supported, so fail clearly if another provider is set."""
    provider = os.getenv(name) or "gemini"
    if provider.lower() != "gemini":
        raise ConfigError(f"{name} is '{provider}', but only 'gemini' is supported.")


def _read_key(name: str) -> str:
    key = (os.getenv(name) or "").strip()
    return "" if key.startswith("your-") else key  # ignore the example value


def get_llm_key() -> str:
    key = _read_key("LLM_API_KEY")
    if not key:
        raise ConfigError("LLM_API_KEY is not set. Copy .env.example to .env and add your key.")
    return key


def get_embedding_key() -> str:
    """Uses LLM_API_KEY if no separate key is set, as one Gemini key covers both."""
    return _read_key("EMBEDDING_API_KEY") or get_llm_key()
