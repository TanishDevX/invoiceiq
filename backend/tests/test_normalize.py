"""Unit tests for normalization helpers."""
from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.pipeline.normalize import (
    normalize_invoice_number,
    normalize_vendor_name,
    parse_date,
    to_cents,
)


def test_normalize_invoice_number():
    assert normalize_invoice_number("INV-0042") == "INV42"
    assert normalize_invoice_number("inv 42") == "INV42"
    assert normalize_invoice_number("INV42") == "INV42"
    assert normalize_invoice_number("INV2026-0412") == "INV2026412"
    assert normalize_invoice_number("BL-88317") == "BL88317"
    assert normalize_invoice_number("MFM-2026-117") == "MFM2026117"
    assert normalize_invoice_number("000") == "0"
    assert normalize_invoice_number("INV-000") == "INV0"
    assert normalize_invoice_number(None) is None
    assert normalize_invoice_number("") == ""


def test_normalize_vendor_name():
    assert normalize_vendor_name("Northwind Office Supplies Inc.") == "northwind office supplies"
    assert normalize_vendor_name("Brightline Logistics LLC") == "brightline logistics"
    assert normalize_vendor_name("Apex Cloud Services Ltd") == "apex cloud services"
    assert normalize_vendor_name("Orion Packaging Co.") == "orion packaging"
    assert normalize_vendor_name("Zenith Ventures Corp") == "zenith ventures"
    assert normalize_vendor_name("Quickfix Trading Company Limited") == "quickfix trading company"
    assert normalize_vendor_name("Acme GMBH") == "acme"
    assert normalize_vendor_name("Globex Manufacturing Corp.") == "globex manufacturing"
    assert normalize_vendor_name(None) == ""


def test_to_cents():
    assert to_cents(123.45) == 12345
    assert to_cents("123.45") == 12345
    assert to_cents(Decimal("123.45")) == 12345
    # Float precision 0.1 + 0.2
    assert to_cents(0.1 + 0.2) == 30
    assert to_cents(0.005) == 1  # ROUND_HALF_UP
    assert to_cents(0.004) == 0
    assert to_cents(None) == 0


def test_parse_date():
    from datetime import date
    assert parse_date("2026-11-03") == date(2026, 11, 3)
    assert parse_date("05-Nov-2026") == date(2026, 11, 5)
    assert parse_date("November 14, 2026") == date(2026, 11, 14)
    assert parse_date(date(2026, 11, 3)) == date(2026, 11, 3)
    assert parse_date(None) is None
    assert parse_date("invalid-date") is None
