"""Explanation generation and vendor email drafting.

Provides deterministic template fallback and LLM-powered explanations.
"""
from __future__ import annotations

import logging
from typing import Optional, Tuple

from app.pipeline.types import CheckResult, Decision, DecisionResult
from app.schemas import InvoiceData

logger = logging.getLogger(__name__)


def build_email_draft(data: InvoiceData, decision_result: DecisionResult) -> Optional[str]:
    """Build a deterministic polite vendor email draft.
    
    ONLY generated for HOLD decisions caused by MISSING_CRITICAL or PO_NOT_FOUND.
    Returns None otherwise.
    """
    if decision_result.decision != Decision.HOLD:
        return None

    hold_codes = {r.code for r in decision_result.reasons if r.severity == Decision.HOLD.value}
    if not ("MISSING_CRITICAL" in hold_codes or "PO_NOT_FOUND" in hold_codes):
        return None

    vendor = data.vendor_name or "Valued Vendor"
    inv_ref = f"invoice {data.invoice_number}" if data.invoice_number else "your recent invoice"

    missing_items = []
    if "MISSING_CRITICAL" in hold_codes:
        missing_fields = []
        if not data.invoice_number:
            missing_fields.append("invoice number")
        if not data.invoice_date:
            missing_fields.append("invoice date")
        if data.total is None:
            missing_fields.append("total amount")
        if not data.vendor_name:
            missing_fields.append("vendor name")
        if missing_fields:
            missing_items.append(f"missing invoice detail(s): {', '.join(missing_fields)}")

    if "PO_NOT_FOUND" in hold_codes:
        if data.po_reference:
            missing_items.append(f"valid purchase order reference (PO '{data.po_reference}' could not be located in our system)")
        else:
            missing_items.append("a valid purchase order (PO) reference number")

    subject = f"Action Required: Information Needed for {inv_ref.title()} from {vendor}"
    body = (
        f"Dear Accounts Receivable Team,\n\n"
        f"Thank you for submitting {inv_ref}. During our automated intake verification, "
        f"we placed this invoice on temporary hold because we were unable to process it without the following information:\n\n"
        + "\n".join(f"  • {item}" for item in missing_items) + "\n\n"
        f"Please provide an updated invoice or reply with the required details at your earliest convenience so we may resume processing for payment.\n\n"
        f"Sincerely,\n"
        f"Accounts Payable Department\n"
        f"Globex Manufacturing Corp."
    )

    return f"Subject: {subject}\n\n{body}"


def deterministic_explanation(
    data: InvoiceData,
    decision_result: DecisionResult,
    checks: list[CheckResult],
) -> str:
    """Generate 2-4 plain sentences from reason messages and invoice facts."""
    dec = decision_result.decision.value
    vendor = data.vendor_name or "Unknown Vendor"
    total_str = f"${data.total:,.2f}" if data.total is not None else "unspecified total"
    inv_num = data.invoice_number or "unspecified invoice number"

    if dec == Decision.APPROVE.value:
        po_str = f" under purchase order {data.po_reference}" if data.po_reference else ""
        return (
            f"Invoice {inv_num} from {vendor} for {total_str} has been approved{po_str}. "
            f"All critical fields, vendor status, line item math, and purchase order balances were verified successfully."
        )

    sentences = [
        f"Invoice {inv_num} from {vendor} for {total_str} received decision {dec}."
    ]
    for r in decision_result.reasons[:3]:
        sentences.append(r.message)

    # Note checks not evaluated if any were skipped
    skipped = [c for c in checks if c.status == "skipped"]
    if skipped and len(sentences) < 4:
        names = ", ".join(c.name for c in skipped[:3])
        sentences.append(f"Subsequent checks ({names}) were not evaluated.")

    return " ".join(sentences)


def explain(
    data: InvoiceData,
    decision_result: DecisionResult,
    checks: list[CheckResult],
    use_llm: bool = True,
) -> Tuple[str, str]:
    """Generate explanation text.
    
    Calls LLM if use_llm is True. On any failure, falls back to deterministic_explanation.
    Returns: (explanation_text, source) where source is 'llm' or 'template'.
    """
    if not use_llm:
        return deterministic_explanation(data, decision_result, checks), "template"

    try:
        from app.llm import explain_decision

        skipped_checks = [
            {"name": c.name, "reason": c.message}
            for c in checks
            if c.status == "skipped"
        ]

        facts = {
            "decision": decision_result.decision.value,
            "vendor_name": data.vendor_name,
            "invoice_number": data.invoice_number,
            "invoice_date": data.invoice_date,
            "total": data.total,
            "currency": data.currency,
            "po_reference_on_invoice": data.po_reference,
            "po_id": decision_result.po_id,
            "po_inferred": decision_result.po_inferred,
            "reasons": [r.model_dump() for r in decision_result.reasons],
            "checks_not_evaluated": skipped_checks,
        }
        text = explain_decision(facts)
        if text and len(text.strip()) > 10:
            return text.strip(), "llm"
    except Exception as e:
        logger.warning("LLM explanation failed, falling back to template: %s", e)

    return deterministic_explanation(data, decision_result, checks), "template"
