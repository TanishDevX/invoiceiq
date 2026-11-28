"""Key regression test: runs all 10 samples against manifest expectations."""
from __future__ import annotations

import json
import sys
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import Base
from app.models import Invoice
from app.pipeline.decide import evaluate
from app.pipeline.normalize import normalize_invoice_number
from app.pipeline.types import Decision
from app.schemas import FieldConfidence, InvoiceData
from scripts.seed_db import _seed_reference_data

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "samples"
MANIFEST_PATH = SAMPLES_DIR / "manifest.json"
EXPECTED_PATH = SAMPLES_DIR / "expected_extraction.json"


def test_all_10_samples_match_manifest():
    """Verify all 10 samples in manifest order yield the exact expected decisions."""
    # 1. Setup in-memory clean DB
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    with session_factory() as session:
        _seed_reference_data(session)

    # 2. Load manifest and ground truth
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    manifest.sort(key=lambda x: x["file"])

    raw_gt = json.loads(EXPECTED_PATH.read_text(encoding="utf-8"))
    gt_map = {item["file"]: item for item in raw_gt} if isinstance(raw_gt, list) else raw_gt

    # 3. Evaluate each sample in order
    for entry in manifest:
        fname = entry["file"]
        expected_decision = entry["expected_decision"]
        gt_data = gt_map[fname]

        inv_data = InvoiceData(
            vendor_name=gt_data.get("vendor_name"),
            invoice_number=gt_data.get("invoice_number"),
            invoice_date=gt_data.get("invoice_date"),
            po_reference=gt_data.get("po_reference"),
            total=gt_data.get("total"),
            subtotal=gt_data.get("subtotal"),
            tax_amount=gt_data.get("tax_amount"),
            tax_inclusive=gt_data.get("tax_inclusive"),
            currency=gt_data.get("currency", "USD"),
            confidence=FieldConfidence(
                vendor_name=1.0,
                invoice_number=1.0,
                invoice_date=1.0,
                total=1.0,
            ),
        )

        with session_factory() as session:
            checks, dec_result = evaluate(session, inv_data)
            actual_decision = dec_result.decision.value

            assert actual_decision == expected_decision, (
                f"Sample {fname} mismatch: expected {expected_decision}, got {actual_decision}. "
                f"Reasons: {[r.model_dump() for r in dec_result.reasons]}"
            )

            # Persist invoice so subsequent checks see it
            norm_num = normalize_invoice_number(inv_data.invoice_number)
            db_invoice = Invoice(
                filename=fname,
                file_hash="hash_" + fname,
                status="completed",
                decision=actual_decision,
                final_status="APPROVED" if actual_decision == "APPROVE" else "PENDING_REVIEW",
                po_number=dec_result.po_id,
                invoice_number=inv_data.invoice_number,
                invoice_number_norm=norm_num,
                invoice_date=inv_data.invoice_date,
                currency=inv_data.currency or "USD",
                total=Decimal(str(inv_data.total)) if inv_data.total is not None else None,
                extracted=inv_data.model_dump(),
                checks=[c.model_dump() for c in checks],
            )
            for c in checks:
                if c.name == "check_vendor" and c.details.get("vendor_id"):
                    db_invoice.vendor_id = c.details["vendor_id"]
                    break

            session.add(db_invoice)
            session.commit()
