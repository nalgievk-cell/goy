"""Application configuration loaded from .env / environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Always load the .env next to app.py, even if the process was started from
# another directory (for example by a scheduler).
load_dotenv(BASE_DIR / ".env")


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name, default) or default).strip()


def _env_int(name: str, default: int) -> int:
    raw = _env(name, str(default))
    try:
        return int(raw)
    except (TypeError, ValueError):
        return default


def _env_float(name: str, default: float) -> float:
    raw = _env(name, str(default))
    try:
        return float(raw)
    except (TypeError, ValueError):
        return default


def _env_bool(name: str, default: bool = False) -> bool:
    raw = _env(name, "1" if default else "0").lower()
    return raw in {"1", "true", "yes", "on", "y"}


def _as_path(value: str) -> str:
    path = Path(value)
    if not path.is_absolute():
        path = BASE_DIR / path
    return str(path)


@dataclass(frozen=True)
class Settings:
    # Telegram credentials
    bot_token: str = _env("BOT_TOKEN")
    owner_id: int = _env_int("OWNER_ID", 0)
    api_id: int = _env_int("API_ID", 0)
    api_hash: str = _env("API_HASH")
    session_name: str = _as_path(_env("SESSION_NAME", "tg_user"))

    # Storage
    database_path: str = _as_path(_env("DATABASE_PATH", "channels.sqlite3"))
    max_channels: int = _env_int("MAX_CHANNELS", 1000)

    # Telegram Mini App API (keep localhost behind an HTTPS reverse proxy).
    web_host: str = _env("WEB_HOST", "127.0.0.1")
    web_port: int = _env_int("WEB_PORT", 8765)
    web_app_url: str = _env("WEB_APP_URL")

    # Search depth / throughput
    search_limit: int = _env_int("SEARCH_LIMIT", 50)
    search_pages: int = _env_int("SEARCH_PAGES", 2)
    request_delay: float = _env_float("REQUEST_DELAY", 0.8)
    max_flood_wait: int = _env_int("MAX_FLOOD_WAIT", 300)
    query_limit: int = _env_int("QUERY_LIMIT", 0)
    progress_every: int = _env_int("PROGRESS_EVERY", 5)

    # Link / related-channel crawling
    link_depth: int = _env_int("LINK_DEPTH", 1)
    max_links_per_channel: int = _env_int("MAX_LINKS_PER_CHANNEL", 12)
    max_recommendations: int = _env_int("MAX_RECOMMENDATIONS", 8)
    enable_link_crawl: bool = _env_bool("ENABLE_LINK_CRAWL", True)
    enable_recommendations: bool = _env_bool("ENABLE_RECOMMENDATIONS", True)

    # Optional seed catalog channels (comma separated usernames)
    catalog_channels: tuple[str, ...] = tuple(
        item.strip().lstrip("@")
        for item in _env("CATALOG_CHANNELS", "").split(",")
        if item.strip()
    )

    # Optional LLM classifier
    llm_enabled: bool = _env_bool("LLM_ENABLED", False)
    llm_provider: str = _env("LLM_PROVIDER", "openai").lower()
    llm_api_key: str = _env("LLM_API_KEY")
    llm_model: str = _env("LLM_MODEL", "gpt-4o-mini")
    llm_base_url: str = _env("LLM_BASE_URL", "https://api.openai.com/v1")
    llm_timeout: float = _env_float("LLM_TIMEOUT", 30.0)
    llm_classify_all: bool = _env_bool("LLM_CLASSIFY_ALL", False)

    # Legacy data migration / maintenance
    reclassify_on_start: bool = _env_bool("RECLASSIFY_ON_START", True)

    log_level: str = _env("LOG_LEVEL", "INFO").upper()

    def missing_required(self) -> list[str]:
        missing: list[str] = []
        if not self.bot_token:
            missing.append("BOT_TOKEN")
        if not self.owner_id:
            missing.append("OWNER_ID")
        if not self.api_id:
            missing.append("API_ID")
        if not self.api_hash:
            missing.append("API_HASH")
        return missing


settings = Settings()
