# InvoiceIQ Architecture

## 1. Component Overview

InvoiceIQ is a single-service web application with four main layers:

1. **Frontend (`frontend/src/`)**: React + Vite + Tailwind SPA. Served in production from `frontend/dist` by FastAPI's SPA fallback (`backend/app/main.py`). Polls `/api/invoices/{id}/events` during live runs.
2. **REST API (`backend/app/api/`)**: FastAPI routers under `/api` for invoice upload/inspection, human review, sample processing, dashboard summary, metadata, and admin reset.
3. **LangGraph Pipeline (`backend/app/pipeline/`)**: A 10-stage state machine (`StateGraph(PipelineState)`) that ingests documents, extracts structured data via Groq LLM (or cache), runs deterministic business checks, decides, explains, and persists results.
4. **Persistence (`backend/app/database.py`, `backend/app/models.py`)**: SQLAlchemy ORM supporting SQLite (local demo mode) and PostgreSQL on Neon (production).

```mermaid
flowchart LR
    UI["React + Vite SPA"] <-->|"HTTP + JSON Polling"| API["FastAPI (/api/*)"]
    API -->|"BackgroundTasks"| Lock["_pipeline_lock (threading.Lock)"]
    Lock --> LG["LangGraph 10-Stage Pipeline"]
    LG -->|"extract_fields / explain"| Groq["Groq LLM (ChatGroq)"]
    LG -->|"read_document"| OCR["PyMuPDF / RapidOCR / OCR.space"]
    LG -->|"enqueue StageEvents"| EW["EventWriter (FIFO Thread / Sync)"]
    EW -->|"AUTOCOMMIT INSERT"| DB[("SQLite / Neon PostgreSQL")]
    LG -->|"ORM Read/Write"| DB
```

---

## 2. LangGraph Pipeline (Stage by Stage)

Defined in `backend/app/pipeline/graph.py` (`build_graph`). Each stage emits `running` and terminal (`passed`, `warning`, `failed`, or `skipped`) `StageEvent` rows via `_commit_event`.

| # | Stage | Inputs (from `PipelineState`) | Outputs (to `PipelineState`) | Events Emitted |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `read_document` | `invoice_id`, `file_bytes`, `filename` | `doc` (`ExtractedDocument`), `unreadable` | `running`; `passed` (digital/OCR) or `failed` (`unreadable=True`) |
| 2 | `extract_fields` | `doc`, `file_bytes` | `data` (`InvoiceData`) | `running`; `passed` (with `strategy`, `from_cache`, `latency_ms`) or `failed` |
| 3 | `validate_fields` | `data`, `unreadable` | `checks` (appends `CheckResult`), `critical_missing` | `running`; `passed`, `warning` (`LOW_CONFIDENCE`), or `failed` (`MISSING_CRITICAL`) |
| 4 | `check_vendor` | `data` | `checks`, `vendor_id` | `running`; `passed`, `warning` (fuzzy match), or `failed` (`VENDOR_UNKNOWN` / `VENDOR_BLOCKED`). *Skipped if `critical_missing`.* |
| 5 | `check_duplicate` | `data`, `vendor_id`, `invoice_id` | `checks` | `running`; `passed` or `failed` (`DUPLICATE`). *Skipped if `critical_missing`.* |
| 6 | `match_po` | `data`, `vendor_id` | `checks`, `po_id`, `po_inferred` | `running`; `passed`, `warning` (inferred PO), or `failed` (`PO_NOT_FOUND` / `PO_CLOSED` / `PO_VENDOR_MISMATCH`). *Skipped if `critical_missing`.* |
| 7 | `check_amounts` | `data`, `po_id`, `vendor_id`, `checks` | `checks` (math, currency, variance) | `running`; `passed`, `warning`, or `failed`. *Skipped if `critical_missing`.* |
| 8 | `decide` | `checks`, `critical_missing` | `decision` (`DecisionResult`) | `running`; `passed` (decision `APPROVE`/`REVIEW`) or `failed`/`warning` |
| 9 | `explain` | `data`, `decision`, `checks` | `explanation`, `explanation_source`, `email_draft` | `running`; `passed` (LLM or template fallback) |
| 10 | `save_result` | `invoice_id`, `data`, `checks`, `decision`, `explanation`, `email_draft` | Persists `Invoice` (`status="completed"`, `final_status`) | `running`; `passed` |

**Conditional Routing**: After `validate_fields`, if `critical_missing` is `True` (or `unreadable` is `True`), the graph routes directly to `decide`, skipping stages 4–7 (which are still recorded as `skipped` in `checks`).

---

## 3. Data Model

Defined in `backend/app/models.py` using portable SQLAlchemy types (`String`, `Text`, `Numeric`, `JSON`, `LargeBinary`):

