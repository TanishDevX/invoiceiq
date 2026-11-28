"""Dashboard analytics and summary endpoints."""
from __future__ import annotations

from collections import Counter
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Invoice

router = APIRouter(prefix="/dashboard")


@router.get("/summary")
def get_dashboard_summary(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Aggregate high-level metrics across all processed invoices."""
    all_invoices = db.execute(
        select(
            Invoice.id,
            Invoice.filename,
            Invoice.status,
            Invoice.decision,
            Invoice.final_status,
            Invoice.total,
            Invoice.currency,
            Invoice.checks,
            Invoice.created_at,
            Invoice.finished_at,
        ).order_by(Invoice.created_at.desc())
    ).mappings().all()

    total_invoices = len(all_invoices)
    by_decision = {"APPROVE": 0, "REVIEW": 0, "HOLD": 0, "REJECT": 0}
    by_final_status = {"APPROVED": 0, "PENDING_REVIEW": 0, "ON_HOLD": 0, "REJECTED": 0}
    total_amount_by_decision = {"APPROVE": 0.0, "REVIEW": 0.0, "HOLD": 0.0, "REJECT": 0.0}

    pending_review_count = 0
    human_overrides = 0
    processing_durations_ms: list[float] = []
    reason_counts: Counter[str] = Counter()

    for inv in all_invoices:
        dec = inv["decision"]
        if dec in by_decision:
            by_decision[dec] += 1
            if inv["total"] is not None:
                total_amount_by_decision[dec] += float(inv["total"])

        fs = inv["final_status"]
        if fs in by_final_status:
            by_final_status[fs] += 1

        if fs == "PENDING_REVIEW":
            pending_review_count += 1

        # Check if human reviewed and altered outcome
        if dec == "REVIEW" and fs in ("APPROVED", "REJECTED"):
            human_overrides += 1

        if inv["finished_at"] and inv["created_at"]:
            dur_ms = (inv["finished_at"] - inv["created_at"]).total_seconds() * 1000.0
            if dur_ms >= 0:
                processing_durations_ms.append(dur_ms)

        # Collect warning/failed reason codes from checks
        if inv["checks"] and isinstance(inv["checks"], list):
            for chk in inv["checks"]:
                if isinstance(chk, dict) and chk.get("status") in ("warning", "failed") and chk.get("code"):
                    reason_counts[chk["code"]] += 1

    approved_count = by_decision["APPROVE"]
    auto_approve_rate = round(approved_count / total_invoices, 4) if total_invoices > 0 else 0.0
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
        "pending_review_count": pending_review_count,
        "human_overrides": human_overrides,
        "auto_approve_rate": auto_approve_rate,
        "avg_processing_ms": avg_processing_ms,
        "total_amount_by_decision": {k: round(v, 2) for k, v in total_amount_by_decision.items()},
        "top_reasons": top_reasons,
        "recent_invoices": recent,
    }
