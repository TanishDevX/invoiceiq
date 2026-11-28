"""Tests for database models and seed data."""
from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def _run_seed(session=None):
    """Run the seed_db seed logic against the patched test DB."""
    from scripts.seed_db import _seed_reference_data
    from app.database import SessionLocal

    s = session or SessionLocal()
    own = session is None
    try:
        _seed_reference_data(s)
    finally:
        if own:
            s.close()


# ---------------------------------------------------------------------------

def test_seed_counts(db_session):
    """Seeding an empty DB gives 8 vendors and 9 POs."""
    from app.models import Vendor, PurchaseOrder
    _run_seed(db_session)

    vendors = db_session.query(Vendor).all()
    pos = db_session.query(PurchaseOrder).all()
    assert len(vendors) == 8, f"Expected 8 vendors, got {len(vendors)}"
    assert len(pos) == 9, f"Expected 9 POs, got {len(pos)}"


def test_v008_blocked(db_session):
    """V008 must have status 'blocked'."""
    from app.models import Vendor
    _run_seed(db_session)

    v = db_session.get(Vendor, "V008")
    assert v is not None
    assert v.status == "blocked"


def test_po1004_amount(db_session):
    """PO-2026-1004 amount must equal 50000.00."""
    from app.models import PurchaseOrder
    _run_seed(db_session)

    po = db_session.get(PurchaseOrder, "PO-2026-1004")
    assert po is not None
    assert Decimal(str(po.amount)) == Decimal("50000.00")


def test_seed_idempotent(db_session):
    """Seeding twice creates no duplicates."""
    from app.models import Vendor, PurchaseOrder
    _run_seed(db_session)
    _run_seed(db_session)

    vendors = db_session.query(Vendor).all()
    pos = db_session.query(PurchaseOrder).all()
    assert len(vendors) == 8
    assert len(pos) == 9


def test_reset_demo_keeps_extraction_cache(db_session):
    """reset_demo_data() deletes Invoice/Stage/Review rows but keeps ExtractionCache."""
    from app.models import ExtractionCache, Invoice
    from scripts.seed_db import reset_demo_data
    from datetime import datetime, timezone

    # Clear any leftover cache entries from other tests
    db_session.query(ExtractionCache).delete()
    db_session.commit()

    _run_seed(db_session)

    # Insert a cache row
    cache = ExtractionCache(
        file_hash="abc123",
        model="test-model",
        payload={"key": "value"},
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(cache)
    db_session.commit()

    reset_demo_data(session=db_session)

    remaining = db_session.query(ExtractionCache).all()
    assert len(remaining) == 1, "ExtractionCache row should survive reset_demo_data"

    invoices = db_session.query(Invoice).all()
    assert len(invoices) == 0


def test_invoice_json_roundtrip(db_session):
    """An Invoice round-trips JSON fields and file_bytes."""
    from app.models import Invoice
    from datetime import datetime, timezone

    _run_seed(db_session)

    inv = Invoice(
        filename="test.pdf",
        file_hash="deadbeef",
        file_bytes=b"fake pdf bytes",
        status="queued",
        extracted={"vendor": "ACME", "total": 100.0},
        checks={"vendor_match": True},
    )
    db_session.add(inv)
    db_session.commit()
    db_session.expire(inv)

    fetched = db_session.get(Invoice, inv.id)
    assert fetched.file_bytes == b"fake pdf bytes"
    assert fetched.extracted["vendor"] == "ACME"
    assert fetched.checks["vendor_match"] is True
