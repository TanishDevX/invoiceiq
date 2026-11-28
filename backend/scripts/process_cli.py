"""CLI to run the deterministic decision pipeline over all 10 sample invoices.

Usage:
    python -m scripts.process_cli [--db] [--explain] [--verbose] [--use-ground-truth]
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from decimal import Decimal

# Ensure backend/ is in sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, SessionLocal as DefaultSessionLocal
from app.models import Invoice
from app.pipeline.decide import evaluate
from app.pipeline.explain import build_email_draft, explain
from app.pipeline.ingest import extract_document
from app.pipeline.normalize import normalize_invoice_number
from app.pipeline.types import Decision
from app.schemas import FieldConfidence, InvoiceData
from scripts.seed_db import _seed_reference_data

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "samples"
MANIFEST_PATH = SAMPLES_DIR / "manifest.json"
EXPECTED_PATH = SAMPLES_DIR / "expected_extraction.json"


def setup_in_memory_db():
    """Create in-memory SQLite database, build tables, and seed reference data."""
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    with session_factory() as s:
        _seed_reference_data(s)
    return session_factory


def load_ground_truth_map() -> dict:
    raw = json.loads(EXPECTED_PATH.read_text(encoding="utf-8"))
    if isinstance(raw, list):
        return {item["file"]: item for item in raw}
    return raw


def main():
    parser = argparse.ArgumentParser(description="InvoiceIQ Phase 3 Decision Pipeline CLI.")
    parser.add_argument("--db", action="store_true", help="Use default DATABASE_URL instead of in-memory SQLite.")
    parser.add_argument("--explain", action="store_true", help="Call LLM explanation (default: false, uses template).")
    parser.add_argument("--verbose", action="store_true", help="Show detailed per-file check results.")
    parser.add_argument("--use-ground-truth", action="store_true", help="Use expected_extraction.json instead of live/cached LLM extraction.")
    args = parser.parse_args()

    # 1. Database session factory
    if args.db:
        session_factory = DefaultSessionLocal
        print("Using configured DATABASE_URL.")
    else:
        session_factory = setup_in_memory_db()
        print("Using isolated in-memory SQLite DB (Neon/Postgres not touched).")

    # 2. Load manifest and ground truth
    if not MANIFEST_PATH.exists():
        print(f"Error: {MANIFEST_PATH} not found.", file=sys.stderr)
        sys.exit(1)

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    gt_map = load_ground_truth_map()

    # Sort manifest entries in filename order: 01, 02, ..., 10
    manifest.sort(key=lambda x: x["file"])

    results_table = []
    any_mismatch = False
    detailed_reports = []

    for entry in manifest:
        fname = entry["file"]
        expected_dec_str = entry["expected_decision"]
        pdf_path = SAMPLES_DIR / fname

        if not pdf_path.exists():
            print(f"File {fname} does not exist!", file=sys.stderr)
            any_mismatch = True
            continue

        # Ingest document for file_hash and raw bytes
        doc = extract_document(pdf_path, fname)

        # Get extraction data
        if args.use_ground_truth:
            gt_data = gt_map.get(fname, {})
            # Construct InvoiceData from ground truth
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
            extraction_meta = {"from_cache": True, "source": "ground_truth"}
        else:
            from app.pipeline.extract_fields import extract_with_cache
            with session_factory() as session:
                ext_res = extract_with_cache(session, doc.file_hash, doc.text, use_cache=True)
                inv_data = ext_res.data
                extraction_meta = {
                    "from_cache": ext_res.from_cache,
                    "model_used": ext_res.model_used,
                    "strategy": ext_res.strategy,
                }

        # Run pipeline evaluate
        with session_factory() as session:
            checks, dec_result = evaluate(session, inv_data)

            # Generate explanation & email draft
            explanation_text, explain_source = explain(
                data=inv_data,
                decision_result=dec_result,
                checks=checks,
                use_llm=args.explain,
            )
            email_draft = build_email_draft(inv_data, dec_result)

            # Map decision to final_status
            if dec_result.decision == Decision.APPROVE:
                final_status = "APPROVED"
            elif dec_result.decision == Decision.REVIEW:
                final_status = "PENDING_REVIEW"
            elif dec_result.decision == Decision.HOLD:
                final_status = "ON_HOLD"
            else:
                final_status = "REJECTED"

            # Persist invoice row so subsequent checks (duplicate, variance) see it
            norm_num = normalize_invoice_number(inv_data.invoice_number)
            db_invoice = Invoice(
                filename=fname,
                file_hash=doc.file_hash,
                file_bytes=None,  # skip storing heavy bytes in CLI test
                status="completed",
                decision=dec_result.decision.value,
                final_status=final_status,
                vendor_id=None,  # populated via matched vendor check detail if available
                po_number=dec_result.po_id,
                invoice_number=inv_data.invoice_number,
                invoice_number_norm=norm_num,
                invoice_date=inv_data.invoice_date,
                currency=inv_data.currency or "USD",
                total=Decimal(str(inv_data.total)) if inv_data.total is not None else None,
                extracted=inv_data.model_dump(),
                checks=[c.model_dump() for c in checks],
                explanation=explanation_text,
                email_draft=email_draft,
                created_at=datetime.now(timezone.utc),
                finished_at=datetime.now(timezone.utc),
            )
            # Find matched vendor id if present in check details
            for c in checks:
                if c.name == "check_vendor" and c.details.get("vendor_id"):
                    db_invoice.vendor_id = c.details["vendor_id"]
                    break

            session.add(db_invoice)
            session.commit()

        actual_dec_str = dec_result.decision.value
        matched = (actual_dec_str == expected_dec_str)
        if not matched:
            any_mismatch = True

        reason_codes = [r.code for r in dec_result.reasons]
        code_str = ",".join(reason_codes) if reason_codes else "OK"

        status_str = "PASS" if matched else "FAIL"
        results_table.append((fname, expected_dec_str, actual_dec_str, status_str, code_str))

        detailed_reports.append({
            "file": fname,
            "decision": actual_dec_str,
            "expected": expected_dec_str,
            "matched": matched,
            "reasons": dec_result.reasons,
            "explanation": explanation_text,
            "explain_source": explain_source,
            "email_draft": email_draft,
            "checks": checks,
            "dec_result": dec_result,
        })

    # Print Summary Table
    print("\n" + "=" * 90)
    print(f"{'File':<34} {'Expected':<10} {'Actual':<10} {'Status':<8} {'Reason Codes'}")
    print("=" * 90)
    for fn, exp, act, st, cd in results_table:
        print(f"{fn:<34} {exp:<10} {act:<10} {st:<8} {cd}")
    print("=" * 90)

    # Verbose Output
    if args.verbose:
        print("\n" + "#" * 90)
        print("DETAILED FILE REPORTS")
        print("#" * 90)
        for r in detailed_reports:
            print(f"\n--- {r['file']} ---")
            print(f"Decision   : {r['decision']} (Expected: {r['expected']}) -> {'MATCH' if r['matched'] else 'MISMATCH'}")
            print(f"Po ID      : {r['dec_result'].po_id} (Inferred: {r['dec_result'].po_inferred})")
            if r['reasons']:
                print("Reasons    :")
                for ritem in r['reasons']:
                    print(f"  • [{ritem.code}] ({ritem.severity}): {ritem.message}")
            print(f"Explanation ({r['explain_source']}):\n{r['explanation']}")
            if r['email_draft']:
                print(f"\nEmail Draft:\n{r['email_draft']}")
            
            # Print specific variance details if po_variance check present
            for chk in r['checks']:
                if chk.name == "po_variance" and chk.details:
                    print(f"Variance Details: approved_to_date=${chk.details.get('approved_to_date', 0):,.2f}, this_invoice=${chk.details.get('this_invoice', 0):,.2f}, cumulative=${chk.details.get('cumulative_total', 0):,.2f}, po_total=${chk.details.get('po_total', 0):,.2f}, variance_pct={chk.details.get('variance_pct', 0)}%")
                elif chk.name == "match_po" and chk.details.get("reason") == "inferred_by_amount_and_items":
                    print(f"Inferred PO Details: score={chk.details.get('score')}, amount_closeness={chk.details.get('amount_closeness')}, desc_similarity={chk.details.get('description_similarity')}")

    if any_mismatch:
        print("\nPipeline check completed with MISMATCHES.", file=sys.stderr)
        sys.exit(1)
    else:
        print("\nAll 10 samples matched expected decisions.")
        sys.exit(0)


if __name__ == "__main__":
    main()
