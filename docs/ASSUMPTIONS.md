# InvoiceIQ – Design Assumptions

## A1. PO Amounts Are Gross (Tax-Inclusive) Authorised Amounts
- **Why**: Purchase order amounts in `backend/data/purchase_orders.csv` represent the total authorised spend inclusive of any applicable taxes, so no tax adjustment is performed on the PO side when comparing against `invoice.total`.
- **Impact if wrong**: If a real ERP stores net-of-tax PO amounts, tax-bearing invoices will falsely trigger `PO_VARIANCE_WARN` or `PO_EXCEEDED`.

## A2. Only APPROVED Invoices Consume PO Balance
- **Why**: The running PO balance is calculated from invoices whose `final_status == "APPROVED"` (`backend/app/pipeline/checks.py`). Invoices in `PENDING_REVIEW`, `ON_HOLD`, or `REJECTED` do not reduce available balance.
- **Impact if wrong**: Two concurrent or queued `PENDING_REVIEW` invoices against the same PO could both look within budget until a human approves the first one (mitigated at review time by the `409 Conflict` balance check in `POST /api/invoices/{id}/review`).

## A3. Single Currency (USD)
- **Why**: All vendors, purchase orders, and invoices in the seed dataset use `USD`. Cross-currency FX conversion is not implemented.
- **Impact if wrong**: Any non-USD invoice is rejected with `CURRENCY_MISMATCH`.

## A4. Vendor and PO Data Are Synthetic
- **Why**: All vendor names, PO numbers, amounts, and line items in `backend/data/*.csv` and `backend/samples/` are synthetic test fixtures.
- **Impact if wrong**: Thresholds tuned on synthetic data (e.g., `VENDOR_FUZZY_THRESHOLD=90.0`) may need recalibration on noisy production vendor masters.

## A5. Single-Worker Sequential Processing (`_pipeline_lock`)
- **Why**: `run_pipeline()` (`backend/app/pipeline/runner.py`) acquires a global `threading.Lock` so invoices execute 1-by-1, preventing PO balance races and SQLite write-lock contention.
- **Impact if wrong**: High-volume concurrent uploads will queue behind the lock and increase end-to-end latency.

## A6. First 12,000 Characters Contain All Relevant Invoice Data
- **Why**: `backend/app/llm.py` truncates document text to `_MAX_TEXT_CHARS = 12_000` before sending it to Groq to bound token cost and latency.
- **Impact if wrong**: Multi-page invoices with line items or totals past 12,000 characters will be truncated, causing missing fields or math mismatches.

## A7. File Bytes + Model + Prompt Version Uniquely Identify Extraction Output
- **Why**: `ExtractionCache` (`backend/app/pipeline/extract_fields.py`) keys on `(file_hash, f"{LLM_MODEL}|{PROMPT_VERSION}")` and is preserved across `POST /api/admin/reset`.
- **Impact if wrong**: If `LLM_FALLBACK_MODEL` was used on a rate-limit, the result is still cached under the primary model key, so subsequent runs reuse the fallback model's extraction until `PROMPT_VERSION` or `LLM_MODEL` changes.

## A8. No Authentication or Multi-Tenancy
- **Why**: InvoiceIQ is a single-tenant demo/prototype; all endpoints (including `POST /api/admin/reset` and `POST /api/invoices/{id}/review`) are unauthenticated.
- **Impact if wrong**: Cannot be exposed to untrusted users without adding auth, RBAC, and tenant isolation.
