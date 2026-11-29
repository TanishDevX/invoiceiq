# InvoiceIQ

**InvoiceIQ** is an accounts-payable invoice processing and 3-way matching system built with FastAPI, LangGraph, SQLAlchemy, and React. It ingests PDF or image invoices, extracts structured fields using an LLM with schema validation and SHA-256 caching, runs deterministic business checks against vendor and purchase-order records, and produces an auditable decision (`APPROVE`, `REVIEW`, `HOLD`, or `REJECT`) with a plain-English explanation and a human review queue.

**Live URL:** `https://invoiceiq-zcy1.onrender.com/`

---

## The Problem

Accounts-payable teams receive invoices as unstructured PDFs or scans and must decide whether to pay, hold, review, or reject each one. Doing this manually is slow and error-prone; handing the decision directly to an LLM is unsafe because LLMs hallucinate numbers, miss duplicate submissions, and cannot enforce atomic purchase-order balances. InvoiceIQ separates **extraction** (LLM, cached and schema-validated) from **decisioning** (100% deterministic rules in Python), so every decision is reproducible, explainable, and backed by database state.

---

## 60-Second Tour

1. **Process (`/process`)**: Upload a PDF/PNG/JPG invoice or click one of the 10 built-in sample invoices.
2. **Live Run (`/runs/:id`)**: Watch the 10-stage LangGraph pipeline execute step-by-step via polling (`GET /api/invoices/{id}/events`), then inspect the extracted fields, check results, decision, and explanation (plus a vendor email draft on `HOLD`).
3. **Review Centre (`/review`)**: Invoices flagged `REVIEW` land in `PENDING_REVIEW`. Reviewers can **Approve** (atomically consuming PO balance) or **Reject** (with a mandatory note).
4. **Dashboard (`/`)**: View total invoices, auto-approve rate, effective approval rate (including human approvals), estimated time saved, and recent runs.

---

## Decision Labels

| Decision | Final Status | Meaning |
| :--- | :--- | :--- |
| **APPROVE** | `APPROVED` | All checks pass cleanly; PO balance is consumed. |
| **REVIEW** | `PENDING_REVIEW` | Non-fatal warning (e.g., PO variance >1% and ≤5%, low extraction confidence, inferred PO, or line-item mismatch). Queued for human review. |
| **HOLD** | `ON_HOLD` | Missing critical fields (`vendor_name`, `invoice_number`, `invoice_date`, `total`), unreadable/OCR-unavailable PDF, or PO not found. Generates a vendor email draft. |
| **REJECT** | `REJECTED` | Fatal policy violation: duplicate invoice, unknown/blocked vendor, closed PO, currency mismatch, line-item math mismatch, or PO balance exceeded (>5% over remaining). |

See [docs/DECISION_RULES.md](docs/DECISION_RULES.md) for exact thresholds and precedence (`REJECT > HOLD > REVIEW > APPROVE`).

---

## Local Setup

### 1. Environment Configuration

```bash
cp .env.example .env
```

For **SQLite Demo Mode (no API key required)**:
- Leave `DATABASE_URL=sqlite:///./invoiceiq.db` (or `sqlite:///./demo.db`).
- Leave `GROQ_API_KEY=` empty. InvoiceIQ will use deterministic template fallbacks for explanations. (Note: live LLM extraction requires `GROQ_API_KEY`, though cached sample extractions in `ExtractionCache` work without a key if pre-populated.)
- Set `STAGE_MIN_DELAY_MS=300` for live demos (or `0` for fast tests).

### 2. Backend Setup

```bash
python -m venv backend/.venv
# Windows:
backend\.venv\Scripts\activate
# macOS/Linux:
# source backend/.venv/bin/activate

pip install -r backend/requirements.txt
```

Optional local OCR (for scanned PDFs without `OCR_SPACE_API_KEY`):
```bash
pip install -r backend/requirements-ocr.txt
```

