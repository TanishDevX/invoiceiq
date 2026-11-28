"""Cached LLM extraction for invoice documents.

Checks ExtractionCache before calling the LLM. Falls back to LLM_FALLBACK_MODEL
on rate-limit, timeout, or model-not-found errors from the primary model.
"""
from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.config import settings
from app.llm import PROMPT_VERSION, extract_invoice_data
from app.models import ExtractionCache
from app.schemas import ExtractionResult, InvoiceData

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Custom exception
# ---------------------------------------------------------------------------


class ExtractionError(Exception):
    """Raised when both primary and fallback models fail."""


# ---------------------------------------------------------------------------
# Retry-worthy error detection
# ---------------------------------------------------------------------------

_RETRY_SUBSTRINGS = (
    "429",
    "rate limit",
    "rate_limit",
    "timeout",
    "timed out",
    "model not found",
    "model_not_found",
    "not found",
    "service unavailable",
    "503",
    "502",
)


def _should_retry(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(s in msg for s in _RETRY_SUBSTRINGS)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def extract_with_cache(
    session: Session,
    file_hash: str,
    text: str,
    use_cache: bool = True,
) -> ExtractionResult:
    """Extract invoice fields, using the DB cache when available.

    Args:
        session:    Active SQLAlchemy session.
        file_hash:  SHA-256 of the raw file bytes (cache key component).
        text:       Document text to extract from.
        use_cache:  Set False to bypass the cache (always call the LLM).

    Returns:
        ExtractionResult

    Raises:
        ExtractionError: If both primary and fallback models fail.
    """
    primary_model = settings.LLM_MODEL
    fallback_model = settings.LLM_FALLBACK_MODEL
    cache_model_key = f"{primary_model}|{PROMPT_VERSION}"

    # --- Cache lookup ---
    if use_cache:
        cached = session.get(ExtractionCache, (file_hash, cache_model_key))
        if cached is not None:
            try:
                data = InvoiceData.model_validate(cached.payload)
                return ExtractionResult(
                    data=data,
                    model_used=primary_model,
                    from_cache=True,
                    strategy="cache",
                    latency_ms=0,
                )
            except Exception as e:
                logger.warning("Cache payload invalid, re-extracting: %s", e)

    # --- Live call: primary model ---
    t0 = time.monotonic()
    model_used = primary_model
    strategy = "unknown"
    data: Optional[InvoiceData] = None
    primary_error: Optional[Exception] = None

    try:
        data, strategy = extract_invoice_data(text, primary_model)
    except Exception as exc:
        primary_error = exc
        if _should_retry(exc):
            logger.warning(
                "Primary model '%s' failed (%s); retrying with fallback '%s'.",
                primary_model,
                exc,
                fallback_model,
            )
            try:
                data, strategy = extract_invoice_data(text, fallback_model)
                model_used = fallback_model
            except Exception as exc2:
                raise ExtractionError(
                    f"Both extraction models failed. "
                    f"Primary ({primary_model}): {_safe_msg(exc)}. "
                    f"Fallback ({fallback_model}): {_safe_msg(exc2)}."
                ) from exc2
        else:
            raise ExtractionError(
                f"Extraction failed with model '{primary_model}': {_safe_msg(exc)}"
            ) from exc

    latency_ms = int((time.monotonic() - t0) * 1000)

    # --- Write to cache (only on success) ---
    if use_cache and data is not None:
        try:
            payload_dict = json.loads(data.model_dump_json())
            existing = session.get(ExtractionCache, (file_hash, cache_model_key))
            if existing is None:
                entry = ExtractionCache(
                    file_hash=file_hash,
                    model=cache_model_key,
                    payload=payload_dict,
                    created_at=datetime.now(timezone.utc),
                )
                session.add(entry)
            else:
                existing.payload = payload_dict
                existing.created_at = datetime.now(timezone.utc)
            session.commit()
        except Exception as e:
            logger.warning("Failed to write extraction cache: %s", e)
            session.rollback()

    return ExtractionResult(
        data=data,
        model_used=model_used,
        from_cache=False,
        strategy=strategy,
        latency_ms=latency_ms,
    )


def _safe_msg(exc: Exception) -> str:
    """Return error message with connection strings stripped."""
    msg = str(exc)
    # Never include DATABASE_URL patterns
    for bad in ("postgresql://", "sqlite:///", "postgres://"):
        if bad in msg:
            msg = msg[: msg.index(bad)] + "[REDACTED]"
            break
    return msg[:300]
