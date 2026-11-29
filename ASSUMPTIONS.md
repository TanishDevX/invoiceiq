# Assumptions & Requirements

Each item below is marked **[REQUIREMENT]** (explicitly specified) or **[ASSUMPTION]** (engineering choice made for demo/deployment reliability).

- **A1 [ASSUMPTION] Single-worker concurrency**: The backend runs with 1 Uvicorn worker (`--workers 1`) and a process-level processing lock, avoiding SQLite write-lock contention and keeping memory under Render Free's 512 MB limit.
- **A2 [ASSUMPTION] Optional OCR**: `rapidocr-onnxruntime` and `onnxruntime` are excluded from `backend/requirements.txt` so the Render Free container stays under 512 MB RAM. Scanned PDFs without OCR gracefully route to `HOLD` (`ON_HOLD`).
- **A3 [REQUIREMENT] Deterministic decision rules**: Final `APPROVE` / `REVIEW` / `HOLD` / `REJECT` decisions are computed deterministically from check results, never delegated to an LLM.
- **A4 [ASSUMPTION] Template fallback when `GROQ_API_KEY` is unset**: If `GROQ_API_KEY` is missing or rate-limited, `explain` falls back to deterministic templates so startup and demos never crash.
- **A5 [REQUIREMENT] `POST /api/admin/reset` preserves `ExtractionCache`**: Resetting demo state clears invoices, stage events, review actions, and PO consumption, while retaining `ExtractionCache` (keyed by `file_hash`) for fast, repeatable demos.
- **A6 [ASSUMPTION] 5% PO variance tolerance**: Invoices within 5% of remaining PO balance route to `REVIEW` (`PENDING_REVIEW`) for human sign-off; >5% over remaining balance routes to `REJECT`.
- **A7 [ASSUMPTION] Third-party OCR (`OCR.space`)**: When `OCR_PROVIDER=ocrspace` is used on free hosting, scanned PDF pages are sent to `api.ocr.space`; acceptable for synthetic demo data only.

## What I'd Do Next

1. Add a lightweight cloud OCR fallback (e.g., Groq Vision or Tesseract) for scanned PDFs without exceeding 512 MB RAM.
2. Update `backend/tests/test_review.py` to include the `reviewer` field in test payloads.
3. Add Alembic migrations for production schema evolution beyond `create_all`.
