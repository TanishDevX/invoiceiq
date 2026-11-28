"""Tests for explanation and email draft generation."""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.pipeline.explain import build_email_draft, explain
from app.pipeline.types import CheckResult, Decision, DecisionResult, ReasonItem
from app.schemas import InvoiceData


def test_build_email_draft_only_for_hold():
    data = InvoiceData(vendor_name="Northwind", invoice_number="INV-1")
    # Non-HOLD decision -> None
    res_review = DecisionResult(
        decision=Decision.REVIEW,
        reasons=[ReasonItem(code="LOW_CONFIDENCE", message="Low confidence", severity="REVIEW")],
    )
    assert build_email_draft(data, res_review) is None

    # HOLD for MISSING_CRITICAL -> email draft
    res_hold = DecisionResult(
        decision=Decision.HOLD,
        reasons=[ReasonItem(code="MISSING_CRITICAL", message="Missing date", severity="HOLD")],
    )
    draft = build_email_draft(data, res_hold)
    assert draft is not None
    assert "Subject: Action Required" in draft
    assert "missing invoice detail" in draft

    # HOLD for PO_NOT_FOUND -> email draft
    res_hold_po = DecisionResult(
        decision=Decision.HOLD,
        reasons=[ReasonItem(code="PO_NOT_FOUND", message="PO not found", severity="HOLD")],
    )
    draft_po = build_email_draft(data, res_hold_po)
    assert draft_po is not None
    assert "purchase order" in draft_po


def test_explain_fallback_on_llm_exception():
    data = InvoiceData(vendor_name="Apex", invoice_number="AP-1", total=200.0)
    dec_res = DecisionResult(
        decision=Decision.HOLD,
        reasons=[ReasonItem(code="MISSING_CRITICAL", message="Missing date", severity="HOLD")],
    )
    checks = []

    # Mock llm.explain_decision to raise exception
    with patch("app.llm.explain_decision", side_effect=RuntimeError("Groq offline")):
        text, source = explain(data, dec_res, checks, use_llm=True)

    assert source == "template"
    assert "Invoice AP-1 from Apex" in text
    assert "Missing date" in text
