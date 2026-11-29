# InvoiceIQ

Autonomous, explainable accounts-payable invoice processing & 3-way matching pipeline built with FastAPI, LangGraph, SQLAlchemy, and React.

## Architecture

```
+-------------------+      HTTP / SSE       +-------------------------------+
|  React + Vite UI  | <-------------------> |        FastAPI Backend        |
|  (frontend/dist)  |                       |  /api/invoices, /api/reviews, |
+-------------------+                       |  /api/dashboard, /api/admin   |
                                            +---------------+---------------+
                                                            |
                                            +---------------v---------------+
                                            |   LangGraph 6-Stage Pipeline  |
                                            |  (single-worker + SQLite/PG)  |
                                            +---------------+---------------+
                                                            |
                                            +---------------v---------------+
                                            |  SQLite (local) / Neon PG     |
                                            |  + ExtractionCache (by hash)  |
                                            +-------------------------------+
```

## Pipeline Graph

1. `read_document` — Extracts text from digital PDFs via PyMuPDF (optional RapidOCR fallback for scanned PDFs).
2. `extract_fields` — Extracts structured header & line items via Groq LLM (with `ExtractionCache` keyed by `file_hash`).
3. `normalize` — Normalizes currency, dates, tax, and decimal totals.
4. `validate_fields` — Checks required fields (invoice number, date, vendor, total, PO reference).
5. `check_duplicate` — Detects duplicate invoice numbers per vendor or matching file hashes.
6. `match_vendor` — Fuzzy/exact match against seeded `vendors` table; rejects unknown or blocked vendors.
7. `match_po` — Matches or infers open `purchase_orders` for the vendor.
8. `check_math` — Verifies line-item arithmetic and tax/subtotal/total consistency.
9. `check_variance` — Compares invoice total against remaining PO balance (5% tolerance).
10. `decide` — Deterministic rule engine (`APPROVE`, `REVIEW`, `HOLD`, `REJECT`).
11. `explain` — Generates human-readable rationale & vendor email draft (Groq LLM or deterministic template fallback).

## Decision Rules

| Outcome | Condition |
| :--- | :--- |
| **REJECT** | Duplicate invoice, unknown/blocked vendor, closed PO, math mismatch, or PO balance exceeded (>5% over remaining). |
| **HOLD** | Missing required fields, unreadable/OCR-unavailable PDF, or missing PO reference with no open PO. |
| **REVIEW** | Valid invoice with minor variance (within 5% tolerance) or low extraction confidence. |
| **APPROVE** | All checks pass cleanly; PO balance is atomically consumed. |

## Human Review Flow

- Invoices with `decision=REVIEW` land in `PENDING_REVIEW` in the **Review Centre**.
- A reviewer can **Approve** (consumes PO balance atomically; `409 Conflict` if already reviewed or over PO balance) or **Reject** (requires a non-empty note; does not consume PO balance).
- `auto_approve_rate` tracks touchless machine approvals; `effective_approval_rate` includes human approvals.

## Local Run

### 1. SQLite Demo Mode (Zero external dependencies)

```bash
cp .env.example .env
pip install -r backend/requirements.txt
cd frontend && npm ci && npm run build && cd ..
uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

### 2. Neon PostgreSQL Mode

Set `DATABASE_URL=postgresql://user:password@ep-xxx.aws.neon.tech/neondb?sslmode=require` in `.env` (automatically normalized to `postgresql+psycopg://`).

## Environment Variables

| Variable | Description | Default |
| :--- | :--- | :--- |
| `DATABASE_URL` | SQLite or Neon PostgreSQL URL | `sqlite:///./invoiceiq.db` |
| `GROQ_API_KEY` | Groq API key (optional; uses template fallback if unset) | `""` |
| `OCR_PROVIDER` | OCR provider (`auto`, `local`, `ocrspace`, `none`) | `auto` |
| `OCR_SPACE_API_KEY` | OCR.space API key (for `ocrspace` or `auto` fallback) | `""` |
| `STAGE_MIN_DELAY_MS` | Per-stage demo delay in ms (`300` for demos, `0` for tests) | `0` |
| `LLM_MODEL` | Primary Groq model | `openai/gpt-oss-120b` |
| `LLM_FALLBACK_MODEL` | Fallback Groq model | `openai/gpt-oss-20b` |

## Deploy on Render + Neon

1. Create a Neon PostgreSQL project and copy the connection string (`?sslmode=require`).
2. Update `region` in `render.yaml` to **match your Neon project's region**.
3. Connect the repo in Render as a Blueprint (`render.yaml`).
4. Set `DATABASE_URL` and `GROQ_API_KEY` in Render's environment variables.

### Warm-up Checklist (Render Free Tier)

Render free tier sleeps after ~15 minutes of idle time:
1. Hit `GET /api/health` to wake the service.
2. Run `python scripts/prewarm.py https://<your-app>.onrender.com` to populate `ExtractionCache` and reset demo state.

## Tests & Verification

- **Full E2E**: `python scripts/e2e.py http://127.0.0.1:8000`
- **Pytest**: `pytest backend/tests --timeout=60 --timeout-method=thread` (71 passed, 5 failed, 3 skipped in 9.21s).

## OCR Providers

| Provider | When used | Notes |
| :--- | :--- | :--- |
| `local` | `rapidocr-onnxruntime` installed | Install locally via `pip install -r backend/requirements-ocr.txt` (excluded from `requirements.txt` to stay under Render Free 512 MB RAM). |
| `ocrspace` | `OCR_SPACE_API_KEY` set | Free tier: 1 MB/file (auto-compressed JPEG), 3 PDF pages, 500 req/day per IP. |
| `none` | Neither available | Scanned PDFs route to `HOLD` (`ON_HOLD`) with an explicit reason. |
| `auto` (default) | Resolves `local` → `ocrspace` → `none` | Reported on `GET /api/health` as `ocr_provider` and `ocr_available`. |

## Known Limitations

- **Windows Sandbox `pytest` hang**: Running `pytest` inside a restricted Windows sandbox hangs in `TestClient` (`anyio.from_thread.start_blocking_portal` → `asyncio.windows_events._make_self_pipe` → `socket.socketpair()` → `lsock.accept()`). Running `pytest` outside the sandbox completes cleanly.
- **OCR on Render Free**: `rapidocr-onnxruntime` is excluded from `backend/requirements.txt` to stay within Render Free's 512 MB RAM limit; Render uses `OCR_PROVIDER=ocrspace` (or `HOLD`s scanned PDFs if `OCR_SPACE_API_KEY` is unset).
