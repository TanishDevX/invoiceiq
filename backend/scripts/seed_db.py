"""Seed reference data into InvoiceIQ database.

Usage:
    python -m scripts.seed_db [--reset]

--reset  Drops and recreates ALL tables, then seeds. Use for a fresh start.
Without --reset: upserts vendors, POs, and PO lines only. Never touches
invoices, stage events, review actions, or the extraction cache.
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

# Allow running as `python -m scripts.seed_db` from backend/
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.database import SessionLocal, drop_all, engine, init_db
from app.models import ExtractionCache, Invoice, POLine, PurchaseOrder, ReviewAction, StageEvent, Vendor

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _upsert_vendor(session, row: dict) -> None:
    vendor = session.get(Vendor, row["id"])
    if vendor is None:
        vendor = Vendor(
            id=row["id"],
            name=row["name"],
            aliases=row["aliases"] or None,
            status=row["status"],
            currency=row["currency"],
        )
        session.add(vendor)
    else:
        vendor.name = row["name"]
        vendor.aliases = row["aliases"] or None
        vendor.status = row["status"]
        vendor.currency = row["currency"]


def _upsert_po(session, row: dict) -> None:
    po = session.get(PurchaseOrder, row["po_number"])
    if po is None:
        po = PurchaseOrder(
            po_number=row["po_number"],
            vendor_id=row["vendor_id"],
            description=row["description"],
            amount=row["amount"],
            currency=row["currency"],
            status=row["status"],
            issued_date=row["issued_date"],
        )
        session.add(po)
    else:
        po.vendor_id = row["vendor_id"]
        po.description = row["description"]
        po.amount = row["amount"]
        po.currency = row["currency"]
        po.status = row["status"]
        po.issued_date = row["issued_date"]


def _seed_reference_data(session) -> None:
    """Upsert vendors, POs, and PO lines from CSV files."""
    # Vendors
    with open(DATA_DIR / "vendors.csv", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            _upsert_vendor(session, row)
    session.flush()

    # Purchase Orders
    with open(DATA_DIR / "purchase_orders.csv", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            _upsert_po(session, row)
    session.flush()

    # PO Lines — delete existing lines for each PO, then re-insert
    seen_pos: set[str] = set()
    lines_rows: list[dict] = []
    with open(DATA_DIR / "po_lines.csv", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            seen_pos.add(row["po_number"])
            lines_rows.append(row)

    for po_number in seen_pos:
        session.query(POLine).filter(POLine.po_number == po_number).delete()
    session.flush()

    for row in lines_rows:
        line = POLine(
            po_number=row["po_number"],
            description=row["description"],
            qty=row["qty"],
            unit_price=row["unit_price"],
        )
        session.add(line)

    session.commit()
    print("✓ Seeded vendors, purchase orders, and PO lines.")


def reset_demo_data(session=None) -> None:
    """Delete Invoice, StageEvent, and ReviewAction rows; keep ExtractionCache.
    Re-upserts reference data. Called by later pipeline phases for demo resets.
    """
    _session = session or SessionLocal()
    own = session is None
    try:
        _session.query(ReviewAction).delete()
        _session.query(StageEvent).delete()
        _session.query(Invoice).delete()
        _session.commit()
        _seed_reference_data(_session)
        print("✓ Demo data reset complete.")
    finally:
        if own:
            _session.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed InvoiceIQ reference data.")
    parser.add_argument("--reset", action="store_true", help="Drop and recreate all tables first.")
    args = parser.parse_args()

    if args.reset:
        print("Dropping all tables …")
        drop_all()
        print("Recreating tables …")
        init_db()
    else:
        init_db()

    with SessionLocal() as session:
        _seed_reference_data(session)

    # Summary
    with SessionLocal() as session:
        v_count = session.query(Vendor).count()
        po_count = session.query(PurchaseOrder).count()
        line_count = session.query(POLine).count()
        print(f"  Vendors  : {v_count}")
        print(f"  POs      : {po_count}")
        print(f"  PO Lines : {line_count}")
        dialect = engine.dialect.name
        print(f"  Dialect  : {dialect}")


if __name__ == "__main__":
    main()
