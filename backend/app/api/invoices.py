"""Invoice endpoints: upload, list, detail, events, file download."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Invoice, PurchaseOrder, ReviewAction, StageEvent
from app.pipeline import runner
from app.pipeline.config import VARIANCE_WARN_THRESHOLD
from app.pipeline.normalize import to_cents
from app.schemas import ReviewRequest

router = APIRouter(prefix="/invoices")


@router.post("", status_code=status.HTTP_202_ACCEPTED)
async def upload_invoice(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Upload an invoice PDF/image for asynchronous processing."""
    filename = file.filename or "invoice.pdf"
    content_type = file.content_type
    file_bytes = await file.read()

    # create_invoice handles 415 (unsupported ext) and 413 (size > 10MB)
    invoice = runner.create_invoice(
        session=db,
        filename=filename,
        content_type=content_type,
        file_bytes=file_bytes,
    )

    background_tasks.add_task(runner.run_pipeline, invoice.id)

    return {
        "id": invoice.id,
        "status": invoice.status,
        "filename": invoice.filename,
    }


@router.get("")
def list_invoices(
    decision: Optional[str] = Query(None, description="Filter by decision: APPROVE, REVIEW, HOLD, REJECT"),
    status: Optional[str] = Query(None, description="Filter by status (queued, processing, completed, failed) or final_status (PENDING_REVIEW, APPROVED, REJECTED, ON_HOLD)"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List processed invoices with pagination and optional filtering."""
    query = select(
        Invoice.id,
        Invoice.filename,
        Invoice.file_hash,
        Invoice.status,
        Invoice.decision,
        Invoice.final_status,
        Invoice.vendor_id,
        Invoice.po_number,
        Invoice.invoice_number,
        Invoice.invoice_number_norm,
        Invoice.invoice_date,
        Invoice.currency,
        Invoice.total,
        Invoice.reviewed_by,
        Invoice.reviewed_at,
        Invoice.review_action,
        Invoice.review_note,
        Invoice.created_at,
        Invoice.finished_at,
        Invoice.error,
    ).order_by(Invoice.created_at.desc())

    if decision:
        query = query.where(Invoice.decision == decision)
    if status:
        if status in ("PENDING_REVIEW", "APPROVED", "REJECTED", "ON_HOLD"):
            query = query.where(Invoice.final_status == status)
        else:
            query = query.where(Invoice.status == status)

    query = query.offset(offset).limit(limit)
    rows = db.execute(query).mappings().all()

    items = []
    for row in rows:
        item = dict(row)
        if item["total"] is not None:
            item["total"] = float(item["total"])
        if item.get("reviewed_at") is not None:
            item["reviewed_at"] = item["reviewed_at"].isoformat()
        if item["created_at"] is not None:
            item["created_at"] = item["created_at"].isoformat()
        if item["finished_at"] is not None:
            item["finished_at"] = item["finished_at"].isoformat()
        items.append(item)
    return items


@router.get("/{id}")
def get_invoice_detail(
    id: str,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Get full details of a specific invoice."""
    invoice = db.get(Invoice, id)
    if invoice is None:
        raise HTTPException(status_code=404, detail=f"Invoice '{id}' not found.")

    event_count = db.scalar(
        select(func.count(StageEvent.id)).where(StageEvent.invoice_id == id)
    ) or 0

    # Build reasons list from checks if available
    reasons = []
    duplicate_of = None
    po_inferred = False
    explanation_source = "template"

    if invoice.checks:
        for chk in invoice.checks:
            if isinstance(chk, dict):
                if chk.get("status") in ("warning", "failed") and chk.get("code"):
                    reasons.append({
                        "code": chk["code"],
                        "message": chk.get("message", ""),
                        "severity": chk.get("outcome", "REVIEW"),
                    })
                if chk.get("name") == "check_duplicate" and chk.get("details", {}).get("original_invoice_id"):
                    duplicate_of = {
                        "id": chk["details"]["original_invoice_id"],
                        "invoice_number": chk["details"].get("original_invoice_number"),
                    }
                if chk.get("name") == "match_po" and chk.get("details", {}).get("reason") == "inferred_by_amount_and_items":
                    po_inferred = True

    # Find explanation source from stage_events if available
    explain_ev = db.scalar(
        select(StageEvent).where(
            StageEvent.invoice_id == id,
            StageEvent.stage == "explain",
            StageEvent.status == "passed",
        )
    )
    if explain_ev and explain_ev.detail and isinstance(explain_ev.detail, dict):
        explanation_source = explain_ev.detail.get("source", "template")

    # Build po object if po_number exists
    po_obj = None
    if invoice.po_number:
        po_row = db.get(PurchaseOrder, invoice.po_number)
        if po_row:
            approved_invoices = db.scalars(
                select(Invoice).where(
                    Invoice.po_number == invoice.po_number,
                    Invoice.id != invoice.id,
                    (Invoice.final_status == "APPROVED") | ((Invoice.final_status.is_(None)) & (Invoice.decision == "APPROVE")),
                )
            ).all()
            approved_cents = sum(int(round(float(inv.total) * 100)) for inv in approved_invoices if inv.total is not None)
            po_obj = {
                "number": po_row.po_number,
                "total": float(po_row.amount) if po_row.amount is not None else None,
                "approved_to_date": float(approved_cents / 100.0),
                "inferred": po_inferred,
            }
        else:
            po_obj = {
                "number": invoice.po_number,
                "total": None,
                "approved_to_date": 0.0,
                "inferred": po_inferred,
            }

    # Processing ms = wall-clock duration of pipeline
    processing_ms = None
    if invoice.finished_at and invoice.created_at:
        processing_ms = int(round((invoice.finished_at - invoice.created_at).total_seconds() * 1000))

    return {
        "id": invoice.id,
        "filename": invoice.filename,
        "file_hash": invoice.file_hash,
        "status": invoice.status,
        "decision": invoice.decision,
        "final_status": invoice.final_status,
        "vendor_id": invoice.vendor_id,
        "po_number": invoice.po_number,
        "po": po_obj,
        "duplicate_of": duplicate_of,
        "invoice_number": invoice.invoice_number,
        "invoice_number_norm": invoice.invoice_number_norm,
        "invoice_date": invoice.invoice_date,
        "currency": invoice.currency,
        "total": float(invoice.total) if invoice.total is not None else None,
        "extracted": invoice.extracted,
        "checks": invoice.checks,
        "reasons": reasons,
        "explanation": invoice.explanation,
        "explanation_source": explanation_source,
        "email_draft": invoice.email_draft,
        "error": invoice.error,
        "reviewed_by": invoice.reviewed_by,
        "reviewed_at": invoice.reviewed_at.isoformat() if invoice.reviewed_at else None,
        "review_action": invoice.review_action,
        "review_note": invoice.review_note,
        "events_count": event_count,
        "created_at": invoice.created_at.isoformat() if invoice.created_at else None,
        "finished_at": invoice.finished_at.isoformat() if invoice.finished_at else None,
        "processing_ms": processing_ms,
    }


@router.get("/{id}/events")
def get_invoice_events(
    id: str,
    after_seq: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Retrieve stage events for an invoice newer than after_seq.
    
    Includes current invoice status so clients can poll cleanly until completion.
    """
    invoice = db.get(Invoice, id)
    if invoice is None:
        raise HTTPException(status_code=404, detail=f"Invoice '{id}' not found.")

    events = db.execute(
        select(StageEvent)
        .where(StageEvent.invoice_id == id, StageEvent.seq > after_seq)
        .order_by(StageEvent.seq.asc())
    ).scalars().all()

    return {
        "invoice_id": invoice.id,
        "status": invoice.status,
        "decision": invoice.decision,
        "events": [
            {
                "id": ev.id,
                "seq": ev.seq,
                "stage": ev.stage,
                "status": ev.status,
                "message": ev.message,
                "detail": ev.detail,
                "started_at": ev.started_at.isoformat() if ev.started_at else None,
                "ended_at": ev.ended_at.isoformat() if ev.ended_at else None,
            }
            for ev in events
        ],
    }


@router.get("/{id}/file")
def download_invoice_file(
    id: str,
    db: Session = Depends(get_db),
) -> Response:
    """Download the original uploaded invoice file."""
    invoice = db.get(Invoice, id)
    if invoice is None:
        raise HTTPException(status_code=404, detail=f"Invoice '{id}' not found.")
    if not invoice.file_bytes:
        raise HTTPException(status_code=404, detail="File content not available for this invoice.")

    filename = invoice.filename or "invoice.pdf"
    ext = Path(filename).suffix.lower()
    media_type_map = {
        ".pdf": "application/pdf",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
    }
    media_type = media_type_map.get(ext, "application/octet-stream")

    return Response(
        content=invoice.file_bytes,
        media_type=media_type,
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )


@router.post("/{id}/review")
def review_invoice(
    id: str,
    req: ReviewRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Human review decision (approve or reject) for an invoice in PENDING_REVIEW status."""
    from datetime import datetime, timezone
    from app.pipeline.event_writer import EventWriter

    action = req.action.strip().lower()
    if action not in ("approve", "reject"):
        raise HTTPException(
            status_code=422,
            detail="Invalid review action. Allowed actions are 'approve' or 'reject'.",
        )

    if action == "reject" and not (req.note and req.note.strip()):
        raise HTTPException(
            status_code=422,
            detail="A note is required when rejecting an invoice in review.",
        )

    # Acquire pipeline lock for atomic transaction and serialization
    with runner._pipeline_lock:
        invoice = db.get(Invoice, id)
        if invoice is None:
            raise HTTPException(status_code=404, detail=f"Invoice '{id}' not found.")

        if invoice.final_status != "PENDING_REVIEW":
            raise HTTPException(
                status_code=409,
                detail={
                    "error": f"Invoice cannot be reviewed in status '{invoice.final_status}'. Allowed only when final_status is 'PENDING_REVIEW'.",
                    "current_status": invoice.final_status,
                },
            )

        now = datetime.now(timezone.utc)

        if action == "approve":
            # If invoice is associated with a PO, check remaining balance
            # Uses the same PO-balance variance logic as the pipeline (VARIANCE_WARN_THRESHOLD = 5%)
            if invoice.po_number:
                po = db.get(PurchaseOrder, invoice.po_number)
                if po and po.amount is not None:
                    po_total_cents = to_cents(po.amount)
                    inv_total_cents = to_cents(invoice.total) if invoice.total is not None else 0

                    # Calculate approved so far on this PO (excluding this invoice)
                    prior_approved = db.scalars(
                        select(Invoice).where(
                            Invoice.po_number == invoice.po_number,
                            Invoice.id != invoice.id,
                            (Invoice.final_status == "APPROVED") | (
                                (Invoice.final_status.is_(None)) & (Invoice.decision == "APPROVE")
                            ),
                        )
                    ).all()
                    approved_cents = sum(to_cents(inv.total) for inv in prior_approved if inv.total is not None)
                    cumulative_cents = approved_cents + inv_total_cents

                    # Pipeline allows up to VARIANCE_WARN_THRESHOLD (5%) for human review acceptance
                    max_allowed_cents = int(round(po_total_cents * (1.0 + VARIANCE_WARN_THRESHOLD)))

                    if cumulative_cents > max_allowed_cents:
                        remaining_cents = max(0, max_allowed_cents - approved_cents)
                        raise HTTPException(
                            status_code=409,
                            detail={
                                "error": f"insufficient PO balance: remaining balance (including variance tolerance) is ${remaining_cents/100:.2f}, but invoice requires ${inv_total_cents/100:.2f}.",
                                "current_status": invoice.final_status,
                                "po_number": po.po_number,
                                "remaining_balance": float(remaining_cents / 100),
                            },
                        )

            invoice.final_status = "APPROVED"
            out_status = "passed"
            msg = f"Invoice approved by reviewer '{req.reviewer}'."
        else:
            invoice.final_status = "REJECTED"
            out_status = "failed"
            msg = f"Invoice rejected by reviewer '{req.reviewer}'."

        invoice.reviewed_by = req.reviewer
        invoice.reviewed_at = now
        invoice.review_action = action
        invoice.review_note = req.note.strip() if req.note else None

        # Record in review_actions table
        ra = ReviewAction(
            invoice_id=invoice.id,
            outcome=action.upper(),
            note=invoice.review_note,
            created_at=now,
        )
        db.add(ra)

        # Get max seq for stage_events and record human_review event
        max_seq = db.scalar(
            select(func.max(StageEvent.seq)).where(StageEvent.invoice_id == invoice.id)
        ) or 0
        new_seq = max_seq + 1

        # Record StageEvent directly using the current session
        se = StageEvent(
            invoice_id=invoice.id,
            seq=new_seq,
            stage="human_review",
            status=out_status,
            message=msg,
            detail={
                "action": action,
                "reviewer": req.reviewer,
                "note": invoice.review_note,
                "final_status": invoice.final_status,
            },
            started_at=now,
            ended_at=now,
        )
        db.add(se)
        db.commit()

        return {
            "status": "ok",
            "invoice_id": invoice.id,
            "decision": invoice.decision,
            "final_status": invoice.final_status,
            "reviewed_by": invoice.reviewed_by,
            "reviewed_at": invoice.reviewed_at.isoformat() if invoice.reviewed_at else None,
            "review_action": invoice.review_action,
            "review_note": invoice.review_note,
        }
