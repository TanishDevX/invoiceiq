"""Deterministic checks for invoice verification.

One function per business concern, each returning CheckResult (or tuple when returning entity).
Uses thresholds from app.pipeline.config and types from app.pipeline.types.
"""
from __future__ import annotations

import logging
from datetime import timedelta
from decimal import Decimal
from typing import Optional, Tuple

from rapidfuzz import fuzz
from sqlalchemy.orm import Session

from app.models import Invoice, POLine, PurchaseOrder, Vendor
from app.pipeline.config import (
    AMOUNT_MATH_TOLERANCE_CENTS,
    CONFIDENCE_THRESHOLD,
    DUPLICATE_DATE_WINDOW_DAYS,
    PO_INFERENCE_MARGIN,
    PO_INFERENCE_MIN_SCORE,
    VARIANCE_PASS_THRESHOLD,
    VARIANCE_WARN_THRESHOLD,
    VENDOR_FUZZY_THRESHOLD,
)
from app.pipeline.normalize import (
    normalize_invoice_number,
    normalize_vendor_name,
    parse_date,
    to_cents,
)
from app.pipeline.types import CheckResult, Decision
from app.schemas import InvoiceData

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Check a: validate_fields
# ---------------------------------------------------------------------------

def validate_fields(data: InvoiceData) -> CheckResult:
    """Check critical fields (vendor_name, invoice_number, invoice_date, total).
    
    Missing any -> failed, outcome HOLD, code MISSING_CRITICAL, details.missing=[...].
    Any critical-field confidence < 0.7 -> warning, outcome REVIEW, code LOW_CONFIDENCE.
    """
    missing = []
    if not data.vendor_name:
        missing.append("vendor_name")
    if not data.invoice_number:
        missing.append("invoice_number")
    if not data.invoice_date:
        missing.append("invoice_date")
    if data.total is None:
        missing.append("total")

    if missing:
        return CheckResult(
            name="validate_fields",
            status="failed",
            outcome=Decision.HOLD,
            code="MISSING_CRITICAL",
            message=f"Missing critical invoice field(s): {', '.join(missing)}.",
            details={"missing": missing},
        )

    # Check confidences
    low_conf = []
    conf = data.confidence
    if conf.vendor_name < CONFIDENCE_THRESHOLD:
        low_conf.append("vendor_name")
    if conf.invoice_number < CONFIDENCE_THRESHOLD:
        low_conf.append("invoice_number")
    if conf.invoice_date < CONFIDENCE_THRESHOLD:
        low_conf.append("invoice_date")
    if conf.total < CONFIDENCE_THRESHOLD:
        low_conf.append("total")

    if low_conf:
        return CheckResult(
            name="validate_fields",
            status="warning",
            outcome=Decision.REVIEW,
            code="LOW_CONFIDENCE",
            message=f"Low confidence ({', '.join(low_conf)}) on critical fields.",
            details={
                "low_confidence_fields": low_conf,
                "confidence": conf.model_dump(),
            },
        )

    return CheckResult(
        name="validate_fields",
        status="pass",
        outcome=None,
        code=None,
        message="All critical fields present with sufficient confidence.",
        details={},
    )


# ---------------------------------------------------------------------------
# Check b: check_vendor
# ---------------------------------------------------------------------------

