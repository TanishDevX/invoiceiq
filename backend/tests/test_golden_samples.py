"""Golden end-to-end test for samples 01..10 using SQLite in-memory and deterministic extraction."""
from __future__ import annotations

from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models import Invoice
from app.pipeline.graph import PipelineDependencies
from app.pipeline.runner import create_invoice, run_pipeline
from app.schemas import ExtractionResult, FieldConfidence, InvoiceData, LineItem
from scripts.seed_db import _seed_reference_data

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "samples"

EXPECTED_DECISIONS = [
    ("01_inv_northwind_clean.pdf", "APPROVE"),
    ("02_inv_brightline_variance.pdf", "REVIEW"),
    ("03_inv_meridian_split_1.pdf", "APPROVE"),
    ("04_inv_meridian_split_2.pdf", "APPROVE"),
    ("05_inv_meridian_split_3.pdf", "REJECT"),
    ("06_inv_orion_scanned.pdf", "REVIEW"),
    ("07_inv_northwind_duplicate.pdf", "REJECT"),
    ("08_inv_apex_missing_fields.pdf", "HOLD"),
    ("09_inv_zenith_unknown_vendor.pdf", "REJECT"),
    ("10_inv_vertex_tax_embedded.pdf", "APPROVE"),
]

_HIGH_CONF = FieldConfidence(vendor_name=0.98, invoice_number=0.98, invoice_date=0.98, total=0.98)
_LOW_CONF = FieldConfidence(vendor_name=0.85, invoice_number=0.62, invoice_date=0.85, total=0.85)

# Deterministic offline extractions matching expected_extraction.json + data/po_lines.csv
_FIXTURE_EXTRACTIONS: dict[str, dict] = {
    "01_inv_northwind_clean.pdf": {
        "vendor_name": "Northwind Office Supplies Inc.",
        "invoice_number": "INV-2026-0412",
        "invoice_date": "2026-11-03",
        "po_reference": "PO-2026-1001",
        "currency": "USD",
        "subtotal": 11400.00,
        "tax_amount": 912.00,
        "total": 12312.00,
        "confidence": _HIGH_CONF,
        "line_items": [
            {"description": "Ergonomic office chairs", "quantity": 8, "unit_price": 850.0, "amount": 6800.0},
            {"description": "Standing desk converters", "quantity": 6, "unit_price": 600.0, "amount": 3600.0},
            {"description": "Desk supplies bundle", "quantity": 1, "unit_price": 1000.0, "amount": 1000.0},
        ],
    },
    "02_inv_brightline_variance.pdf": {
        "vendor_name": "Brightline Logistics LLC",
        "invoice_number": "BL-88317",
        "invoice_date": "2026-11-05",
        "po_reference": "PO-2026-1002",
        "currency": "USD",
        "subtotal": 8962.50,
        "tax_amount": 0.0,
        "total": 8962.50,
        "confidence": _HIGH_CONF,
        "line_items": [
            {"description": "Freight & logistics services Q4", "quantity": 1, "unit_price": 8962.50, "amount": 8962.50},
        ],
    },
    "03_inv_meridian_split_1.pdf": {
        "vendor_name": "Meridian Facilities Management",
        "invoice_number": "MFM-2026-117",
        "invoice_date": "2026-10-31",
        "po_reference": "PO-2026-1004",
        "currency": "USD",
        "subtotal": 20000.00,
        "tax_amount": 0.0,
        "total": 20000.00,
        "confidence": _HIGH_CONF,
        "line_items": [{"description": "Facilities maintenance annual contract", "quantity": 1, "unit_price": 20000.0, "amount": 20000.0}],
    },
    "04_inv_meridian_split_2.pdf": {
        "vendor_name": "Meridian Facilities Management",
        "invoice_number": "MFM-2026-131",
        "invoice_date": "2026-11-14",
        "po_reference": "PO-2026-1004",
        "currency": "USD",
        "subtotal": 20000.00,
        "tax_amount": 0.0,
        "total": 20000.00,
        "confidence": _HIGH_CONF,
        "line_items": [{"description": "Facilities maintenance annual contract", "quantity": 1, "unit_price": 20000.0, "amount": 20000.0}],
    },
    "05_inv_meridian_split_3.pdf": {
        "vendor_name": "Meridian Facilities Management",
        "invoice_number": "MFM-2026-142",
        "invoice_date": "2026-11-24",
        "po_reference": "PO-2026-1004",
        "currency": "USD",
        "subtotal": 15000.00,
        "tax_amount": 0.0,
        "total": 15000.00,
        "confidence": _HIGH_CONF,
        "line_items": [{"description": "Facilities maintenance annual contract", "quantity": 1, "unit_price": 15000.0, "amount": 15000.0}],
    },
    "06_inv_orion_scanned.pdf": {
        "vendor_name": "Orion Packaging Co.",
        "invoice_number": "ORN-5521",
        "invoice_date": "2026-11-10",
        "po_reference": None,
        "currency": "USD",
        "subtotal": 9600.00,
        "tax_amount": 0.0,
        "total": 9600.00,
        "confidence": _LOW_CONF,
        "line_items": [
            {"description": "Corrugated boxes 24x18x12", "quantity": 2000, "unit_price": 3.20, "amount": 6400.0},
            {"description": "Corrugated boxes 12x12x8", "quantity": 2000, "unit_price": 1.60, "amount": 3200.0},
        ],
    },
    "07_inv_northwind_duplicate.pdf": {
        "vendor_name": "Northwind Office Supplies Inc.",
        "invoice_number": "INV2026-0412",
        "invoice_date": "2026-11-03",
        "po_reference": "PO-2026-1001",
        "currency": "USD",
        "subtotal": 11400.00,
        "tax_amount": 912.00,
        "total": 12312.00,
        "confidence": _HIGH_CONF,
        "line_items": [
            {"description": "Ergonomic office chairs", "quantity": 8, "unit_price": 850.0, "amount": 6800.0},
        ],
    },
    "08_inv_apex_missing_fields.pdf": {
        "vendor_name": "Apex Cloud Services Ltd",
        "invoice_number": None,
        "invoice_date": None,
        "po_reference": "PO-2026-1003",
        "currency": "USD",
        "subtotal": 2000.00,
        "tax_amount": 0.0,
        "total": 2000.00,
        "confidence": _HIGH_CONF,
        "line_items": [],
    },
    "09_inv_zenith_unknown_vendor.pdf": {
        "vendor_name": "Zenith Ventures LLC",
        "invoice_number": "INV-7781",
        "invoice_date": "2026-11-12",
        "po_reference": "PO-2026-1007",
        "currency": "USD",
        "subtotal": 4500.00,
        "tax_amount": 0.0,
        "total": 4500.00,
        "confidence": _HIGH_CONF,
        "line_items": [{"description": "IT consulting hours", "quantity": 30, "unit_price": 150.0, "amount": 4500.0}],
    },
    "10_inv_vertex_tax_embedded.pdf": {
        "vendor_name": "Vertex Marketing Agency",
        "invoice_number": "VMA-2290",
        "invoice_date": "2026-11-18",
        "po_reference": "PO-2026-1005",
        "currency": "USD",
        "subtotal": None,
        "tax_amount": None,
        "tax_inclusive": True,
        "total": 18000.00,
        "confidence": _HIGH_CONF,
        "line_items": [{"description": "Marketing campaign services Q4", "quantity": 1, "unit_price": 18000.0, "amount": 18000.0}],
    },
}


