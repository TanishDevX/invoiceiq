"""Tests for individual business checks and rule codes."""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.models import Invoice, POLine, PurchaseOrder, Vendor
from app.pipeline.checks import (
    check_amounts,
    check_duplicate,
    check_vendor,
    match_po,
    validate_fields,
)
from app.pipeline.types import Decision
from app.schemas import FieldConfidence, InvoiceData, LineItem
from scripts.seed_db import _seed_reference_data


@pytest.fixture(autouse=True)
def seed_test_data(db_session):
    # Ensure reference data is seeded
    _seed_reference_data(db_session)


def test_validate_fields_missing_critical():
    data = InvoiceData(
        vendor_name="Northwind",
        invoice_number=None,  # Missing
        invoice_date="2026-11-03",
        total=100.0,
    )
    res = validate_fields(data)
    assert res.status == "failed"
    assert res.outcome == Decision.HOLD
    assert res.code == "MISSING_CRITICAL"
    assert "invoice_number" in res.details["missing"]


def test_validate_fields_low_confidence():
    data = InvoiceData(
        vendor_name="Northwind",
        invoice_number="INV-1",
        invoice_date="2026-11-03",
        total=100.0,
        confidence=FieldConfidence(
            vendor_name=0.5,  # Low confidence < 0.7
            invoice_number=0.9,
            invoice_date=0.9,
            total=0.9,
        ),
    )
    res = validate_fields(data)
    assert res.status == "warning"
    assert res.outcome == Decision.REVIEW
    assert res.code == "LOW_CONFIDENCE"


def test_check_vendor_unknown(db_session):
    data = InvoiceData(vendor_name="Unknown Martian Corp")
    res, vendor = check_vendor(db_session, data)
    assert res.status == "failed"
    assert res.outcome == Decision.REJECT
    assert res.code == "VENDOR_UNKNOWN"
    assert vendor is None


def test_check_vendor_blocked(db_session):
    # V008 Quickfix Trading Co. is blocked
    data = InvoiceData(vendor_name="Quickfix Trading Co.")
    res, vendor = check_vendor(db_session, data)
    assert res.status == "failed"
    assert res.outcome == Decision.REJECT
    assert res.code == "VENDOR_BLOCKED"
    assert vendor is not None
    assert vendor.id == "V008"


def test_check_duplicate_normalized_number(db_session):
    vendor = db_session.get(Vendor, "V001")
    # Add prior invoice
    prior = Invoice(
        filename="prior.pdf",
        vendor_id=vendor.id,
        invoice_number="INV-2026-0412",
        invoice_number_norm="INV2026412",
        invoice_date="2026-11-03",
        total=Decimal("12312.00"),
        decision="APPROVE",
    )
    db_session.add(prior)
    db_session.commit()

    # Incoming with different punctuation but same normalized number
    incoming = InvoiceData(
        vendor_name="Northwind Office Supplies Inc.",
        invoice_number="INV2026-0412",
        invoice_date="2026-11-03",
        total=12312.00,
    )
    res = check_duplicate(db_session, incoming, vendor)
    assert res.status == "failed"
    assert res.outcome == Decision.REJECT
    assert res.code == "DUPLICATE"


def test_check_duplicate_fuzzy_date_amount(db_session):
    vendor = db_session.get(Vendor, "V001")
    prior = Invoice(
        filename="prior.pdf",
        vendor_id=vendor.id,
        invoice_number="INV-A",
        invoice_number_norm="INVA",
        invoice_date="2026-11-03",
        po_number="PO-2026-1001",
        total=Decimal("500.00"),
        decision="APPROVE",
    )
    db_session.add(prior)
    db_session.commit()

    # Incoming with different number, same amount, within 2 days, same PO
    incoming = InvoiceData(
        vendor_name="Northwind",
        invoice_number="INV-B",
        invoice_date="2026-11-05",
        po_reference="PO-2026-1001",
        total=500.00,
    )
    res = check_duplicate(db_session, incoming, vendor)
    assert res.status == "failed"
    assert res.outcome == Decision.REJECT
    assert res.code == "DUPLICATE"


def test_match_po_explicit_found(db_session):
    vendor = db_session.get(Vendor, "V001")
    data = InvoiceData(po_reference="PO-2026-1001")
    res, po, inferred = match_po(db_session, data, vendor)
    assert res.status == "pass"
    assert po is not None
    assert po.po_number == "PO-2026-1001"
    assert not inferred


def test_match_po_not_found(db_session):
    vendor = db_session.get(Vendor, "V001")
    data = InvoiceData(po_reference="PO-NONEXISTENT")
    res, po, inferred = match_po(db_session, data, vendor)
    assert res.status == "failed"
    assert res.outcome == Decision.HOLD
    assert res.code == "PO_NOT_FOUND"