- **`vendors`**: `id` (PK), `name`, `aliases` (`|`-separated), `status` (`approved` / `blocked`), `currency`.
- **`purchase_orders`**: `po_number` (PK), `vendor_id` (FK), `description`, `amount` (`Numeric(14,2)`), `currency`, `status` (`open` / `closed`), `issued_date`.
- **`po_lines`**: `id` (UUID PK), `po_number` (FK), `description`, `qty`, `unit_price`.
- **`invoices`**: `id` (UUID PK), `filename`, `file_hash` (SHA-256, indexed), `file_bytes` (`LargeBinary`), `status` (`queued`/`processing`/`completed`/`failed`), `decision`, `final_status` (`APPROVED`/`PENDING_REVIEW`/`ON_HOLD`/`REJECTED`), `vendor_id`, `po_number`, `invoice_number`, `invoice_number_norm` (indexed), `invoice_date`, `currency`, `total`, `extracted` (JSON), `checks` (JSON), `explanation`, `email_draft`, `error`, `created_at`, `updated_at`.
- **`stage_events`**: `id` (UUID PK), `invoice_id` (FK), `seq`, `stage`, `status`, `message`, `detail` (JSON), `started_at`, `ended_at`.
- **`review_actions`**: `id` (UUID PK), `invoice_id` (FK), `action` (`APPROVE`/`REJECT`), `note`, `reviewer`, `created_at`.
- **`extraction_cache`**: Composite PK `(file_hash, model)`, `payload` (JSON `InvoiceData`), `created_at`.

---

## 4. Live-Run Polling Design

Implemented in `frontend/src/hooks/useRun.jsx` (not SSE/WebSockets):

1. On mount, `useRun(id)` fetches `GET /api/invoices/{id}`. If `status` is already `completed` or `failed`, it fetches `GET /api/invoices/{id}/events?after_seq=0` once and stops.
2. Otherwise, it polls `GET /api/invoices/{id}/events?after_seq={lastSeq}` every **500 ms** (`POLL_INTERVAL_MS = 500`).
3. New events are deduplicated by `seq` and appended in order; `lastSeqRef` advances to the highest `seq` seen.
4. When the events response reports `status === 'completed'` or `'failed'`, polling stops and `GET /api/invoices/{id}` is fetched once for the full payload.
5. On network/server errors, polling backs off exponentially up to **5,000 ms** (`BACKOFF_MAX_MS = 5000`) and surfaces an error after **60,000 ms** (`ERROR_TIMEOUT_MS = 60000`).

---

## 5. Caching

Implemented in `backend/app/pipeline/extract_fields.py` (`extract_with_cache`):

- **Cache Key**: Composite primary key `(file_hash, model)` in `extraction_cache`, where:
  - `file_hash` is the SHA-256 hex digest of the raw uploaded file bytes.
  - `model` is `f"{settings.LLM_MODEL}|{PROMPT_VERSION}"` (currently `PROMPT_VERSION = "v1"` in `backend/app/llm.py`).
- **Behavior**: On a cache hit, `InvoiceData.model_validate(cached.payload)` is returned immediately with `from_cache=True`, `strategy="cache"`, and `latency_ms=0`. On a cache miss (or invalid cached payload), the LLM is called and the validated `InvoiceData` is persisted to `extraction_cache`.
- **Reset**: `POST /api/admin/reset` clears `invoices`, `stage_events`, and `review_actions`, but **preserves** `extraction_cache` so repeated demos remain fast and deterministic.

---

## 6. Background Writer and Global Lock

- **Global Lock (`_pipeline_lock`)**: In `backend/app/pipeline/runner.py`, `run_pipeline()` acquires a module-level `threading.Lock()` (`_pipeline_lock`). This enforces 1-by-1 sequential invoice processing across FastAPI `BackgroundTasks` threads, preventing concurrent PO balance races and SQLite write-lock contention.
- **Background Event Writer (`EventWriter`)**: In `backend/app/pipeline/event_writer.py`:
  - **PostgreSQL / Production (`sync_mode=False`)**: Nodes enqueue stage events into an in-memory `queue.Queue`. A daemon thread (`EventWriterWorker`) drains the queue using a dedicated SQLAlchemy connection with `isolation_level="AUTOCOMMIT"`, avoiding `BEGIN`/`COMMIT` round-trip overhead per event.
  - **SQLite / Tests (`sync_mode=True`)**: Events are written synchronously inline via `session_factory` for deterministic ordering.

---

## 7. Deploy Topology (Render + Neon)

Defined in `render.yaml`:

- **Web Service**: Render Free Python 3.11.9 service (`uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port $PORT`).
- **Build**: Installs `backend/requirements.txt` (excludes `rapidocr-onnxruntime` to stay under Render Free's 512 MB RAM limit) and builds `frontend/dist` with Node 20.18.0 (`npm run build`).
- **Database**: Neon Serverless PostgreSQL (`DATABASE_URL` with `?sslmode=require`, normalized to `postgresql+psycopg://` in `backend/app/database.py`). Render `region` (`singapore` in `render.yaml`) should match the Neon project region.
- **OCR**: `OCR_PROVIDER=ocrspace` in `render.yaml` (uses `OCR_SPACE_API_KEY`; falls back to `none` -> `HOLD` if unset).
