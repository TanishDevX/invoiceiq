# InvoiceIQ 4.5-Minute Demo Script

## Before You Start (0:00 – 0:20)

1. Open the app at `http://127.0.0.1:8000` (or your deployed URL).
2. **Reset demo state**: Click **Reset Demo** in the UI (or run `POST /api/admin/reset`). This clears `invoices`, `stage_events`, and `review_actions` while preserving `extraction_cache` so the demo runs fast.
3. **What to say**: *"InvoiceIQ separates LLM extraction from deterministic AP decisioning. Every invoice goes through a 10-stage LangGraph pipeline—extraction is cached and schema-validated, while all business rules and PO balances are enforced deterministically in Python."*

---

## Step 1: Happy Path — `01_inv_northwind_clean.pdf` (0:20 – 1:05)

1. Go to **Process** (`/process`) and click **`01_inv_northwind_clean.pdf`**.
2. Watch the live 10-stage timeline poll every 500 ms.
3. **Result**: `APPROVE` (`APPROVED`), `$4,250.00` against `PO-2026-1001`.
4. **What to say**: *"Here is a clean invoice from Northwind Supplies. The LLM extracts the header and line items, and every deterministic check passes—vendor, duplicate, PO match, math, and variance—so it auto-approves and consumes $4,250 from PO-2026-1001."*

---

## Step 2: Duplicate Detection — `07_inv_northwind_duplicate.pdf` (1:05 – 1:45)

1. Process **`07_inv_northwind_duplicate.pdf`**.
2. **Result**: `REJECT` (`REJECTED`), code `DUPLICATE`.
3. **What to say**: *"This is the same Northwind invoice in a different layout, formatted as `INV2026-0412` without the hyphen. Our normalizer strips punctuation and catches that it matches `INV-2026-0412` from step 1, rejecting it immediately."*

---

## Step 3: Split PO Tracking — `03` → `04` → `05` (1:45 – 2:55)

1. Process **`03_inv_meridian_split_1.pdf`** (`$20,000` of `$50,000` PO) → `APPROVE`.
2. Process **`04_inv_meridian_split_2.pdf`** (`$20,000`; cumulative `$40,000`) → `APPROVE`.
3. Process **`05_inv_meridian_split_3.pdf`** (`$15,000`; cumulative `$55,000` vs `$50,000` PO) → `REJECT` (`PO_EXCEEDED`).
4. **What to say**: *"Meridian bills against a $50,000 PO in three installments. The first two ($20k + $20k = $40k) approve and atomically reduce the remaining balance. The third ($15k) pushes the cumulative total to $55k—more than 5% over the PO—so it's rejected."*

---

## Step 4: Missing Fields & Vendor Email — `08_inv_apex_missing_fields.pdf` (2:55 – 3:40)

1. Process **`08_inv_apex_missing_fields.pdf`**.
2. **Result**: `HOLD` (`ON_HOLD`), code `MISSING_CRITICAL`.
3. **What to say**: *"Apex forgot both the invoice number and invoice date. `validate_fields` catches this, routes straight to `HOLD`, skips downstream checks, and generates a deterministic vendor email draft requesting the missing details."*

---

## Step 5: Scanned PDF (If OCR Is Configured) — `06_inv_orion_scanned.pdf` (3:40 – 4:10)

1. Process **`06_inv_orion_scanned.pdf`**.
2. **Result**: `REVIEW` (`PENDING_REVIEW`, `PO_INFERRED` → `PO-2026-1006`) if OCR is available; `HOLD` (`UNREADABLE_PDF`) if OCR is unavailable.
3. **What to say**: *"Orion's invoice is a scanned image with no PO reference. With OCR enabled, we extract the text, infer `PO-2026-1006` from the vendor's open POs, and route it to the Review Centre for human sign-off."*

---

## Close: Honest Limitations (4:10 – 4:30)

- **What to say**: *"To wrap up, this prototype runs single-worker sequential processing via a global lock, has no authentication/RBAC yet, and assumes USD-only. Those are the first things I'd add for production."*
