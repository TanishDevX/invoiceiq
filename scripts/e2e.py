"""End-to-end verification script for InvoiceIQ (Phase 7.1)."""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from typing import Any


BASE_SAMPLES: list[tuple[str, str, str]] = [
    ("01_inv_northwind_clean.pdf", "APPROVE", "APPROVED"),
    ("02_inv_brightline_variance.pdf", "REVIEW", "PENDING_REVIEW"),
    ("03_inv_meridian_split_1.pdf", "APPROVE", "APPROVED"),
    ("04_inv_meridian_split_2.pdf", "APPROVE", "APPROVED"),
    ("05_inv_meridian_split_3.pdf", "REJECT", "REJECTED"),
    ("06_inv_orion_scanned.pdf", "REVIEW", "PENDING_REVIEW"),
    ("07_inv_northwind_duplicate.pdf", "REJECT", "REJECTED"),
    ("08_inv_apex_missing_fields.pdf", "HOLD", "ON_HOLD"),
    ("09_inv_zenith_unknown_vendor.pdf", "REJECT", "REJECTED"),
    ("10_inv_vertex_tax_embedded.pdf", "APPROVE", "APPROVED"),
]

# Keep SAMPLES_ORDERED exported for scripts/prewarm.py
SAMPLES_ORDERED = BASE_SAMPLES


def api(base: str, path: str, method: str = "GET", data: dict[str, Any] | None = None) -> tuple[int, Any]:
    url = f"{base.rstrip('/')}{path}"
    headers = {"Content-Type": "application/json"} if data is not None else {}
    body = json.dumps(data).encode("utf-8") if data is not None else None
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw)
        except Exception:
            payload = raw
        return exc.code, payload


def must_api(base: str, path: str, method: str = "GET", data: dict[str, Any] | None = None) -> Any:
    status, payload = api(base, path, method, data)
    if status < 200 or status >= 300:
        raise RuntimeError(f"{method} {path} returned HTTP {status}: {payload}")
    return payload


def wait_for_done(base: str, invoice_id: str, timeout: float = 90.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        inv = must_api(base, f"/api/invoices/{invoice_id}")
        if inv.get("status") in ("completed", "failed"):
            return inv
        time.sleep(0.5)
    raise TimeoutError(f"Invoice {invoice_id} did not finish within {timeout}s")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run full InvoiceIQ E2E verification.")
    parser.add_argument("base_url", nargs="?", default="http://127.0.0.1:8000", help="Base URL of the running InvoiceIQ server")
    args = parser.parse_args()
    base = args.base_url.rstrip("/")

    health = must_api(base, "/api/health")
    ocr_available = bool(health.get("ocr_available", False))
    ocr_provider = health.get("ocr_provider", "none")
    print(f"Health: ocr_provider={ocr_provider}, ocr_available={ocr_available}")
    if not ocr_available:
        print("WARNING: OCR unavailable — sample 06 expected=HOLD and sample 06 reject path will not be exercised!")

    print(f"1. Resetting database at {base}...")
    must_api(base, "/api/admin/reset", "POST")

    print("2. Processing all 10 samples in documented order...")
    invoices: dict[str, dict[str, Any]] = {}
    for filename, exp_decision, exp_status in BASE_SAMPLES:
        if filename == "06_inv_orion_scanned.pdf" and not ocr_available:
            exp_decision, exp_status = "HOLD", "ON_HOLD"

        created = must_api(base, f"/api/samples/{filename}/process", "POST")
        inv = wait_for_done(base, created["id"])
        invoices[filename] = inv
        got_dec = inv.get("decision")
        got_stat = inv.get("final_status")
        print(f"   {filename}: decision={got_dec} (expected {exp_decision}), final_status={got_stat} (expected {exp_status})")
        if inv.get("status") != "completed" or got_dec != exp_decision or got_stat != exp_status:
            print(f"MISMATCH on {filename}: status={inv.get('status')}, decision={got_dec} != {exp_decision}, final_status={got_stat} != {exp_status}")
            return 1

    inv2_id = invoices["02_inv_brightline_variance.pdf"]["id"]
    inv6_id = invoices["06_inv_orion_scanned.pdf"]["id"]

    print("3. Approving sample 02...")
    rev2 = must_api(base, f"/api/invoices/{inv2_id}/review", "POST", {
        "action": "approve",
        "reviewer": "E2E Reviewer",
        "note": "Approved variance in E2E",
    })
    if rev2["final_status"] != "APPROVED":
        print(f"MISMATCH: expected APPROVED after review 02, got {rev2['final_status']}")
        return 1

    print("4. Verifying second approve of sample 02 returns 409...")
    status_dup, _ = api(base, f"/api/invoices/{inv2_id}/review", "POST", {
        "action": "approve",
        "reviewer": "E2E Reviewer",
        "note": "Duplicate approve attempt",
    })
    if status_dup != 409:
        print(f"MISMATCH: expected 409 on repeat approve of 02, got {status_dup}")
        return 1

    if ocr_available:
        print("5. Rejecting sample 06...")
        rev6 = must_api(base, f"/api/invoices/{inv6_id}/review", "POST", {
            "action": "reject",
            "reviewer": "E2E Reviewer",
            "note": "Rejected scanned invoice in E2E",
        })
        if rev6["final_status"] != "REJECTED":
            print(f"MISMATCH: expected REJECTED after review 06, got {rev6['final_status']}")
            return 1
    else:
        print("5. WARNING: sample 06 reject path not exercised (OCR unavailable).")

    print("6. Checking dashboard summary...")
    dash = must_api(base, "/api/dashboard/summary")
    expected_outcomes = {
        "APPROVED": 5,
        "PENDING_REVIEW": 0,
        "ON_HOLD": 1 if ocr_available else 2,
        "REJECTED": 4 if ocr_available else 3,
    }
    if dash["by_outcome"] != expected_outcomes:
        print(f"MISMATCH in by_outcome: {dash['by_outcome']} != {expected_outcomes}")
        return 1
    expected_human = {
        "pending_review": 0,
        "reviewed_approved": 1,
        "reviewed_rejected": 1 if ocr_available else 0,
        "total_reviewed": 2 if ocr_available else 1,
    }
    if dash["human"] != expected_human:
        print(f"MISMATCH in human: {dash['human']} != {expected_human}")
        return 1
    print(f"   by_outcome={dash['by_outcome']}")
    print(f"   total_amount_by_outcome={dash['total_amount_by_outcome']}")
    print(f"   human={dash['human']}")

    print("7. Checking PO balance consumed exactly once...")
    if abs(float(dash["total_amount_by_outcome"]["APPROVED"]) - 79274.5) >= 0.01:
        print(f"MISMATCH: expected total APPROVED $79,274.50, got {dash['total_amount_by_outcome']['APPROVED']}")
        return 1
    print("   Verified total_amount_by_outcome['APPROVED'] == $79,274.50 (07 duplicate did not double-consume)")

    if not ocr_available:
        print("WARNING: sample 06 reject path not exercised (OCR unavailable).")
    print("E2E VERIFICATION PASSED (ALL 10 SAMPLES)!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
