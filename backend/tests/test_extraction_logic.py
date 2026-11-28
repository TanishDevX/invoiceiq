"""test_extraction_logic.py — offline tests for extract_with_cache using a fake LLM."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.schemas import ExtractionResult, FieldConfidence, InvoiceData

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_invoice_data(**kwargs) -> InvoiceData:
    defaults = dict(
        vendor_name="Test Vendor Inc.",
        invoice_number="INV-001",
        invoice_date="2026-01-01",
        total=100.0,
        confidence=FieldConfidence(vendor_name=0.9, invoice_number=0.9, invoice_date=0.9, total=0.9),
    )
    defaults.update(kwargs)
    return InvoiceData(**defaults)


_FAKE_DATA = _make_invoice_data()
_FAKE_HASH = "abc123def456"
_FAKE_TEXT = "Invoice test text"

# ---------------------------------------------------------------------------
# Fixtures: use in-memory SQLite test DB (from conftest)
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_cache_miss_calls_model_and_writes_cache(db_session):
    """Cache miss: model called once, result written to cache."""
    from app.pipeline.extract_fields import extract_with_cache
    from app.models import ExtractionCache

    call_count = 0

    def fake_extract(text, model_name):
        nonlocal call_count
        call_count += 1
        return _FAKE_DATA, "json_schema"

    with patch("app.pipeline.extract_fields.extract_invoice_data", side_effect=fake_extract):
        result = extract_with_cache(db_session, _FAKE_HASH, _FAKE_TEXT, use_cache=True)

    assert call_count == 1, "Model should be called exactly once on cache miss"
    assert result.from_cache is False
    assert result.data.vendor_name == "Test Vendor Inc."

    # Cache row should now exist
    from app.llm import PROMPT_VERSION
    from app.config import settings
    cache_key = f"{settings.LLM_MODEL}|{PROMPT_VERSION}"
    cached = db_session.get(ExtractionCache, (_FAKE_HASH, cache_key))
    assert cached is not None, "ExtractionCache row should have been written"


def test_cache_hit_returns_without_model_call(db_session):
    """Second call with same hash returns from cache (zero model calls)."""
    from app.pipeline.extract_fields import extract_with_cache

    call_count = 0

    def fake_extract(text, model_name):
        nonlocal call_count
        call_count += 1
        return _FAKE_DATA, "json_schema"

    # Seed the cache
    with patch("app.pipeline.extract_fields.extract_invoice_data", side_effect=fake_extract):
        extract_with_cache(db_session, _FAKE_HASH + "_hit", _FAKE_TEXT, use_cache=True)
    assert call_count == 1

    # Second call — should not call the model
    with patch("app.pipeline.extract_fields.extract_invoice_data", side_effect=fake_extract):
        result = extract_with_cache(db_session, _FAKE_HASH + "_hit", _FAKE_TEXT, use_cache=True)
    assert call_count == 1, "Model should NOT be called on cache hit"
    assert result.from_cache is True


def test_primary_failure_falls_back_to_secondary(db_session):
    """Primary model 429 → fallback model is called."""
    from app.pipeline.extract_fields import extract_with_cache

    call_log = []

    def fake_extract(text, model_name):
        call_log.append(model_name)
        from app.config import settings
        if model_name == settings.LLM_MODEL:
            raise Exception("429: rate limit exceeded")
        return _FAKE_DATA, "json_schema"

    unique_hash = _FAKE_HASH + "_fallback"
    with patch("app.pipeline.extract_fields.extract_invoice_data", side_effect=fake_extract):
        result = extract_with_cache(db_session, unique_hash, _FAKE_TEXT, use_cache=True)

    from app.config import settings
    assert settings.LLM_MODEL in call_log, "Primary model should be tried"
    assert settings.LLM_FALLBACK_MODEL in call_log, "Fallback model should be tried"
    assert result.model_used == settings.LLM_FALLBACK_MODEL
    assert result.from_cache is False


def test_both_models_fail_raises_extraction_error(db_session):
    """Both primary and fallback failing raises ExtractionError."""
    from app.pipeline.extract_fields import ExtractionError, extract_with_cache

    def fake_extract(text, model_name):
        raise Exception("429: everything is broken")

    unique_hash = _FAKE_HASH + "_both_fail"
    with pytest.raises(ExtractionError):
        with patch("app.pipeline.extract_fields.extract_invoice_data", side_effect=fake_extract):
            extract_with_cache(db_session, unique_hash, _FAKE_TEXT, use_cache=True)


def test_cache_key_changes_on_prompt_version(db_session):
    """Changing PROMPT_VERSION causes a new cache miss (different key)."""
    from app.pipeline.extract_fields import extract_with_cache
    from app.models import ExtractionCache
    import app.llm as llm_module

    unique_hash = _FAKE_HASH + "_version"
    call_count = 0

    def fake_extract(text, model_name):
        nonlocal call_count
        call_count += 1
        return _FAKE_DATA, "json_schema"

    # First extraction with version "v1"
    original_version = llm_module.PROMPT_VERSION
    llm_module.PROMPT_VERSION = "v_test_1"
    with patch("app.pipeline.extract_fields.extract_invoice_data", side_effect=fake_extract):
        with patch("app.pipeline.extract_fields.PROMPT_VERSION", "v_test_1"):
            extract_with_cache(db_session, unique_hash, _FAKE_TEXT, use_cache=True)

    assert call_count == 1

    # Second extraction with version "v2" — should be a cache miss
    llm_module.PROMPT_VERSION = "v_test_2"
    with patch("app.pipeline.extract_fields.extract_invoice_data", side_effect=fake_extract):
        with patch("app.pipeline.extract_fields.PROMPT_VERSION", "v_test_2"):
            extract_with_cache(db_session, unique_hash, _FAKE_TEXT, use_cache=True)

    assert call_count == 2, "New prompt version should trigger a cache miss"

    llm_module.PROMPT_VERSION = original_version


def test_nothing_cached_on_failure(db_session):
    """Cache should not be written when extraction fails."""
    from app.pipeline.extract_fields import ExtractionError, extract_with_cache
    from app.models import ExtractionCache
    import app.llm as llm_module

    unique_hash = _FAKE_HASH + "_no_cache_fail"

    def fake_extract(text, model_name):
        raise Exception("429: fail always")

    with pytest.raises(ExtractionError):
        with patch("app.pipeline.extract_fields.extract_invoice_data", side_effect=fake_extract):
            extract_with_cache(db_session, unique_hash, _FAKE_TEXT, use_cache=True)

    from app.config import settings
    cache_key = f"{settings.LLM_MODEL}|{llm_module.PROMPT_VERSION}"
    cached = db_session.get(ExtractionCache, (unique_hash, cache_key))
    assert cached is None, "Nothing should be cached on failure"
