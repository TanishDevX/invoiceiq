# InvoiceIQ Decision Rules

All decisions are computed deterministically in `backend/app/pipeline/decide.py` and `backend/app/pipeline/checks.py`. The LLM never chooses a decision.

---

## 1. Precedence

`decide()` evaluates all non-skipped `CheckResult` items and selects the highest-severity outcome:

$$\text{REJECT} > \text{HOLD} > \text{REVIEW} > \text{APPROVE}$$

If no check fails or warns, the decision is `APPROVE`. Reasons are sorted by severity descending (`REJECT`, `HOLD`, `REVIEW`), then by check execution order.

---

## 2. Rules & Config Thresholds

All thresholds are defined in `backend/app/config.py` (`Settings`) and re-exported in `backend/app/pipeline/config.py`:

| Stage / Check | Rule / Code | Condition | Threshold (Config) | Outcome |
| :--- | :--- | :--- | :--- | :--- |
| `read_document` | `UNREADABLE_PDF` | No text layer and OCR unavailable or fails | — | `HOLD` |
| `validate_fields` | `MISSING_CRITICAL` | Any of `vendor_name`, `invoice_number`, `invoice_date`, `total` is missing | — | `HOLD` (skips remaining checks) |
| `validate_fields` | `LOW_CONFIDENCE` | Any critical field confidence `< CONFIDENCE_THRESHOLD` | `0.7` | `REVIEW` |
| `check_vendor` | `VENDOR_UNKNOWN` | No exact, alias, or fuzzy match `>= VENDOR_FUZZY_THRESHOLD` | `90.0` (RapidFuzz) | `REJECT` |
| `check_vendor` | `VENDOR_BLOCKED` | Matched vendor has `status == "blocked"` | — | `REJECT` |
| `check_vendor` | `VENDOR_FUZZY` | Matched via fuzzy similarity (`>= 90.0`), not exact/alias | `90.0` | `REVIEW` |
| `check_duplicate` | `DUPLICATE` | Same `file_hash`, or same `vendor_id` + `invoice_number_norm`, or same `vendor_id` + `total` within `DUPLICATE_DATE_WINDOW_DAYS` | `3` days | `REJECT` |
| `match_po` | `PO_NOT_FOUND` | Explicit `po_reference` not found, or no `po_reference` and inference fails | `PO_INFERENCE_MIN_SCORE=0.6`, `PO_INFERENCE_MARGIN=0.1` | `HOLD` |
| `match_po` | `PO_CLOSED` | Matched PO has `status == "closed"` | — | `REJECT` |
| `match_po` | `PO_VENDOR_MISMATCH` | Matched PO belongs to a different `vendor_id` | — | `REJECT` |
| `match_po` | `PO_INFERRED` | No `po_reference` printed; inferred from open POs for vendor (`score >= 0.6` and margin `>= 0.1` over runner-up) | `0.6` / `0.1` | `REVIEW` |
| `check_amounts` | `CURRENCY_MISMATCH` | Invoice currency differs from PO/vendor currency (USD) | — | `REJECT` |
| `check_amounts` | `AMOUNT_MATH_MISMATCH` | Line items sum + tax differs from `total` by more than tolerance | `AMOUNT_MATH_TOLERANCE_CENTS=2` ($0.02) | `REJECT` |
| `check_amounts` | `PO_EXCEEDED` | `(prior_approved_total + invoice_total) > po_amount * (1 + VARIANCE_WARN_THRESHOLD)` | `VARIANCE_WARN_THRESHOLD=0.05` (5%) | `REJECT` |
| `check_amounts` | `PO_VARIANCE_WARN` | Variance over PO remaining balance is `> VARIANCE_PASS_THRESHOLD` and `<= VARIANCE_WARN_THRESHOLD` | `0.01` (1%) to `0.05` (5%) | `REVIEW` |

---

## 3. Worked Examples (One Per Label)

- **`APPROVE` — `01_inv_northwind_clean.pdf`**: Northwind Supplies (`V-1001`), `INV-2026-0412`, `PO-2026-1001`, total `$4,250.00`. All critical fields present with high confidence, vendor approved, not a duplicate, PO open and matches vendor, math exact, variance 0%.
- **`REVIEW` — `02_inv_brightline_variance.pdf`**: Brightline Logistics (`PO-2026-1002` = `$8,750.00`), invoice total `$8,962.50` (+2.43%). Within `VARIANCE_WARN_THRESHOLD` (5%) but above `VARIANCE_PASS_THRESHOLD` (1%), so `PO_VARIANCE_WARN` fires -> `REVIEW` (`PENDING_REVIEW`).
- **`HOLD` — `08_inv_apex_missing_fields.pdf`**: Apex Office Solutions. Invoice number and invoice date are absent. `validate_fields` fires `MISSING_CRITICAL` -> `HOLD` (`ON_HOLD`), skips checks 4–7, and generates a vendor email draft.
- **`REJECT` — `07_inv_northwind_duplicate.pdf`**: Processed after `01_inv_northwind_clean.pdf`. Formatted as `INV2026-0412`, which normalizes to `INV-2026-0412` (same vendor `V-1001`). `check_duplicate` fires `DUPLICATE` -> `REJECT` (`REJECTED`).

---

## 4. All 10 Samples: Expected Decision & Rule Fired

| # | Sample File | Expected Decision | Primary Rule / Reason |
| :--- | :--- | :--- | :--- |
| 01 | `01_inv_northwind_clean.pdf` | `APPROVE` | All checks pass; establishes duplicate baseline for 07. |
| 02 | `02_inv_brightline_variance.pdf` | `REVIEW` | `PO_VARIANCE_WARN`: `$8,962.50` vs `$8,750.00` PO (+2.43%, within 1%–5% band). |
| 03 | `03_inv_meridian_split_1.pdf` | `APPROVE` | All checks pass (`$20,000` of `$50,000` PO). |
| 04 | `04_inv_meridian_split_2.pdf` | `APPROVE` | All checks pass (`$20,000`; cumulative `$40,000` of `$50,000` PO). |
| 05 | `05_inv_meridian_split_3.pdf` | `REJECT` | `PO_EXCEEDED`: `$15,000` brings cumulative total to `$55,000` (>5% over `$50,000` PO). |
| 06 | `06_inv_orion_scanned.pdf` | `REVIEW` | `PO_INFERRED`: Scanned PDF with no PO reference; inferred `PO-2026-1006` (or `HOLD` if OCR unavailable). |
| 07 | `07_inv_northwind_duplicate.pdf` | `REJECT` | `DUPLICATE`: Normalized invoice number matches `01` (`INV-2026-0412`). |
| 08 | `08_inv_apex_missing_fields.pdf` | `HOLD` | `MISSING_CRITICAL`: Invoice number and invoice date absent. |
| 09 | `09_inv_zenith_unknown_vendor.pdf` | `REJECT` | `VENDOR_UNKNOWN` (Zenith Ventures LLC not in `vendors`) + `PO_VENDOR_MISMATCH`. |
| 10 | `10_inv_vertex_tax_embedded.pdf` | `APPROVE` | All checks pass (`$18,000` tax-inclusive total matches `PO-2026-1005`). |