Start the API server (auto-seeds `vendors`, `purchase_orders`, and `po_lines` from `backend/data/*.csv` on an empty SQLite database):
```bash
uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

### 3. Frontend Setup

For development (Vite dev server with `/api` proxy):
```bash
cd frontend
npm install
npm run dev
```

For production/single-server mode (served by FastAPI from `frontend/dist`):
```bash
cd frontend
npm ci
npm run build
```

---

## Running the Demo Samples

The 10 sample PDFs in `backend/samples/` are designed to be processed in a specific order so stateful checks (duplicates and cumulative split-PO balances) behave as intended:

1. **Reset state** before starting: `POST /api/admin/reset` (or click **Reset Demo** in the UI).
2. **`01_inv_northwind_clean.pdf`** → `APPROVE` (establishes duplicate baseline).
3. **`07_inv_northwind_duplicate.pdf`** → `REJECT` (must run *after* `01` to trigger duplicate detection).
4. **`03_inv_meridian_split_1.pdf`** → `APPROVE` ($20,000 of $50,000 PO).
5. **`04_inv_meridian_split_2.pdf`** → `APPROVE` ($20,000; cumulative $40,000).
6. **`05_inv_meridian_split_3.pdf`** → `REJECT` ($15,000; cumulative $55,000 exceeds $50,000 PO).
7. **`08_inv_apex_missing_fields.pdf`** → `HOLD` (missing invoice number and date; generates vendor email draft).
8. Remaining samples (`02`, `06`, `09`, `10`) can be run in any order.

See [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) for a narrated 4.5-minute walkthrough.

---

## Running Tests

### Backend (`pytest`)
Run from `backend/` (or with `PYTHONPATH=backend`):
```bash
cd backend
pytest tests --timeout=60 --timeout-method=thread
```
Live LLM tests are marked `@pytest.mark.llm` and skipped unless `RUN_LLM_TESTS=1`.

### Frontend (`vitest`)
```bash
cd frontend
npm test
```

---

## Project Layout

```text
.
├── backend/
│   ├── app/
│   │   ├── api/          # FastAPI routers (invoices, reviews, samples, dashboard, admin, meta)
│   │   ├── pipeline/     # LangGraph pipeline (ingest, extract_fields, checks, decide, explain, persist, runner, event_writer)
│   │   ├── config.py     # Pydantic settings & business rule thresholds
│   │   ├── database.py   # SQLAlchemy engine & session setup (SQLite / PostgreSQL)
│   │   ├── llm.py        # ChatGroq client & 3-tier structured extraction
│   │   ├── main.py       # FastAPI app, /api/health, SPA static serving
│   │   ├── models.py     # ORM models (Vendor, PurchaseOrder, POLine, Invoice, StageEvent, ReviewAction, ExtractionCache)
│   │   ├── ocr.py        # OCR provider resolution (local RapidOCR / OCR.space / none)
│   │   └── schemas.py    # Pydantic request/response & extraction schemas
│   ├── data/             # Seed CSVs (vendors.csv, purchase_orders.csv, po_lines.csv)
│   ├── samples/          # 10 sample PDFs + manifest.json + expected_extraction.json
│   └── tests/            # Pytest suite
├── frontend/
│   ├── src/
│   │   ├── components/   # Layout, PipelineTimeline, DecisionBadge, ConfirmModal, UI
│   │   ├── hooks/        # useRun.jsx (live polling)
│   │   └── pages/        # DashboardPage, ProcessPage, RunPage, RunsPage, ReviewPage
│   └── tests/            # Vitest suite
├── docs/                 # Architecture, API, Decision Rules, Assumptions, AI Governance, Demo Script
├── scripts/              # E2E, seeding, prewarm, and CLI utilities
├── render.yaml           # Render Blueprint (Python web service + Neon PostgreSQL)
└── .env.example          # Environment variable template
```

---

## Limitations

- **Single-worker sequential pipeline**: `run_pipeline` acquires a global `threading.Lock` (`_pipeline_lock`), so invoices are processed one at a time in-process.
- **No authentication or RBAC**: All endpoints, including `POST /api/admin/reset` and `POST /api/invoices/{id}/review`, are unauthenticated.
- **Single currency (USD)**: Cross-currency conversion is not implemented; non-USD invoices are rejected.
- **OCR on Render Free**: `rapidocr-onnxruntime` is excluded from `backend/requirements.txt` to stay within Render Free's 512 MB RAM limit; Render relies on `OCR_PROVIDER=ocrspace` (or routes scanned PDFs to `HOLD` if `OCR_SPACE_API_KEY` is unset).
- **Windows Sandbox `pytest` hang**: Running `pytest` inside a restricted Windows sandbox can hang in `TestClient` (`socket.socketpair()`). Run `pytest` outside the sandbox.

## What I'd Build Next

1. **Authentication & RBAC** for reviewer actions and admin reset endpoints.
2. **Async job queue** (e.g., Celery/RQ/Arq) to replace the in-process `_pipeline_lock` for concurrent multi-worker scaling.
3. **Multi-currency support** with FX rate lookup at invoice date.
4. **ERP/Accounting webhook integration** to push `APPROVED` invoices and pull live vendor/PO master data.
