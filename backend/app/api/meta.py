"""Metadata endpoint describing pipeline stages, decisions, statuses, and events."""
from __future__ import annotations

from typing import Any
from fastapi import APIRouter

from app.pipeline.types import Decision

router = APIRouter(prefix="/meta")

STAGES = [
    {"name": "read_document", "label": "Read Document", "description": "Extract text or run OCR on document"},
    {"name": "extract_fields", "label": "Extract Fields", "description": "Extract structured fields using LLM or cache"},
    {"name": "validate_fields", "label": "Validate Fields", "description": "Validate critical fields and confidence scores"},
    {"name": "check_vendor", "label": "Check Vendor", "description": "Match vendor against approved master list"},
    {"name": "check_duplicate", "label": "Check Duplicate", "description": "Check for duplicate prior invoices"},
    {"name": "match_po", "label": "Match Purchase Order", "description": "Match or infer associated purchase order"},
    {"name": "check_amounts", "label": "Check Amounts", "description": "Verify line item math, currency, and PO variance"},
    {"name": "decide", "label": "Synthesize Decision", "description": "Synthesize deterministic decision and reasons"},
    {"name": "explain", "label": "Generate Explanation", "description": "Generate human explanation and vendor email draft"},
    {"name": "save_result", "label": "Save Result", "description": "Persist final decision and invoice state to database"},
]

DECISIONS = [d.value for d in Decision]
FINAL_STATUSES = ["APPROVED", "PENDING_REVIEW", "ON_HOLD", "REJECTED"]
INVOICE_STATUSES = ["queued", "processing", "completed", "failed"]
EVENT_STATUSES = ["running", "passed", "warning", "failed", "skipped"]


@router.get("")
def get_metadata() -> dict[str, Any]:
    """Return pipeline stages, decisions, and status enums for frontend UI."""
    return {
        "stages": STAGES,
        "decisions": DECISIONS,
        "final_statuses": FINAL_STATUSES,
        "statuses": INVOICE_STATUSES,
        "statuses_for_events": EVENT_STATUSES,
    }