def check_vendor(session: Session, data: InvoiceData) -> Tuple[CheckResult, Optional[Vendor]]:
    """Match vendor against DB vendors table.
    
    Exact normalized match first, then rapidfuzz token_set_ratio >= 90.
    No match -> failed, REJECT, VENDOR_UNKNOWN.
    Vendor blocked -> failed, REJECT, VENDOR_BLOCKED.
    """
    if not data.vendor_name:
        return CheckResult(
            name="check_vendor",
            status="skipped",
            outcome=None,
            code=None,
            message="Skipped: vendor name is missing.",
            details={},
        ), None

    norm_input = normalize_vendor_name(data.vendor_name)
    all_vendors = session.query(Vendor).all()

    matched_vendor: Optional[Vendor] = None
    match_type = "none"
    match_score = 0.0

    # 1. Exact normalized match against name or aliases
    for v in all_vendors:
        candidate_names = [v.name]
        if v.aliases:
            candidate_names.extend(v.aliases.split("|"))
        for cname in candidate_names:
            if normalize_vendor_name(cname) == norm_input:
                matched_vendor = v
                match_type = "exact_normalized"
                match_score = 100.0
                break
        if matched_vendor:
            break

    # 2. Fuzzy match token_set_ratio >= 90
    if not matched_vendor:
        best_score = 0.0
        best_vendor = None
        for v in all_vendors:
            candidate_names = [v.name]
            if v.aliases:
                candidate_names.extend(v.aliases.split("|"))
            for cname in candidate_names:
                score = fuzz.token_set_ratio(norm_input, normalize_vendor_name(cname))
                if score > best_score:
                    best_score = score
                    best_vendor = v

        if best_score >= VENDOR_FUZZY_THRESHOLD:
            matched_vendor = best_vendor
            match_type = "fuzzy"
            match_score = best_score

    if not matched_vendor:
        return CheckResult(
            name="check_vendor",
            status="failed",
            outcome=Decision.REJECT,
            code="VENDOR_UNKNOWN",
            message=f"Vendor '{data.vendor_name}' not found in approved vendor master.",
            details={"vendor_name": data.vendor_name, "best_score": match_score},
        ), None

    if matched_vendor.status == "blocked":
        return CheckResult(
            name="check_vendor",
            status="failed",
            outcome=Decision.REJECT,
            code="VENDOR_BLOCKED",
            message=f"Vendor '{matched_vendor.name}' ({matched_vendor.id}) is blocked from invoicing.",
            details={"vendor_id": matched_vendor.id, "vendor_name": matched_vendor.name},
        ), matched_vendor

    return CheckResult(
        name="check_vendor",
        status="pass",
        outcome=None,
        code=None,
        message=f"Vendor matched: {matched_vendor.name} ({matched_vendor.id}).",
        details={
            "vendor_id": matched_vendor.id,
            "vendor_name": matched_vendor.name,
            "match_type": match_type,
            "match_score": match_score,
        },
    ), matched_vendor


# ---------------------------------------------------------------------------
# Check c: check_duplicate
# ---------------------------------------------------------------------------

def check_duplicate(
    session: Session,
    data: InvoiceData,
    vendor: Optional[Vendor],
    exclude_invoice_id: Optional[str] = None,
) -> CheckResult:
    """Compare to PRIOR invoices in DB (same vendor_id) that already have a decision.
    
    Rule 1: Same normalized invoice number -> failed, REJECT, DUPLICATE.
    Rule 2: Different number, but SAME total (cents) AND invoice_date within +/-3 days
            AND same PO ref (if both have one) -> failed, REJECT, DUPLICATE.
    Ignore prior records whose own reason code is DUPLICATE.
    Skip if vendor is None or invoice number missing.
    """
    if vendor is None or not data.invoice_number:
        return CheckResult(
            name="check_duplicate",
            status="skipped",
            outcome=None,
            code=None,
            message="Skipped: vendor unknown or invoice number missing.",
            details={},
        )

    norm_number = normalize_invoice_number(data.invoice_number)
    current_cents = to_cents(data.total)
    current_date = parse_date(data.invoice_date)
    current_po = data.po_reference.strip().upper() if data.po_reference else None

    # Query prior decided invoices for this vendor
    query = (
        session.query(Invoice)
        .filter(Invoice.vendor_id == vendor.id)
        .filter(Invoice.decision.isnot(None))
    )
    if exclude_invoice_id:
        query = query.filter(Invoice.id != exclude_invoice_id)

    prior_invoices = query.all()

    for prior in prior_invoices:
        # Check if prior was itself rejected for DUPLICATE; if so, ignore it
        if prior.checks and isinstance(prior.checks, list):
            was_dup = any(
                c.get("code") == "DUPLICATE"
                for c in prior.checks
                if isinstance(c, dict)
            )
            if was_dup:
                continue

        # Prior invoice attributes
        prior_norm_num = prior.invoice_number_norm or normalize_invoice_number(prior.invoice_number)
        prior_cents = to_cents(prior.total)
        prior_date = parse_date(prior.invoice_date)
        prior_po = prior.po_number.strip().upper() if prior.po_number else None

        # Rule 1: exact normalized number match
        if prior_norm_num and norm_number and prior_norm_num == norm_number:
            return CheckResult(
                name="check_duplicate",
                status="failed",
                outcome=Decision.REJECT,
                code="DUPLICATE",
                message=f"Duplicate invoice: matches invoice {prior.invoice_number} (ID: {prior.id}) by normalized number.",
                details={
                    "rule": "normalized_number_match",
                    "original_invoice_id": str(prior.id),
                    "original_invoice_number": prior.invoice_number,
                    "original_invoice_date": str(prior.invoice_date),
                },
            )

        # Rule 2: same cents + +/- 3 days date + same PO (if both have one)
        if prior_cents == current_cents and prior_date and current_date:
            date_diff = abs((prior_date - current_date).days)
            if date_diff <= DUPLICATE_DATE_WINDOW_DAYS:
                po_matches = True
                if current_po and prior_po:
                    po_matches = (current_po == prior_po)
                if po_matches:
                    return CheckResult(
                        name="check_duplicate",
                        status="failed",
                        outcome=Decision.REJECT,
                        code="DUPLICATE",
                        message=(
                            f"Duplicate invoice: matches invoice {prior.invoice_number} (ID: {prior.id}) "
                            f"with identical amount (${(current_cents/100):.2f}) and date within {date_diff} day(s)."
                        ),
                        details={
                            "rule": "fuzzy_amount_date_match",
                            "original_invoice_id": str(prior.id),
                            "original_invoice_number": prior.invoice_number,
                            "original_invoice_date": str(prior.invoice_date),
                            "date_difference_days": date_diff,
                        },
                    )

    return CheckResult(
        name="check_duplicate",
        status="pass",
        outcome=None,
        code=None,
        message="No duplicate invoice found.",
        details={},
    )