def test_golden_samples_01_to_10():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    with TestingSessionLocal() as db:
        _seed_reference_data(db)

    for filename, expected_decision in EXPECTED_DECISIONS:
        pdf_path = SAMPLES_DIR / filename
        assert pdf_path.exists(), f"Missing sample {filename}"
        file_bytes = pdf_path.read_bytes()

        with TestingSessionLocal() as db:
            inv = create_invoice(db, filename, "application/pdf", file_bytes)
            inv_id = inv.id

        fixture = _FIXTURE_EXTRACTIONS[filename]

        def _extract_fn(_doc, _session, _use_cache, _f=fixture) -> ExtractionResult:
            return ExtractionResult(
                data=InvoiceData(
                    vendor_name=_f["vendor_name"],
                    invoice_number=_f["invoice_number"],
                    invoice_date=_f["invoice_date"],
                    po_reference=_f["po_reference"],
                    currency=_f["currency"],
                    subtotal=_f["subtotal"],
                    tax_amount=_f["tax_amount"],
                    tax_inclusive=_f.get("tax_inclusive"),
                    total=_f["total"],
                    confidence=_f["confidence"],
                    line_items=[LineItem(**li) for li in _f["line_items"]],
                ),
                model_used="mock",
                from_cache=True,
                strategy="mock",
                latency_ms=0,
            )

        deps = PipelineDependencies(
            session_factory=TestingSessionLocal,
            event_writer=None,
            extract_fn=_extract_fn,
            use_llm_explain=False,
        )
        run_pipeline(inv_id, deps=deps)
        with TestingSessionLocal() as db:
            saved = db.get(Invoice, inv_id)
            assert saved is not None
            assert saved.decision == expected_decision, (
                f"{filename}: expected {expected_decision}, got {saved.decision}"
            )
