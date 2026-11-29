"""Dashboard analytics and summary endpoints."""
from __future__ import annotations

from collections import Counter
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Invoice, Vendor

router = APIRouter(prefix="/dashboard")


def _resolve_vendor_name(vendor_name_col: str | None, extracted: Any) -> str | None:
    if vendor_name_col:
        return vendor_name_col
    if isinstance(extracted, dict):
        return extracted.get("vendor_name")
    return None


@router.get("/summary")
def get_dashboard_summary(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Aggregate high-level metrics across all processed invoices."""
    all_invoices = db.execute(
        select(
            Invoice.id,
            Invoice.filename,
            Invoice.invoice_number,
            Invoice.vendor_id,
            Vendor.name.label("vendor_name"),
            Invoice.extracted,
            Invoice.status,
            Invoice.decision,
            Invoice.final_status,
            Invoice.total,
            Invoice.currency,
            Invoice.checks,
            Invoice.reviewed_by,
            Invoice.reviewed_at,
            Invoice.review_action,
            Invoice.review_note,
            Invoice.created_at,
            Invoice.finished_at,
        )
        .outerjoin(Vendor, Invoice.vendor_id == Vendor.id)
        .order_by(Invoice.created_at.desc())
    ).mappings().all()

    total_invoices = len(all_invoices)
    by_decision = {"APPROVE": 0, "REVIEW": 0, "HOLD": 0, "REJECT": 0}
    by_final_status = {"APPROVED": 0, "PENDING_REVIEW": 0, "ON_HOLD": 0, "REJECTED": 0}
    total_amount_by_decision = {"APPROVE": 0.0, "REVIEW": 0.0, "HOLD": 0.0, "REJECT": 0.0}
    total_amount_by_outcome = {"APPROVED": 0.0, "PENDING_REVIEW": 0.0, "ON_HOLD": 0.0, "REJECTED": 0.0}

    pending_review_count = 0
    human_overrides = 0
    reviewed_approved = 0
    reviewed_rejected = 0
    auto_approved_count = 0
    auto_approved_amount = 0.0
    human_approved_amount = 0.0
    processing_durations_ms: list[float] = []
    reason_counts: Counter[str] = Counter()
    reviewed_rows: list[dict[str, Any]] = []

    for inv in all_invoices:
        amount = float(inv["total"]) if inv["total"] is not None else 0.0
        dec = inv["decision"]
        if dec in by_decision:
            by_decision[dec] += 1
            if inv["total"] is not None:
                total_amount_by_decision[dec] += amount

        # Effective outcome = final_status (or fallback mapped from decision if final_status is None)
        fs = inv["final_status"]
        if fs in by_final_status:
            by_final_status[fs] += 1
            if inv["total"] is not None:
                total_amount_by_outcome[fs] += amount

        if fs == "PENDING_REVIEW":
            pending_review_count += 1

        is_human_reviewed = inv["review_action"] is not None or inv["reviewed_at"] is not None

        # Machine-only auto-approve count & amount (decision == APPROVE and never human-touched)
        if dec == "APPROVE" and not is_human_reviewed:
            auto_approved_count += 1
            if inv["total"] is not None:
                auto_approved_amount += amount

        # Human review tallies
        if is_human_reviewed:
            act_upper = (inv["review_action"] or "").strip().lower()
            if act_upper in ("approve", "approved") or fs == "APPROVED":
                reviewed_approved += 1
                if inv["total"] is not None:
                    human_approved_amount += amount
            elif act_upper in ("reject", "rejected") or fs == "REJECTED":
                reviewed_rejected += 1

            if dec == "REVIEW" and fs in ("APPROVED", "REJECTED"):
                human_overrides += 1

            reviewed_rows.append({
                "id": inv["id"],
                "invoice_number": inv["invoice_number"],
                "vendor_id": inv["vendor_id"],
                "vendor_name": _resolve_vendor_name(inv["vendor_name"], inv["extracted"]),
                "total": float(inv["total"]) if inv["total"] is not None else None,
                "currency": inv["currency"] or "USD",
                "machine_decision": dec,
                "review_action": "APPROVED" if (act_upper in ("approve", "approved") or fs == "APPROVED") else "REJECTED",
                "reviewed_by": inv["reviewed_by"],
                "review_note": inv["review_note"],
                "reviewed_at": inv["reviewed_at"].isoformat() if inv["reviewed_at"] else None,
                "_reviewed_at_sort": inv["reviewed_at"],
            })

        if inv["finished_at"] and inv["created_at"]:
            dur_ms = (inv["finished_at"] - inv["created_at"]).total_seconds() * 1000.0
            if dur_ms >= 0:
                processing_durations_ms.append(dur_ms)

        # Collect warning/failed reason codes from checks
        if inv["checks"] and isinstance(inv["checks"], list):
            for chk in inv["checks"]:
                if isinstance(chk, dict) and chk.get("status") in ("warning", "failed") and chk.get("code"):
                    reason_counts[chk["code"]] += 1

    # Sort recent_reviews by reviewed_at descending, limit 10
    reviewed_rows.sort(
        key=lambda r: r["_reviewed_at_sort"].timestamp() if r["_reviewed_at_sort"] else 0.0,
        reverse=True,
    )
    recent_reviews = [
        {k: v for k, v in r.items() if k != "_reviewed_at_sort"}
        for r in reviewed_rows[:10]
    ]

    auto_approve_rate = round(auto_approved_count / total_invoices, 4) if total_invoices > 0 else 0.0
    effective_approval_rate = round(by_final_status["APPROVED"] / total_invoices, 4) if total_invoices > 0 else 0.0
    avg_processing_ms = (
        round(sum(processing_durations_ms) / len(processing_durations_ms), 1)
        if processing_durations_ms
        else 0.0
    )

    # Top 5 reason codes
    top_reasons = [
        {"code": code, "count": count}
        for code, count in reason_counts.most_common(5)
    ]

    # Recent 10 invoices summary
    recent = []
    for inv in all_invoices[:10]:
        recent.append({
            "id": inv["id"],
            "filename": inv["filename"],
            "status": inv["status"],
            "decision": inv["decision"],
            "final_status": inv["final_status"],
            "total": float(inv["total"]) if inv["total"] is not None else None,
            "currency": inv["currency"],
            "created_at": inv["created_at"].isoformat() if inv["created_at"] else None,
            "finished_at": inv["finished_at"].isoformat() if inv["finished_at"] else None,
        })

    return {
        "total_invoices": total_invoices,
        "by_decision": by_decision,
        "by_final_status": by_final_status,
        "by_outcome": by_final_status,
        "pending_review_count": pending_review_count,
        "human_overrides": human_overrides,
        "human": {
            "pending_review": pending_review_count,
            "reviewed_approved": reviewed_approved,
            "reviewed_rejected": reviewed_rejected,
            "total_reviewed": reviewed_approved + reviewed_rejected,
        },
        "amounts": {
            "auto_approved_amount": round(auto_approved_amount, 2),
            "human_approved_amount": round(human_approved_amount, 2),
        },
        "auto_approve_rate": auto_approve_rate,
        "effective_approval_rate": effective_approval_rate,
        "avg_processing_ms": avg_processing_ms,
        "total_amount_by_decision": {k: round(v, 2) for k, v in total_amount_by_decision.items()},
        "total_amount_by_outcome": {k: round(v, 2) for k, v in total_amount_by_outcome.items()},
        "top_reasons": top_reasons,
        "recent_invoices": recent,
        "recent_reviews": recent_reviews,
    }
