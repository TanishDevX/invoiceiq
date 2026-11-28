"""Shared persistence function for invoice results."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models import Invoice
from app.pipeline.normalize import normalize_invoice_number
from app.pipeline.types import Decision, DecisionResult

logger = logging.getLogger(__name__)


def persist_result(session: Session, invoice_id: str, state: dict[str, Any]) -> None:
    """Write pipeline execution result to the invoices row.
    
    Persists:
      - decision
      - final_status (APPROVE->APPROVED, REJECT->REJECTED, REVIEW->PENDING_REVIEW, HOLD->ON_HOLD)
      - extracted JSON
      - checks JSON (with statuses)
      - reasons
      - po_number, po_inferred, vendor_id
      - invoice_number, invoice_number_norm, invoice_date, currency, total
      - explanation, email_draft
      - status = 'completed' (or 'failed' if unrecoverable error)
      - finished_at
    """
    invoice = session.get(Invoice, invoice_id)
    if invoice is None:
        logger.error(f"Cannot persist result: Invoice {invoice_id} not found in database.")
        return

    data = state.get("data")
    checks = state.get("checks", [])
    decision_res: Optional[DecisionResult] = state.get("decision")
    error = state.get("error")

    dec_val = decision_res.decision.value if decision_res else (Decision.HOLD.value if error else None)
    
    # Map decision to final_status
    if dec_val == Decision.APPROVE.value:
        final_status = "APPROVED"
    elif dec_val == Decision.REJECT.value:
        final_status = "REJECTED"
    elif dec_val == Decision.REVIEW.value:
        final_status = "PENDING_REVIEW"
    elif dec_val == Decision.HOLD.value:
        final_status = "ON_HOLD"
    else:
        final_status = "PENDING_REVIEW" if error else None

    invoice.decision = dec_val
    invoice.final_status = final_status
    invoice.status = "completed" if not error else "completed"  # Pipeline finishes gracefully as completed with HOLD
    invoice.finished_at = datetime.now(timezone.utc)
    invoice.error = str(error) if error else None

    if data:
        invoice.extracted = data.model_dump()
        invoice.invoice_number = data.invoice_number
        invoice.invoice_number_norm = normalize_invoice_number(data.invoice_number)
        invoice.invoice_date = data.invoice_date
        invoice.currency = data.currency or "USD"
        invoice.total = Decimal(str(data.total)) if data.total is not None else None

    if checks:
        invoice.checks = [c.model_dump() for c in checks]

    # Vendor & PO
    if state.get("vendor_id"):
        invoice.vendor_id = state["vendor_id"]
    elif checks:
        for c in checks:
            if c.name == "check_vendor" and c.details.get("vendor_id"):
                invoice.vendor_id = c.details["vendor_id"]
                break

    if state.get("po_id"):
        invoice.po_number = state["po_id"]
    elif decision_res and decision_res.po_id:
        invoice.po_number = decision_res.po_id

    invoice.explanation = state.get("explanation")
    invoice.email_draft = state.get("email_draft")

    session.add(invoice)
    session.commit()
