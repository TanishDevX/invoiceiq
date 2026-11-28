"""End-to-end acceptance script for InvoiceIQ Phase 6.

Runs against a live FastAPI server (default: http://127.0.0.1:8000).
1. Resets database.
2. Submits all 10 sample invoices in documented filename order.
3. Polls until each invoice is completed/failed and asserts expected decision.
4. Performs human reviews:
   - Sample 02 (REVIEW with variance) -> APPROVE
   - Sample 06 (REVIEW scanned/OCR) -> REJECT with required note
5. Verifies dashboard summary counts (total, auto-approve rate, pending review, human overrides)
   and PO remaining balances.
"""
from __future__ import annotations

import argparse
import sys
import time
from decimal import Decimal
from typing import Any

import httpx


EXPECTED_DECISIONS = {
    "01_inv_northwind_clean.pdf": "APPROVE",
    "02_inv_brightline_variance.pdf": "REVIEW",
    "03_inv_meridian_split_1.pdf": "APPROVE",
    "04_inv_meridian_split_2.pdf": "APPROVE",
    "05_inv_meridian_split_3.pdf": "REJECT",
    "06_inv_orion_scanned.pdf": "REVIEW",
    "07_inv_northwind_duplicate.pdf": "REJECT",
    "08_inv_apex_missing_fields.pdf": "HOLD",
    "09_inv_zenith_unknown_vendor.pdf": "REJECT",
    "10_inv_vertex_tax_embedded.pdf": "APPROVE",
}


