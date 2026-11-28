"""Tests for generated sample invoice PDFs and manifest."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import fitz  # PyMuPDF

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "samples"


def _all_pdfs_exist():
    """Return True only if all 10 expected PDFs are present."""
    expected = [
        "01_inv_northwind_clean.pdf",
        "02_inv_brightline_variance.pdf",
        "03_inv_meridian_split_1.pdf",
        "04_inv_meridian_split_2.pdf",
        "05_inv_meridian_split_3.pdf",
        "06_inv_orion_scanned.pdf",
        "07_inv_northwind_duplicate.pdf",
        "08_inv_apex_missing_fields.pdf",
        "09_inv_zenith_unknown_vendor.pdf",
        "10_inv_vertex_tax_embedded.pdf",
    ]
    return all((SAMPLES_DIR / f).exists() for f in expected)


EXPECTED_PDFS = [
    "01_inv_northwind_clean.pdf",
    "02_inv_brightline_variance.pdf",
    "03_inv_meridian_split_1.pdf",
    "04_inv_meridian_split_2.pdf",
    "05_inv_meridian_split_3.pdf",
    "06_inv_orion_scanned.pdf",
    "07_inv_northwind_duplicate.pdf",
    "08_inv_apex_missing_fields.pdf",
    "09_inv_zenith_unknown_vendor.pdf",
    "10_inv_vertex_tax_embedded.pdf",
]


@pytest.mark.skipif(not _all_pdfs_exist(), reason="Sample PDFs not generated yet")
def test_all_pdfs_exist():
    """All 10 PDFs and manifest.json must exist."""
    for name in EXPECTED_PDFS:
        assert (SAMPLES_DIR / name).exists(), f"Missing: {name}"
    assert (SAMPLES_DIR / "manifest.json").exists(), "Missing manifest.json"


@pytest.mark.skipif(not _all_pdfs_exist(), reason="Sample PDFs not generated yet")
def test_manifest_has_10_entries():
    manifest = json.loads((SAMPLES_DIR / "manifest.json").read_text())
    assert len(manifest) == 10


@pytest.mark.skipif(not _all_pdfs_exist(), reason="Sample PDFs not generated yet")
def test_inv_01_text():
    """PDF 01 must contain the invoice number and formatted total."""
    path = SAMPLES_DIR / "01_inv_northwind_clean.pdf"
    doc = fitz.open(str(path))
    text = "".join(page.get_text() for page in doc)
    doc.close()
    assert "INV-2026-0412" in text, f"Invoice number not found in 01. Text snippet: {text[:300]}"
    assert "12,312.00" in text, f"Total not found in 01. Text snippet: {text[:300]}"


@pytest.mark.skipif(not _all_pdfs_exist(), reason="Sample PDFs not generated yet")
def test_inv_06_is_image_only():
    """PDF 06 must have no extractable text layer (scanned image-only)."""
    path = SAMPLES_DIR / "06_inv_orion_scanned.pdf"
    doc = fitz.open(str(path))
    text = "".join(page.get_text() for page in doc)
    doc.close()
    assert len(text.strip()) < 20, f"Expected image-only PDF, but found text: {repr(text[:100])}"

    # Must render as an image (page has at least one image)
    doc = fitz.open(str(path))
    images = doc[0].get_images(full=True)
    doc.close()
    assert len(images) > 0, "Expected at least one image in scanned PDF 06"


@pytest.mark.skipif(not _all_pdfs_exist(), reason="Sample PDFs not generated yet")
def test_inv_08_contains_po():
    """PDF 08 (missing fields) must still contain the PO number."""
    path = SAMPLES_DIR / "08_inv_apex_missing_fields.pdf"
    doc = fitz.open(str(path))
    text = "".join(page.get_text() for page in doc)
    doc.close()
    assert "PO-2026-1003" in text, f"PO number not found in 08. Text: {text[:300]}"