# ---------------------------------------------------------------------------
# Check d: match_po
# ---------------------------------------------------------------------------

def match_po(
    session: Session,
    data: InvoiceData,
    vendor: Optional[Vendor],
) -> Tuple[CheckResult, Optional[PurchaseOrder], bool]:
    """Match or infer purchase order.
    
    Explicit PO reference:
      - Look up po_number. Not found -> HOLD PO_NOT_FOUND.
      - Found but po.vendor_id != vendor.id -> REJECT PO_VENDOR_MISMATCH.
      - Found with status closed -> REVIEW PO_CLOSED.
      - Else -> pass.
    
    No reference:
      - Infer among OPEN POs of the matched vendor.
      - Score = 0.6 * amount_closeness + 0.4 * line_description_similarity.
      - Pick best if score >= 0.6 and beats runner-up by >= 0.1.
      - Inferred -> warning, REVIEW, PO_INFERRED.
      - No candidate -> HOLD PO_NOT_FOUND.
      - Vendor unknown -> skipped.
    """
    if vendor is None:
        return CheckResult(
            name="match_po",
            status="skipped",
            outcome=None,
            code=None,
            message="Skipped: vendor is unknown.",
            details={},
        ), None, False

    # 1. Explicit reference
    if data.po_reference:
        ref_norm = data.po_reference.strip()
        po = session.get(PurchaseOrder, ref_norm)
        if not po:
            # Case-insensitive lookup fallback
            po = (
                session.query(PurchaseOrder)
                .filter(PurchaseOrder.po_number.ilike(ref_norm))
                .first()
            )

        if not po:
            return CheckResult(
                name="match_po",
                status="failed",
                outcome=Decision.HOLD,
                code="PO_NOT_FOUND",
                message=f"Purchase order '{data.po_reference}' not found in database.",
                details={"po_reference": data.po_reference},
            ), None, False

        # Vendor mismatch check
        if po.vendor_id != vendor.id:
            owning_vendor = session.get(Vendor, po.vendor_id)
            owning_name = owning_vendor.name if owning_vendor else po.vendor_id
            return CheckResult(
                name="match_po",
                status="failed",
                outcome=Decision.REJECT,
                code="PO_VENDOR_MISMATCH",
                message=(
                    f"Purchase order '{po.po_number}' belongs to vendor '{owning_name}' "
                    f"({po.vendor_id}), not '{vendor.name}' ({vendor.id})."
                ),
                details={
                    "po_number": po.po_number,
                    "po_vendor_id": po.vendor_id,
                    "po_vendor_name": owning_name,
                    "invoice_vendor_id": vendor.id,
                },
            ), po, False

        if po.status.lower() == "closed":
            return CheckResult(
                name="match_po",
                status="warning",
                outcome=Decision.REVIEW,
                code="PO_CLOSED",
                message=f"Purchase order '{po.po_number}' is marked as closed.",
                details={"po_number": po.po_number, "status": po.status},
            ), po, False

        return CheckResult(
            name="match_po",
            status="pass",
            outcome=None,
            code=None,
            message=f"Matched purchase order '{po.po_number}'.",
            details={"po_number": po.po_number, "status": po.status},
        ), po, False

    # 2. No reference: inference among open POs of the matched vendor
    open_pos = (
        session.query(PurchaseOrder)
        .filter(PurchaseOrder.vendor_id == vendor.id)
        .filter(PurchaseOrder.status.ilike("open"))
        .all()
    )

    if not open_pos:
        return CheckResult(
            name="match_po",
            status="failed",
            outcome=Decision.HOLD,
            code="PO_NOT_FOUND",
            message="No purchase order reference provided and vendor has no open POs.",
            details={"reason": "no_open_pos"},
        ), None, False

    inv_total = float(data.total) if data.total is not None else 0.0
    inv_line_descs = [
        li.description.strip().lower()
        for li in data.line_items
        if li.description and li.description.strip()
    ]

    candidates = []
    for candidate_po in open_pos:
        po_tot = float(candidate_po.amount) if candidate_po.amount is not None else 1.0
        # Amount closeness: 1 - abs(total - po_total)/po_total, clamped to [0, 1]
        diff_ratio = abs(inv_total - po_tot) / max(po_tot, 1.0)
        amount_closeness = max(0.0, min(1.0, 1.0 - diff_ratio))

        # Description similarity
        po_lines = candidate_po.lines
        po_line_descs = [
            pl.description.strip().lower()
            for pl in po_lines
            if pl.description and pl.description.strip()
        ]

        if inv_line_descs and po_line_descs:
            sims = []
            for idesc in inv_line_descs:
                best_sim = max(fuzz.token_set_ratio(idesc, pdesc) for pdesc in po_line_descs)
                sims.append(best_sim / 100.0)
            desc_sim = sum(sims) / len(sims)
        else:
            desc_sim = 0.5  # Neutral fallback if descriptions absent

        total_score = 0.6 * amount_closeness + 0.4 * desc_sim
        candidates.append((total_score, candidate_po, amount_closeness, desc_sim))

    # Sort descending by score
    candidates.sort(key=lambda x: x[0], reverse=True)
    best_score, best_po, best_ac, best_ds = candidates[0]
    runner_up_score = candidates[1][0] if len(candidates) > 1 else 0.0

    if best_score >= PO_INFERENCE_MIN_SCORE and (best_score - runner_up_score) >= PO_INFERENCE_MARGIN:
        return CheckResult(
            name="match_po",
            status="warning",
            outcome=Decision.REVIEW,
            code="PO_INFERRED",
            message=(
                f"No PO reference on document; inferred '{best_po.po_number}' "
                f"with match score {best_score:.2f}."
            ),
            details={
                "po_number": best_po.po_number,
                "score": round(best_score, 4),
                "runner_up_score": round(runner_up_score, 4),
                "amount_closeness": round(best_ac, 4),
                "description_similarity": round(best_ds, 4),
                "reason": "inferred_by_amount_and_items",
            },
        ), best_po, True

    return CheckResult(
        name="match_po",
        status="failed",
        outcome=Decision.HOLD,
        code="PO_NOT_FOUND",
        message="No PO reference printed and unable to unambiguously infer open PO.",
        details={
            "best_score": round(best_score, 4),
            "runner_up_score": round(runner_up_score, 4),
            "reason": "ambiguous_or_low_score",
        },
    ), None, False