def test_match_po_vendor_mismatch(db_session):
    # PO-2026-1007 belongs to V007 (Helios), not V001
    vendor = db_session.get(Vendor, "V001")
    data = InvoiceData(po_reference="PO-2026-1007")
    res, po, inferred = match_po(db_session, data, vendor)
    assert res.status == "failed"
    assert res.outcome == Decision.REJECT
    assert res.code == "PO_VENDOR_MISMATCH"


def test_match_po_closed(db_session):
    po = db_session.get(PurchaseOrder, "PO-2026-1001")
    po.status = "closed"
    db_session.commit()

    vendor = db_session.get(Vendor, "V001")
    data = InvoiceData(po_reference="PO-2026-1001")
    res, matched_po, inferred = match_po(db_session, data, vendor)
    assert res.status == "warning"
    assert res.outcome == Decision.REVIEW
    assert res.code == "PO_CLOSED"


def test_match_po_inferred(db_session):
    # Orion (V006) has PO-2026-1006 with boxes amount 9600
    vendor = db_session.get(Vendor, "V006")
    data = InvoiceData(
        po_reference=None,
        total=9600.00,
        line_items=[
            LineItem(description="Corrugated boxes 24x18x12", amount=6400.0),
            LineItem(description="Corrugated boxes 12x12x8", amount=3200.0),
        ],
    )
    res, po, inferred = match_po(db_session, data, vendor)
    assert res.status == "warning"
    assert res.outcome == Decision.REVIEW
    assert res.code == "PO_INFERRED"
    assert po is not None
    assert po.po_number == "PO-2026-1006"
    assert inferred is True


def test_check_amounts_math_mismatch(db_session):
    data = InvoiceData(
        total=100.00,
        tax_amount=10.00,
        line_items=[LineItem(description="Item 1", amount=80.00)],  # 80 + 10 = 90 != 100
    )
    results = check_amounts(db_session, data, po=None, vendor=None)
    math_res = next(r for r in results if r.name == "amount_math")
    assert math_res.status == "warning"
    assert math_res.outcome == Decision.REVIEW
    assert math_res.code == "AMOUNT_MISMATCH"


def test_check_amounts_currency_mismatch(db_session):
    po = db_session.get(PurchaseOrder, "PO-2026-1001")  # USD
    data = InvoiceData(currency="EUR", total=1000.00)
    results = check_amounts(db_session, data, po=po, vendor=None)
    curr_res = next(r for r in results if r.name == "currency")
    assert curr_res.status == "warning"
    assert curr_res.outcome == Decision.REVIEW
    assert curr_res.code == "CURRENCY_MISMATCH"


def test_check_amounts_variance_thresholds(db_session):
    # Use existing PO-2026-1005 (amount 18000.00) or update its amount for testing
    po = db_session.get(PurchaseOrder, "PO-2026-1005")
    orig_amount = po.amount
    po.amount = Decimal("10000.00")
    db_session.commit()

    # 1. Exactly 1% -> pass (<= 0.01)
    d1 = InvoiceData(total=10100.00)
    res1 = check_amounts(db_session, d1, po=po, vendor=None)
    var1 = next(r for r in res1 if r.name == "po_variance")
    assert var1.status == "pass"

    # 2. 1.01% -> warning REVIEW (VARIANCE_WARN)
    d2 = InvoiceData(total=10101.00)
    res2 = check_amounts(db_session, d2, po=po, vendor=None)
    var2 = next(r for r in res2 if r.name == "po_variance")
    assert var2.status == "warning"
    assert var2.outcome == Decision.REVIEW
    assert var2.code == "VARIANCE_WARN"

    # 3. Exactly 5% -> warning REVIEW (VARIANCE_WARN)
    d3 = InvoiceData(total=10500.00)
    res3 = check_amounts(db_session, d3, po=po, vendor=None)
    var3 = next(r for r in res3 if r.name == "po_variance")
    assert var3.status == "warning"
    assert var3.outcome == Decision.REVIEW
    assert var3.code == "VARIANCE_WARN"

    # 4. 5.01% -> failed REJECT (VARIANCE_EXCEEDED)
    d4 = InvoiceData(total=10501.00)
    res4 = check_amounts(db_session, d4, po=po, vendor=None)
    var4 = next(r for r in res4 if r.name == "po_variance")
    assert var4.status == "failed"
    assert var4.outcome == Decision.REJECT
    assert var4.code == "VARIANCE_EXCEEDED"
