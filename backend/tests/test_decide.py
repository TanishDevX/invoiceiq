"""Tests for decision engine and severity precedence."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.pipeline.decide import decide
from app.pipeline.types import CheckResult, Decision


def test_decide_all_pass():
    checks = [
        CheckResult(name="check1", status="pass", outcome=None, code=None, message="Passed"),
        CheckResult(name="check2", status="pass", outcome=None, code=None, message="Passed"),
    ]
    res = decide(checks, critical_missing=False)
    assert res.decision == Decision.APPROVE
    assert len(res.reasons) == 0


def test_decide_severity_precedence():
    # REVIEW + REJECT -> REJECT
    checks = [
        CheckResult(name="c1", status="warning", outcome=Decision.REVIEW, code="C1", message="Review msg"),
        CheckResult(name="c2", status="failed", outcome=Decision.REJECT, code="C2", message="Reject msg"),
    ]
    res = decide(checks, critical_missing=False)
    assert res.decision == Decision.REJECT
    assert res.reasons[0].code == "C2"  # REJECT sorted first

    # HOLD + REVIEW -> HOLD
    checks = [
        CheckResult(name="c1", status="warning", outcome=Decision.REVIEW, code="C1", message="Review msg"),
        CheckResult(name="c2", status="failed", outcome=Decision.HOLD, code="C2", message="Hold msg"),
    ]
    res = decide(checks, critical_missing=False)
    assert res.decision == Decision.HOLD

    # HOLD + REJECT -> REJECT
    checks = [
        CheckResult(name="c1", status="failed", outcome=Decision.HOLD, code="C1", message="Hold msg"),
        CheckResult(name="c2", status="failed", outcome=Decision.REJECT, code="C2", message="Reject msg"),
    ]
    res = decide(checks, critical_missing=False)
    assert res.decision == Decision.REJECT


def test_decide_empty_checks():
    res = decide([], critical_missing=False)
    assert res.decision == Decision.APPROVE
