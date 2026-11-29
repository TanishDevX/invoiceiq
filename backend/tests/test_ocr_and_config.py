"""Unit tests for OCR provider selection, OCR.space parsing, DATABASE_URL normalisation, and reset cache preservation."""
from __future__ import annotations

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app import database as db_mod
from app.main import app
from app.models import ExtractionCache
from app.ocr import OCRUnavailableError, parse_ocrspace_response, resolve_ocr_provider


def test_resolve_ocr_provider_modes():
    with patch("app.ocr._local_importable", return_value=True):
        assert resolve_ocr_provider("auto", "") == "local"
        assert resolve_ocr_provider("local", "") == "local"
        assert resolve_ocr_provider("none", "key") == "none"
        assert resolve_ocr_provider("ocrspace", "key") == "ocrspace"
        assert resolve_ocr_provider("ocrspace", "") == "none"

    with patch("app.ocr._local_importable", return_value=False):
        assert resolve_ocr_provider("auto", "") == "none"
        assert resolve_ocr_provider("auto", "my-key") == "ocrspace"
        assert resolve_ocr_provider("local", "my-key") == "none"


def test_parse_ocrspace_response_success():
    payload = {
        "IsErroredOnProcessing": False,
        "ParsedResults": [{"ParsedText": "Invoice ORN-5521\nTotal $9,600.00", "ErrorMessage": ""}],
    }
    text, conf = parse_ocrspace_response(payload)
    assert "ORN-5521" in text
    assert conf > 0


def test_parse_ocrspace_response_body_error():
    payload = {
        "IsErroredOnProcessing": True,
        "ErrorMessage": ["File failed validation"],
        "ParsedResults": [],
    }
    with pytest.raises(OCRUnavailableError, match="OCR service failed"):
        parse_ocrspace_response(payload)


def test_parse_ocrspace_response_empty_results():
    with pytest.raises(OCRUnavailableError, match="empty ParsedResults"):
        parse_ocrspace_response({"IsErroredOnProcessing": False, "ParsedResults": []})


def test_database_url_normalisation():
    assert db_mod._normalise_url("postgres://u:p@h/db?sslmode=require") == "postgresql+psycopg://u:p@h/db?sslmode=require"
    assert db_mod._normalise_url("postgresql://u:p@h/db?sslmode=require") == "postgresql+psycopg://u:p@h/db?sslmode=require"
    assert db_mod._normalise_url("postgresql+psycopg://u:p@h/db?sslmode=require") == "postgresql+psycopg://u:p@h/db?sslmode=require"
    assert db_mod._normalise_url("sqlite:///./invoiceiq.db") == "sqlite:///./invoiceiq.db"


def test_health_with_unset_keys(monkeypatch):
    monkeypatch.setattr("app.main.settings.GROQ_API_KEY", "")
    monkeypatch.setattr("app.main.settings.OCR_SPACE_API_KEY", "")
    client = TestClient(app)
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["llm_configured"] is False
    assert "ocr_provider" in body
    assert "ocr_available" in body


def test_admin_reset_preserves_extraction_cache():
    client = TestClient(app)
    with db_mod.SessionLocal() as db:
        db.merge(ExtractionCache(
            file_hash="deadbeef1234",
            model="test-model",
            payload={"invoice_number": "INV-CACHE-1"},
        ))
        db.commit()

    res = client.post("/api/admin/reset")
    assert res.status_code == 200

    with db_mod.SessionLocal() as db:
        cached = db.get(ExtractionCache, ("deadbeef1234", "test-model"))
        assert cached is not None
        assert cached.payload["invoice_number"] == "INV-CACHE-1"