# ---------------------------------------------------------------------------
# Check e: check_amounts
# ---------------------------------------------------------------------------

def check_amounts(
    session: Session,
    data: InvoiceData,
    po: Optional[PurchaseOrder],
    vendor: Optional[Vendor],
    current_invoice_id: Optional[str] = None,
    duplicate_failed: bool = False,
) -> list[CheckResult]:
    """Check line item math, currency match, and PO variance.
    
    Returns 3 CheckResults: amount_math, currency, po_variance.
    If duplicate_failed is True, po_variance is skipped so duplicates do not consume PO balance.
    """
    results = []

    # 1. Line Math
    # sum(line amounts) + tax vs total, tolerance 0.02 (2 cents)
    line_sum_cents = sum(to_cents(li.amount) for li in data.line_items if li.amount is not None)
    tax_cents = to_cents(data.tax_amount)
    total_cents = to_cents(data.total)

    # If tax is embedded/inclusive, line sum should match total directly
    if data.tax_inclusive:
        expected_total_cents = line_sum_cents
    else:
        expected_total_cents = line_sum_cents + tax_cents

    # If line items were empty, compare subtotal + tax
    if not data.line_items and data.subtotal is not None:
        subtotal_cents = to_cents(data.subtotal)
        expected_total_cents = subtotal_cents + tax_cents

    diff_cents = abs(expected_total_cents - total_cents)
    # If there are lines (or subtotal), check tolerance
    if (data.line_items or data.subtotal is not None) and diff_cents > AMOUNT_MATH_TOLERANCE_CENTS:
        results.append(
            CheckResult(
                name="amount_math",
                status="warning",
                outcome=Decision.REVIEW,
                code="AMOUNT_MISMATCH",
                message=(
                    f"Line items sum plus tax (${expected_total_cents/100:.2f}) "
                    f"does not match invoice total (${total_cents/100:.2f})."
                ),
                details={
                    "calculated_cents": expected_total_cents,
                    "total_cents": total_cents,
                    "difference_cents": diff_cents,
                    "line_sum_cents": line_sum_cents,
                    "tax_cents": tax_cents,
                    "tax_inclusive": bool(data.tax_inclusive),
                },
            )
        )
    else:
        results.append(
            CheckResult(
                name="amount_math",
                status="pass",
                outcome=None,
                code=None,
                message="Line items sum and tax reconcile with total.",
                details={
                    "total_cents": total_cents,
                    "calculated_cents": expected_total_cents,
                },
            )
        )

    # 2. Currency
    if po and data.currency and po.currency:
        if data.currency.strip().upper() != po.currency.strip().upper():
            results.append(
                CheckResult(
                    name="currency",
                    status="warning",
                    outcome=Decision.REVIEW,
                    code="CURRENCY_MISMATCH",
                    message=f"Invoice currency ({data.currency}) does not match PO currency ({po.currency}).",
                    details={
                        "invoice_currency": data.currency,
                        "po_currency": po.currency,
                    },
                )
            )
        else:
            results.append(
                CheckResult(
                    name="currency",
                    status="pass",
                    outcome=None,
                    code=None,
                    message=f"Currency matches PO ({po.currency}).",
                    details={"currency": po.currency},
                )
            )
    else:
        results.append(
            CheckResult(
                name="currency",
                status="skipped" if not po else "pass",
                outcome=None,
                code=None,
                message="Currency check skipped (no PO or currency unspecified)." if not po else "Currency accepted.",
                details={},
            )
        )

    # 3. PO Variance
    if duplicate_failed:
        results.append(
            CheckResult(
                name="po_variance",
                status="skipped",
                outcome=None,
                code=None,
                message="Not evaluated: invoice is a duplicate.",
                details={"reason": "duplicate_invoice"},
            )
        )
    elif not po:
        results.append(
            CheckResult(
                name="po_variance",
                status="skipped",
                outcome=None,
                code=None,
                message="Variance check skipped: no purchase order matched.",
                details={},
            )
        )
    else:
        # approved_to_date: sum of prior invoices on this PO where final_status == 'APPROVED' (or decision == 'APPROVE')
        prior_q = (
            session.query(Invoice)
            .filter(Invoice.po_number == po.po_number)
            .filter(
                (Invoice.final_status == "APPROVED") |
                ((Invoice.final_status.is_(None)) & (Invoice.decision == "APPROVE"))
            )
        )
        if current_invoice_id:
            prior_q = prior_q.filter(Invoice.id != current_invoice_id)

        prior_approved = prior_q.all()
        approved_cents = sum(to_cents(inv.total) for inv in prior_approved)

        po_total_cents = to_cents(po.amount)
        cumulative_cents = approved_cents + total_cents

        if po_total_cents > 0:
            variance = (cumulative_cents - po_total_cents) / po_total_cents
        else:
            variance = 0.0

        variance_pct = round(variance * 100.0, 2)
        details = {
            "po_number": po.po_number,
            "approved_to_date": float(approved_cents / 100),
            "this_invoice": float(total_cents / 100),
            "cumulative_total": float(cumulative_cents / 100),
            "po_total": float(po_total_cents / 100),
            "variance_pct": variance_pct,
        }

        if variance <= VARIANCE_PASS_THRESHOLD:
            results.append(
                CheckResult(
                    name="po_variance",
                    status="pass",
                    outcome=None,
                    code=None,
                    message=f"PO cumulative total within tolerance ({variance_pct}% variance).",
                    details=details,
                )
            )
        elif variance <= VARIANCE_WARN_THRESHOLD:
            results.append(
                CheckResult(
                    name="po_variance",
                    status="warning",
                    outcome=Decision.REVIEW,
                    code="VARIANCE_WARN",
                    message=f"Invoice exceeds PO amount by {variance_pct}% (within review threshold).",
                    details=details,
                )
            )
        else:
            results.append(
                CheckResult(
                    name="po_variance",
                    status="failed",
                    outcome=Decision.REJECT,
                    code="VARIANCE_EXCEEDED",
                    message=f"Cumulative invoice total exceeds PO '{po.po_number}' by {variance_pct}%.",
                    details=details,
                )
            )

    return results
