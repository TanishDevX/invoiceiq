"""extract_all.py — batch extraction and ground truth comparison.

Runs all 10 sample invoices in manifest order, compares to expected_extraction.json,
and prints a PASS/FAIL table per sample per field.

Usage:
    python -m scripts.extract_all [--no-cache]

Exit code 1 if any FAIL.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rapidfuzz import fuzz  # type: ignore

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "samples"
MANIFEST_PATH = SAMPLES_DIR / "manifest.json"
EXPECTED_PATH = SAMPLES_DIR / "expected_extraction.json"

CHECKED_FIELDS = ["vendor_name", "invoice_number", "invoice_date", "po_reference", "total"]
VENDOR_FUZZ_THRESHOLD = 90.0
TOTAL_TOLERANCE = 0.01


def _norm_str(v) -> str | None:
    if v is None:
        return None
    return str(v).strip().lower()


def _compare_field(field: str, expected, actual) -> tuple[bool, str]:
    """Return (pass, reason)."""
    if field == "vendor_name":
        if expected is None and actual is None:
            return True, "both null"
        if expected is None or actual is None:
            return False, f"expected={expected!r} actual={actual!r}"
        ratio = fuzz.ratio(str(expected).lower(), str(actual).lower())
        ok = ratio >= VENDOR_FUZZ_THRESHOLD
        return ok, f"fuzz={ratio:.1f}"
    elif field == "total":
        if expected is None and actual is None:
            return True, "both null"
        if expected is None or actual is None:
            return False, f"expected={expected!r} actual={actual!r}"
        try:
            ok = abs(float(expected) - float(actual)) <= TOTAL_TOLERANCE
            return ok, f"expected={expected} actual={actual}"
        except (TypeError, ValueError):
            return False, f"type error: {expected!r} vs {actual!r}"
    else:
        # String compare (case insensitive, stripped)
        e_norm = _norm_str(expected)
        a_norm = _norm_str(actual)
        ok = e_norm == a_norm
        return ok, f"expected={expected!r} actual={actual!r}"


def main() -> None:
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-cache", action="store_true")
    args = parser.parse_args()

    if not MANIFEST_PATH.exists():
        print("ERROR: manifest.json not found. Run generate_samples first.")
        sys.exit(1)
    if not EXPECTED_PATH.exists():
        print("ERROR: expected_extraction.json not found.")
        sys.exit(1)

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    raw_expected = json.loads(EXPECTED_PATH.read_text(encoding="utf-8"))
    if isinstance(raw_expected, list):
        expected_all = {item["file"]: item for item in raw_expected}
    else:
        expected_all = raw_expected

    from app.database import SessionLocal, init_db
    from app.pipeline.extract_fields import extract_with_cache
    from app.pipeline.ingest import extract_document, IngestError

    init_db()

    # Table header
    col_w = 12
    header = f"{'File':<36} " + " ".join(f"{f[:col_w]:^{col_w}}" for f in CHECKED_FIELDS)
    print("=" * len(header))
    print(header)
    print("=" * len(header))

    any_fail = False

    for entry in manifest:
        fname = entry["file"]
        pdf_path = SAMPLES_DIR / fname
        expected = expected_all.get(fname, {})

        if not pdf_path.exists():
            print(f"{fname:<36} MISSING FILE")
            any_fail = True
            continue

        # Ingest
        try:
            doc = extract_document(pdf_path, fname)
        except IngestError as e:
            print(f"{fname:<36} INGEST ERROR: {e}")
            any_fail = True
            continue

        # Extract
        try:
            with SessionLocal() as session:
                result = extract_with_cache(
                    session=session,
                    file_hash=doc.file_hash,
                    text=doc.text,
                    use_cache=not args.no_cache,
                )
        except Exception as e:
            print(f"{fname:<36} EXTRACT ERROR: {e}")
            any_fail = True
            time.sleep(1)
            continue

        # Compare fields
        data = result.data
        actual_map = {
            "vendor_name": data.vendor_name,
            "invoice_number": data.invoice_number,
            "invoice_date": data.invoice_date,
            "po_reference": data.po_reference,
            "total": data.total,
        }

        results = []
        for field in CHECKED_FIELDS:
            exp_val = expected.get(field)
            act_val = actual_map.get(field)
            ok, reason = _compare_field(field, exp_val, act_val)
            if not ok:
                any_fail = True
            label = "PASS" if ok else "FAIL"
            results.append(f"{label:^{col_w}}")

        from_cache_marker = " (cached)" if result.from_cache else f" [{result.latency_ms}ms]"
        row = f"{fname:<36} " + " ".join(results) + from_cache_marker
        print(row)

        # Sleep between live calls to avoid rate limits
        if not result.from_cache:
            time.sleep(1.2)

    print("=" * len(header))
    if any_fail:
        print("Result: FAIL — one or more fields did not match expected.")
        sys.exit(1)
    else:
        print("Result: ALL PASS")


if __name__ == "__main__":
    main()
