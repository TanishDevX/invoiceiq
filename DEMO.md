# InvoiceIQ Live Demo Script (5–6 Minutes)

## Pre-Demo Checklist

1. Ensure the server is awake (`GET /api/health`) and pre-warmed (`python scripts/prewarm.py <base_url>`).
2. Open the **Dashboard** in the browser; confirm all counters are at `0` (clean reset state).

## Walkthrough

1. **Sample 01 — Clean Auto-Approve (~45s)**
   - Click **Process** on `01_inv_northwind_clean.pdf`.
   - *Point at*: Live pipeline stage stream (`read_document` -> `decide` -> `explain`), `APPROVE` badge, and PO-2026-1042 balance consumption.

2. **Sample 02 — Variance -> Human Review (~90s)**
   - Process `02_inv_brightline_variance.pdf`.
   - *Point at*: `REVIEW` decision (`PENDING_REVIEW`) due to minor variance.
   - Navigate to **Review Centre**, open Sample 02, enter **Reviewer Name** and **Note**, and click **Approve**.
   - Return to **Dashboard**: *point at* `auto_approve_rate` (stays machine-only) vs `effective_approval_rate` (increases), and **Recent Reviews** showing the reviewer name and note.

3. **Sample 05 — Split PO Exceeded -> Reject (~45s)**
   - Process `03`, `04`, then `05_inv_meridian_split_3.pdf` (or show `05` directly if `03`/`04` are already processed).
   - *Point at*: `03` and `04` consume PO balance; `05` is `REJECT`ed because remaining PO balance is exceeded.

4. **Sample 07 — Duplicate Detection (~30s)**
   - Process `07_inv_northwind_duplicate.pdf`.
   - *Point at*: `REJECT`ed as a duplicate of Sample 01; PO-2026-1042 is **not** double-consumed.

5. **Sample 08 — Missing Fields -> Hold + Vendor Email (~45s)**
   - Process `08_inv_apex_missing_fields.pdf`.
   - *Point at*: `HOLD` (`ON_HOLD`) status and the auto-drafted vendor clarification email.

6. **Run All 10 & Dashboard Summary (~45s)**
   - Trigger **Run All 10** (or show final **Dashboard**).
   - *Point at*: `by_outcome`, `total_amount_by_outcome`, and `human` review metrics.

## Fallback Plan (Offline / No Groq Key)

If `GROQ_API_KEY` is unavailable or rate-limited, run locally in SQLite mode with `GROQ_API_KEY=""`:
```bash
uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```
`explain` automatically uses deterministic template explanations and vendor email drafts.
