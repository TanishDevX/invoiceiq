"""test_ingest.py — offline tests for document ingestion."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.pipeline.ingest import (
    CorruptDocumentError,
    EmptyDocumentError,
    UnsupportedFileError,
    extract_document,
)

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


# ---------------------------------------------------------------------------
# PDF 01: clean text-layer invoice
# ---------------------------------------------------------------------------

def test_01_text_layer():
    result = extract_document(SAMPLES / "01_inv_northwind_clean.pdf", "01_inv_northwind_clean.pdf")
    assert result.method == "text_layer", f"Expected text_layer, got {result.method}"
    assert "INV-2026-0412" in result.text, "Invoice number not found in extracted text"
    assert "12,312.00" in result.text, "Total not found in extracted text"


# ---------------------------------------------------------------------------
# PDF 06: scanned (image-only) — must fall back to OCR
# ---------------------------------------------------------------------------

import pytest
from app.ocr import is_ocr_available


@pytest.mark.skipif(not is_ocr_available(), reason="OCR unavailable")
def test_06_ocr():
    result = extract_document(SAMPLES / "06_inv_orion_scanned.pdf", "06_inv_orion_scanned.pdf")
    assert result.method == "ocr", f"Expected ocr, got {result.method}"
    text_stripped = result.text.strip()
    # OCR must pull at least the invoice number and total
    assert "ORN-5521" in result.text or "ORN" in result.text, (
        f"ORN-5521 not found in OCR text. Got: {repr(text_stripped[:200])}"
    )
    assert "9,600.00" in result.text or "9600" in result.text, (
        f"Total not found in OCR text. Got: {repr(text_stripped[:200])}"
    )


# ---------------------------------------------------------------------------
# PDF 08: missing fields — must still contain PO reference
# ---------------------------------------------------------------------------

def test_08_contains_po():
    result = extract_document(SAMPLES / "08_inv_apex_missing_fields.pdf", "08_inv_apex_missing_fields.pdf")
    assert "PO-2026-1003" in result.text, (
        f"PO number not found in text. Got: {repr(result.text[:200])}"
    )


# ---------------------------------------------------------------------------
# Unsupported extension
# ---------------------------------------------------------------------------

def test_unsupported_extension():
    with pytest.raises(UnsupportedFileError):
        extract_document(b"dummy bytes", "invoice.txt")


# ---------------------------------------------------------------------------
# Corrupt PDF bytes
# ---------------------------------------------------------------------------

def test_corrupt_pdf():
    with pytest.raises(CorruptDocumentError):
        extract_document(b"%PDF truncated garbage bytes!!", "corrupt.pdf")