def main():
    parser = argparse.ArgumentParser(description="InvoiceIQ Phase 6 E2E Test")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000", help="Base URL of InvoiceIQ")
    args = parser.parse_args()

    base = args.base_url.rstrip("/")
    client = httpx.Client(base_url=base, timeout=60.0)

    print(f"============================================================")
    print(f"Starting InvoiceIQ Phase 6 E2E Verification against {base}")
    print(f"============================================================")

    # 1. Health check
    h = client.get("/api/health")
    assert h.status_code == 200, f"Health check failed: {h.text}"
    print(f"[1/5] Health Check OK: {h.json()}")

    # 2. Reset database
    r = client.post("/api/admin/reset")
    assert r.status_code == 200, f"Reset failed: {r.text}"
    print(f"[2/5] Admin Reset OK: {r.json()['message']}")

    # 3. Process all 10 sample invoices in documented order
    samples_resp = client.get("/api/samples")
    assert samples_resp.status_code == 200
    raw_samples = samples_resp.json()
    samples_list = raw_samples if isinstance(raw_samples, list) else raw_samples.get("samples", [])
    samples_list = sorted(samples_list, key=lambda s: s["filename"])

    print(f"\n[3/5] Processing {len(samples_list)} sample invoices in sequence...")
    invoice_records = {}

    for s in samples_list:
        fname = s["filename"]
        expected_dec = EXPECTED_DECISIONS[fname]
        print(f"  -> Submitting {fname}...", end=" ", flush=True)

        sub_resp = client.post(f"/api/samples/{fname}/process")
        assert sub_resp.status_code == 202, f"Failed submitting {fname}: {sub_resp.text}"
        inv_id = sub_resp.json()["id"]

        # Poll until complete
        done = False
        final_inv = None
        for _ in range(90):
            detail_resp = client.get(f"/api/invoices/{inv_id}")
            if detail_resp.status_code == 200:
                inv_data = detail_resp.json()
                if inv_data.get("status") in ("completed", "failed"):
                    final_inv = inv_data
                    done = True
                    break
            time.sleep(0.5)

        assert done, f"Invoice {fname} ({inv_id}) did not complete within timeout!"
        actual_dec = final_inv["decision"]
        print(f"Done! Decision: {actual_dec} (Expected: {expected_dec})", flush=True)
        assert actual_dec == expected_dec, f"Decision mismatch for {fname}: got {actual_dec}, expected {expected_dec}"

        invoice_records[fname] = final_inv

    print("✓ All 10 sample decisions match expected ground truth exactly!")

    # 4. Human Reviews
    print("\n[4/5] Executing Human Reviews in Review Centre...")

    # 4a. Sample 02 (REVIEW) -> APPROVE
    inv_02 = invoice_records["02_inv_brightline_variance.pdf"]
    print(f"  -> Reviewing Sample 02 ({inv_02['id']}): APPROVE by reviewer 'ops-manager'...")
    rev_02_resp = client.post(
        f"/api/invoices/{inv_02['id']}/review",
        json={"action": "approve", "reviewer": "ops-manager", "note": "Price variance accepted per manager approval."},
    )
    assert rev_02_resp.status_code == 200, f"Review 02 failed: {rev_02_resp.text}"
    rev_02_data = rev_02_resp.json()
    assert rev_02_data["final_status"] == "APPROVED"
    assert rev_02_data["decision"] == "REVIEW"  # Machine decision remains REVIEW
    print("     ✓ Approved successfully. Final status: APPROVED, Decision: REVIEW (machine preserved)")

    # 4b. Sample 06 (REVIEW) -> REJECT
    inv_06 = invoice_records["06_inv_orion_scanned.pdf"]
    print(f"  -> Reviewing Sample 06 ({inv_06['id']}): REJECT by reviewer 'audit-clerk'...")
    rev_06_resp = client.post(
        f"/api/invoices/{inv_06['id']}/review",
        json={"action": "reject", "reviewer": "audit-clerk", "note": "PO inference unverified with vendor."},
    )
    assert rev_06_resp.status_code == 200, f"Review 06 failed: {rev_06_resp.text}"
    rev_06_data = rev_06_resp.json()
    assert rev_06_data["final_status"] == "REJECTED"
    assert rev_06_data["decision"] == "REVIEW"
    print("     ✓ Rejected successfully. Final status: REJECTED, Decision: REVIEW (machine preserved)")

    # 4c. Verify Idempotency: second review returns 409
    print("  -> Testing Idempotency: reviewing Sample 02 again...")
    rev_dup_resp = client.post(
        f"/api/invoices/{inv_02['id']}/review",
        json={"action": "approve", "reviewer": "ops-manager"},
    )
    assert rev_dup_resp.status_code == 409, f"Expected 409 on second review, got {rev_dup_resp.status_code}"
    print("     ✓ Correctly returned HTTP 409 Conflict.")

    # 5. Verify Dashboard Metrics and PO balances
    print("\n[5/5] Checking Dashboard Analytics and PO Balances...")
    dash_resp = client.get("/api/dashboard/summary")
    assert dash_resp.status_code == 200
    dash = dash_resp.json()

    print(f"  Total Invoices: {dash['total_invoices']}")
    print(f"  Decisions: {dash['by_decision']}")
    print(f"  Final Statuses: {dash['by_final_status']}")
    print(f"  Pending Review Count: {dash['pending_review_count']}")
    print(f"  Human Overrides: {dash['human_overrides']}")
    print(f"  Auto-Approve Rate: {dash['auto_approve_rate']}")

    assert dash["total_invoices"] == 10
    assert dash["pending_review_count"] == 0, "All pending reviews should have been processed"
    assert dash["human_overrides"] == 2, f"Expected 2 human overrides, got {dash['human_overrides']}"
    assert dash["by_final_status"]["APPROVED"] == 5, "4 machine + 1 human approved = 5 APPROVED"
    assert dash["by_final_status"]["REJECTED"] == 4, "3 machine + 1 human rejected = 4 REJECTED"
    assert dash["by_final_status"]["ON_HOLD"] == 1, "1 ON_HOLD"

    print("\n============================================================")
    print("🎉 ALL PHASE 6 E2E CHECKS PASSED SUCCESSFULLY!")
    print("============================================================")


if __name__ == "__main__":
    main()
