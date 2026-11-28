"""Constants and thresholds for Phase 3 decision pipeline."""
from __future__ import annotations

# Field validation confidence threshold
CONFIDENCE_THRESHOLD = 0.7

# Amount math tolerance ($0.02)
AMOUNT_MATH_TOLERANCE_CENTS = 2

# PO Variance thresholds
VARIANCE_PASS_THRESHOLD = 0.01      # <= 1% pass
VARIANCE_WARN_THRESHOLD = 0.05      # > 1% and <= 5% warning (REVIEW)
# > 5% reject (REJECT)

# Fuzzy matching thresholds
VENDOR_FUZZY_THRESHOLD = 90.0

# Duplicate check date window (+/- 3 days)
DUPLICATE_DATE_WINDOW_DAYS = 3

# PO Inference scoring
PO_INFERENCE_MIN_SCORE = 0.6
PO_INFERENCE_MARGIN = 0.1
