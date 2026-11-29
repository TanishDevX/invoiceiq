"""End-to-end verification script for InvoiceIQ (Phase 6.7)."""
from __future__ import annotations

import json
import sys
import time
import urllib.request
from typing import Any


BASE = "http://127.0.0.1:8000"


def api(path: str, method: str = "GET", data: dict[str, Any] | None = None) -> Any:
    url = f"{BASE}{path}"
    headers = {"Content-Type": "application/json"} if data is not None else {}
    body = json.dumps(data).encode("utf-8") if data is not None else None
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def wait_for_done(invoice_id: str, timeout: float = 60.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        inv = api(f"/api/invoices/{invoice_id}")
        if inv.get("status") in ("completed", "failed"):
            return inv
        time.sleep(0.5)
    raise TimeoutError(f"Invoice {invoice_id} did not finish within {timeout}s")


def main() -> int:
    print("1. Resetting demo database...")
    api("/api/admin/reset", "POST")

    print("2. Processing sample 01 (clean APPROVE) and sample 02 (variance REVIEW)...")
    inv1_id = api("/api/samples/01_inv_northwind_clean.pdf/process", "POST")["id"]
    inv1 = wait_for_done(inv1_id)
    assert inv1["decision"] == "APPROVE", f"Expected APPROVE, got {inv1['decision']}"
    assert inv1["final_status"] == "APPROVED"

    inv2_id = api("/api/samples/02_inv_brightline_variance.pdf/process", "POST")["id"]
    inv2 = wait_for_done(inv2_id)
    assert inv2["decision"] == "REVIEW", f"Expected REVIEW, got {inv2['decision']}"
    assert inv2["final_status"] == "PENDING_REVIEW"

    dash_before = api("/api/dashboard/summary")
    assert dash_before["auto_approve_rate"] == 0.5
    assert dash_before["effective_approval_rate"] == 0.5
    assert dash_before["human"]["pending_review"] == 1
    print(f"   Before review: auto_approve_rate={dash_before['auto_approve_rate']}, total_approved=${dash_before['total_amount_by_outcome']['APPROVED']}")

    print("3. Approving sample 02 via POST /api/invoices/{id}/review...")
    rev2 = api(f"/api/invoices/{inv2_id}/review", "POST", {
        "action": "approve",
        "reviewer": "E2E Reviewer",
        "note": "Approved variance in E2E",
    })
    assert rev2["final_status"] == "APPROVED"
    assert rev2["decision"] == "REVIEW"

    dash_after_approve = api("/api/dashboard/summary")
    assert dash_after_approve["by_outcome"]["APPROVED"] == 2
    assert dash_after_approve["by_outcome"]["PENDING_REVIEW"] == 0
    assert dash_after_approve["total_amount_by_outcome"]["APPROVED"] == 21274.5
    assert dash_after_approve["human"] == {
        "pending_review": 0,
        "reviewed_approved": 1,
        "reviewed_rejected": 0,
        "total_reviewed": 1,
    }
    assert dash_after_approve["auto_approve_rate"] == 0.5, "Touchless rate must stay machine-only (0.5)"
    assert dash_after_approve["effective_approval_rate"] == 1.0
    assert len(dash_after_approve["recent_reviews"]) == 1
    assert dash_after_approve["recent_reviews"][0]["reviewed_by"] == "E2E Reviewer"
    print(f"   After approve 02: total_approved=${dash_after_approve['total_amount_by_outcome']['APPROVED']}, effective_approval_rate={dash_after_approve['effective_approval_rate']}")

    print("4. Processing sample 06 and testing reject path...")
    inv6_id = api("/api/samples/06_inv_orion_scanned.pdf/process", "POST")["id"]
    inv6 = wait_for_done(inv6_id)
    if inv6["final_status"] == "PENDING_REVIEW":
        rev6 = api(f"/api/invoices/{inv6_id}/review", "POST", {
            "action": "reject",
            "reviewer": "E2E Reviewer",
            "note": "Rejected scanned invoice in E2E",
        })
        assert rev6["final_status"] == "REJECTED"

        dash_after_reject = api("/api/dashboard/summary")
        assert dash_after_reject["by_outcome"]["APPROVED"] == 2
        assert dash_after_reject["by_outcome"]["REJECTED"] == 1
        assert dash_after_reject["total_amount_by_outcome"]["APPROVED"] == 21274.5
        assert dash_after_reject["human"] == {
            "pending_review": 0,
            "reviewed_approved": 1,
            "reviewed_rejected": 1,
            "total_reviewed": 2,
        }
        # auto_approve_rate = 1/3 (~0.3333), effective_approval_rate = 2/3 (~0.6667)
        assert abs(dash_after_reject["auto_approve_rate"] - 0.3333) < 0.001
        assert abs(dash_after_reject["effective_approval_rate"] - 0.6667) < 0.001
        assert len(dash_after_reject["recent_reviews"]) == 2
        assert dash_after_reject["recent_reviews"][0]["id"] == inv6_id
        assert dash_after_reject["recent_reviews"][0]["review_action"] == "REJECTED"
        print(f"   After reject 06: human={dash_after_reject['human']}, auto_approve_rate={dash_after_reject['auto_approve_rate']}, effective_approval_rate={dash_after_reject['effective_approval_rate']}")
    else:
        print(f"   Sample 06 finished with {inv6['final_status']} (not PENDING_REVIEW); skipped reject assertion.")

    revs = api("/api/reviews")
    assert revs["total"] >= 1
    print(f"5. /api/reviews returned total={revs['total']} items.")
    print("E2E VERIFICATION PASSED!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
