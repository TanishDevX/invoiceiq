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

    # Business rules & thresholds (defaults match Phase 3 behavior)
    CONFIDENCE_THRESHOLD: float = 0.7
    AMOUNT_MATH_TOLERANCE_CENTS: int = 2
    VARIANCE_PASS_THRESHOLD: float = 0.01
    VARIANCE_WARN_THRESHOLD: float = 0.05
    VENDOR_FUZZY_THRESHOLD: float = 90.0
    DUPLICATE_DATE_WINDOW_DAYS: int = 3
    PO_INFERENCE_MIN_SCORE: float = 0.6
    PO_INFERENCE_MARGIN: float = 0.1

    # Operational & UI metrics
    MANUAL_MINUTES_PER_INVOICE: int = 8
    POLLING_INTERVAL_MS: int = 2000
    LLM_TIMEOUT_SECONDS: float = 30.0
    LLM_MAX_RETRIES: int = 2


settings = Settings()
