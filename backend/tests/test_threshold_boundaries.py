"""Boundary unit tests for centralized business thresholds."""
from __future__ import annotations

from app.config import settings
from app.pipeline.config import (
    AMOUNT_MATH_TOLERANCE_CENTS,
    CONFIDENCE_THRESHOLD,
    VARIANCE_PASS_THRESHOLD,
    VARIANCE_WARN_THRESHOLD,
)


def test_centralized_thresholds_match_defaults():
    assert CONFIDENCE_THRESHOLD == settings.CONFIDENCE_THRESHOLD == 0.7
    assert AMOUNT_MATH_TOLERANCE_CENTS == settings.AMOUNT_MATH_TOLERANCE_CENTS == 2
    assert VARIANCE_PASS_THRESHOLD == settings.VARIANCE_PASS_THRESHOLD == 0.01
    assert VARIANCE_WARN_THRESHOLD == settings.VARIANCE_WARN_THRESHOLD == 0.05


def test_variance_boundaries():
    # Exactly 1% is within pass threshold
    assert 0.01 <= VARIANCE_PASS_THRESHOLD
    # Exactly 5% is within warn (REVIEW) threshold
    assert 0.05 <= VARIANCE_WARN_THRESHOLD
    # Above 5% exceeds warn threshold
    assert 0.0501 > VARIANCE_WARN_THRESHOLD


def test_two_cent_tolerance_boundary():
    diff_cents = round(abs(100.02 - 100.00) * 100)
    assert diff_cents <= AMOUNT_MATH_TOLERANCE_CENTS
    diff_over = round(abs(100.03 - 100.00) * 100)
    assert diff_over > AMOUNT_MATH_TOLERANCE_CENTS


def test_confidence_floor_boundary():
    assert 0.7 >= CONFIDENCE_THRESHOLD
    assert 0.69 < CONFIDENCE_THRESHOLD
