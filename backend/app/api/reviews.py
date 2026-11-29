"""Human review history endpoints."""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Invoice, Vendor

router = APIRouter(prefix="/reviews")


def _resolve_vendor_name(vendor_name_col: str | None, extracted: Any) -> str | None:
    if vendor_name_col:
        return vendor_name_col
    if isinstance(extracted, dict):
        return extracted.get("vendor_name")
    return None


@router.get("")
def list_reviews(
    action: Optional[str] = Query(None, description="Filter by review action: APPROVED or REJECTED"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """List reviewed invoices ordered newest first by reviewed_at, with total count."""
    base_filter = Invoice.reviewed_at.is_not(None)

    filters = [base_filter]
    if action:
        act = action.strip().upper()
        if act in ("APPROVE", "APPROVED"):
            filters.append((Invoice.review_action.in_(["approve", "APPROVE", "approved", "APPROVED"])) | (Invoice.final_status == "APPROVED"))
        elif act in ("REJECT", "REJECTED"):
            filters.append((Invoice.review_action.in_(["reject", "REJECT", "rejected", "REJECTED"])) | (Invoice.final_status == "REJECTED"))

    total = db.scalar(select(func.count(Invoice.id)).where(*filters)) or 0

    rows = db.execute(
        select(
            Invoice.id,
            Invoice.filename,
            Invoice.po_number,
            Invoice.invoice_number,
            Invoice.vendor_id,
            Vendor.name.label("vendor_name"),
            Invoice.extracted,
            Invoice.total,
            Invoice.currency,
            Invoice.decision,
            Invoice.final_status,
            Invoice.review_action,
            Invoice.reviewed_by,
            Invoice.review_note,
            Invoice.reviewed_at,
        )
        .outerjoin(Vendor, Invoice.vendor_id == Vendor.id)
        .where(*filters)
        .order_by(Invoice.reviewed_at.desc())
        .offset(offset)
        .limit(limit)
    ).mappings().all()

    items = []
    for row in rows:
        act_lower = (row["review_action"] or "").strip().lower()
        normalized_action = (
            "APPROVED" if (act_lower in ("approve", "approved") or row["final_status"] == "APPROVED") else "REJECTED"
        )
        items.append({
            "id": row["id"],
            "filename": row["filename"],
            "po_number": row["po_number"],
            "invoice_number": row["invoice_number"],
            "vendor_id": row["vendor_id"],
            "vendor_name": _resolve_vendor_name(row["vendor_name"], row["extracted"]),
            "total": float(row["total"]) if row["total"] is not None else None,
            "currency": row["currency"] or "USD",
            "machine_decision": row["decision"],
            "review_action": normalized_action,
            "reviewed_by": row["reviewed_by"],
            "review_note": row["review_note"],
            "reviewed_at": row["reviewed_at"].isoformat() if row["reviewed_at"] else None,
        })

    return {
        "items": items,
        "total": total,
    }
