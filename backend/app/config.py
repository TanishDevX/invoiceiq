"""Application configuration via pydantic-settings.

Loads from the repo-root .env (two levels above this file).
"""
from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve repo root .env  (backend/app/config.py -> backend/app -> backend -> repo root)
_ENV_FILE = Path(__file__).resolve().parent.parent.parent / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    DATABASE_URL: str = "sqlite:///./invoiceiq.db"
    GROQ_API_KEY: str = ""
    LLM_MODEL: str = "openai/gpt-oss-120b"
    LLM_FALLBACK_MODEL: str = "openai/gpt-oss-20b"
    STAGE_MIN_DELAY_MS: int = 0
    STAGE_DELAY_MS: int = 0
    OCR_PROVIDER: str = "auto"
    OCR_SPACE_API_KEY: str = ""


settings = Settings()
