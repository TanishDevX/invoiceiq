"""Decision engine for InvoiceIQ.

Evaluates business checks and synthesises a final DecisionResult.
Deterministic rules decide; LLM does not participate here.
"""
from __future__ import annotations

from typing import Optional, Tuple
from sqlalchemy.orm import Session

from app.pipeline.checks import (
    check_amounts,
    check_duplicate,
    check_vendor,
    match_po,
    validate_fields,
)
from app.pipeline.types import CheckResult, Decision, DecisionResult, ReasonItem
from app.schemas import InvoiceData


def decide(checks: list[CheckResult], critical_missing: bool) -> DecisionResult:
    """Pure decision function: the most severe outcome wins.
    
    Severity order: REJECT > HOLD > REVIEW > APPROVE.
    Reasons sorted by severity (highest first) then order of checks.
    """
    highest_decision = Decision.APPROVE
    reasons: list[ReasonItem] = []
    triggered_by: list[str] = []

    for c in checks:
        if c.status != "pass" and c.outcome:
            if c.outcome > highest_decision:
                highest_decision = c.outcome
            if c.code:
                reasons.append(
                    ReasonItem(
                        code=c.code,
                        message=c.message,
                        severity=c.outcome.value,
                    )
                )
                triggered_by.append(c.name)

    # Sort reasons by severity descending (REJECT, HOLD, REVIEW)
    severity_rank = {
        Decision.REJECT.value: 4,
        Decision.HOLD.value: 3,
        Decision.REVIEW.value: 2,
        Decision.APPROVE.value: 1,
    }
    reasons.sort(key=lambda r: severity_rank.get(r.severity, 0), reverse=True)

    return DecisionResult(
        decision=highest_decision,
        reasons=reasons,
        triggered_by=triggered_by,
        po_id=None,
        po_inferred=False,
    )


def evaluate(
    session: Session,
    data: InvoiceData,
    invoice_id: Optional[str] = None,
) -> Tuple[list[CheckResult], DecisionResult]:
    """Evaluate an invoice across all deterministic business checks.
    
    Runs validate_fields first. If critical fields are missing, subsequent checks
    are marked skipped and execution proceeds straight to decide.
    Otherwise, runs vendor, duplicate, po, and amount checks in order.
    """
    all_checks: list[CheckResult] = []

    # 1. Field validation
    vf_res = validate_fields(data)
    all_checks.append(vf_res)

    if vf_res.status == "failed" and vf_res.outcome == Decision.HOLD:
        # Critical fields missing: skip remaining checks
        skipped_names = ["check_vendor", "check_duplicate", "match_po", "amount_math", "currency", "po_variance"]
        for sname in skipped_names:
            all_checks.append(
                CheckResult(
                    name=sname,
                    status="skipped",
                    outcome=None,
                    code=None,
                    message="Skipped because critical fields are missing.",
                    details={},
                )
            )
        dec_res = decide(all_checks, critical_missing=True)
        return all_checks, dec_res

    # 2. Vendor check
    vendor_res, matched_vendor = check_vendor(session, data)
    all_checks.append(vendor_res)

    # 3. Duplicate check (exclude current invoice if provided)
    dup_res = check_duplicate(session, data, matched_vendor, exclude_invoice_id=invoice_id)
    all_checks.append(dup_res)

    # 4. Purchase order matching / inference
    po_res, matched_po, po_inferred = match_po(session, data, matched_vendor)
    all_checks.append(po_res)

    # 5. Amount checks (math, currency, variance)
    is_duplicate = (dup_res.status == "failed" and dup_res.code == "DUPLICATE")
    amount_results = check_amounts(
        session=session,
        data=data,
        po=matched_po,
        vendor=matched_vendor,
        current_invoice_id=invoice_id,
        duplicate_failed=is_duplicate,
    )
    all_checks.extend(amount_results)

    # Decide
    dec_res = decide(all_checks, critical_missing=False)
    if matched_po:
        dec_res.po_id = matched_po.po_number
    dec_res.po_inferred = po_inferred

    return all_checks, dec_res
