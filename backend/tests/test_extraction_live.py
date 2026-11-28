"""test_extraction_live.py — live LLM extraction tests.

Skipped unless RUN_LLM_TESTS=1 environment variable is set.
Marked with @pytest.mark.llm.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
EXPECTED_PATH = SAMPLES / "expected_extraction.json"

pytestmark = pytest.mark.llm


def _load_expected(fname: str) -> dict:
    data = json.loads(EXPECTED_PATH.read_text(encoding="utf-8"))
    for entry in data:
        if entry["file"] == fname:
            return entry
    return {}


def _extract(fname: str) -> "app.schemas.ExtractionResult":
    from app.pipeline.ingest import extract_document
    from app.pipeline.extract_fields import extract_with_cache
    from app.database import SessionLocal, init_db

    path = SAMPLES / fname
    doc = extract_document(path, fname)

    init_db()
    with SessionLocal() as session:
        return extract_with_cache(session, doc.file_hash, doc.text, use_cache=False)


@pytest.mark.llm
def test_live_01_northwind():
    """Live: invoice 01 matches expected ground truth."""
    result = _extract("01_inv_northwind_clean.pdf")
    exp = _load_expected("01_inv_northwind_clean.pdf")
    data = result.data

    assert data.vendor_name is not None, "vendor_name should not be null"
    assert exp["vendor_name"].lower() in data.vendor_name.lower(), (
        f"vendor_name: expected '{exp['vendor_name']}', got '{data.vendor_name}'"
    )
    assert data.invoice_number == exp["invoice_number"], (
        f"invoice_number: expected '{exp['invoice_number']}', got '{data.invoice_number}'"
    )
    assert data.invoice_date == exp["invoice_date"], (
        f"invoice_date: expected '{exp['invoice_date']}', got '{data.invoice_date}'"
    )
    assert data.po_reference == exp["po_reference"], (
        f"po_reference: expected '{exp['po_reference']}', got '{data.po_reference}'"
    )
    assert data.total is not None, "total should not be null"
    assert abs(float(data.total) - float(exp["total"])) <= 0.01, (
        f"total: expected {exp['total']}, got {data.total}"
    )


@pytest.mark.llm
def test_live_06_orion_scanned():
    """Live: invoice 06 (scanned) — no PO reference expected."""
    result = _extract("06_inv_orion_scanned.pdf")
    exp = _load_expected("06_inv_orion_scanned.pdf")
    data = result.data

    assert result.strategy != "cache", "Should not be from cache for no-cache run"
    assert data.po_reference is None, (
        f"po_reference should be null for invoice 06, got '{data.po_reference}'"
    )
    assert data.total is not None, "total should not be null"
    assert abs(float(data.total) - float(exp["total"])) <= 0.01, (
        f"total: expected {exp['total']}, got {data.total}"
    )


@pytest.mark.llm
def test_live_08_apex_missing():
    """Live: invoice 08 — no invoice number or date."""
    result = _extract("08_inv_apex_missing_fields.pdf")
    exp = _load_expected("08_inv_apex_missing_fields.pdf")
    data = result.data

    assert data.invoice_number is None, (
        f"invoice_number should be null for invoice 08, got '{data.invoice_number}'"
    )
    assert data.invoice_date is None, (
        f"invoice_date should be null for invoice 08, got '{data.invoice_date}'"
    )
    assert data.po_reference == exp["po_reference"], (
        f"po_reference: expected '{exp['po_reference']}', got '{data.po_reference}'"
    )
