# InvoiceIQ API Reference

Welcome to the InvoiceIQ REST API documentation. This specification covers all endpoints, query parameters, request bodies, status codes, and exact response schemas produced by InvoiceIQ.

---

## 1. Architecture & Execution Modes

InvoiceIQ runs in two database environments:

- **PostgreSQL on Neon** (Production / Live Mode):
  - Configured with `DATABASE_URL=postgresql+psycopg://...`
  - Connection pooling: `pool_size=10, max_overflow=20, pool_pre_ping=True, pool_recycle=300`.
  - High-performance event ingestion: pipeline nodes write stage events via an in-memory FIFO queue to a dedicated background event writer using autocommit connections (reducing round-trips from ~55 to 35).
- **SQLite Demo Mode** (`demo.db`):
  - Configured with `DATABASE_URL=sqlite:///./demo.db`.
  - Auto-seeding: Upon application startup or via `POST /api/admin/reset`, if reference data is empty, reference tables (`vendors`, `purchase_orders`, `po_lines`) are automatically seeded from `data/*.csv`.
  - Synchronous inline event writer for deterministic sequencing and fast single-process execution.

---

## 2. Global Status & Decision Enums

### Final Decision (`decision`)
- `APPROVE`: Clean invoice meeting all 2-way/3-way matching rules.
- `REVIEW`: Non-fatal warning detected (e.g. PO variance >1% and ≤5%, line mismatch, low extraction confidence, or inferred PO). Requires human AP review.
- `HOLD`: Critical missing fields, unreadable document, or system processing error.
- `REJECT`: Fatal policy violation (e.g. unknown vendor, duplicate invoice, PO total amount exceeded, currency mismatch).

### Lifecycle Status (`status`)
- `queued`: Invoice uploaded and awaiting pipeline execution.
- `processing`: LangGraph pipeline actively executing.
- `completed`: Pipeline finished; final decision reached.
- `failed`: Terminal unhandled failure during ingestion or execution.

### Processing Stages (`stages`)
1. `read_document`: Text layer parsing (PyMuPDF) with OCR fallback (RapidOCR).
2. `extract_fields`: Structured LLM extraction with SHA256 caching.
3. `validate_fields`: Critical and non-critical field presence validation.
4. `check_vendor`: Vendor resolution by ID or fuzzy alias matching.
5. `check_duplicate`: Hash and normalized invoice number duplicate detection.
6. `match_po`: Purchase order correlation and line item matching.
7. `check_amounts`: Currency, math tolerance, line variance, and balance checks.
8. `decide`: Severity-ranked deterministic decision calculation.
9. `explain`: Grounded explanation generation via Groq LLM (with deterministic template fallback).
10. `save_result`: Persisting invoice decision, explanation, and stage events.

---

## 3. Endpoints

### 3.1 System Health
```http
GET /api/health
```
Checks database connectivity and LLM configuration status.

#### Response (200 OK)
```json
{
  "status": "ok",
  "db": "ok",
  "dialect": "postgresql",
  "llm_configured": true,
  "ocr_provider": "ocrspace",
  "ocr_available": true
}
```

#### Response (503 Service Unavailable)
```json
{
  "status": "error",
  "db": "error",
  "dialect": "postgresql",
  "llm_configured": true,
  "message": "Database is unreachable. Check DATABASE_URL and connectivity."
}
```

---

### 3.2 Metadata
```http
GET /api/meta
```
Returns system enums, stage order, and valid statuses for UI filters.

#### Response (200 OK)
```json
{
  "stages": [
    "read_document",
    "extract_fields",
    "validate_fields",
    "check_vendor",
    "check_duplicate",
    "match_po",
    "check_amounts",
    "decide",
    "explain",
    "save_result"
  ],
  "decisions": [
    "APPROVE",
    "REVIEW",
    "HOLD",
    "REJECT"
  ],
  "final_statuses": [
    "APPROVED",
    "PENDING_REVIEW",
    "ON_HOLD",
    "REJECTED"
  ],
  "statuses": [
    "queued",
    "processing",
    "completed",
    "failed"
  ],
  "statuses_for_events": [
    "running",
    "passed",
    "warning",
    "failed",
    "skipped"
  ]
}
```

---

### 3.3 Upload Invoice
```http
POST /api/invoices
Content-Type: multipart/form-data
```
Accepts an invoice file (`.pdf`, `.png`, `.jpg`, `.jpeg`). Files $> 10$ MB return 413; invalid extensions return 415. Processing is kicked off in the background.

#### Parameters
- `file`: Multipart file binary.

#### Response (202 Accepted)
```json
{
  "id": "d3f1a645-e82f-4895-afc0-997ef0b82ee1",
  "filename": "01_inv_northwind_clean.pdf",
  "status": "queued",
  "created_at": "2026-11-28T16:48:23.431198Z"
}
```

---

### 3.4 List Invoices
```http
GET /api/invoices
```
Query parameters:
- `status`: Filter by lifecycle status (`queued`, `processing`, `completed`, `failed`) or final outcome (`PENDING_REVIEW`, `APPROVED`, `REJECTED`, `ON_HOLD`).
- `decision`: Filter by final decision (`APPROVE`, `REVIEW`, `HOLD`, `REJECT`).
- `vendor_id`: Filter by resolved vendor ID.
- `search`: Search query matching filename, invoice number, or vendor name.
- `limit`: Integer (default 50).
- `offset`: Integer (default 0).

#### Response (200 OK)
```json
{
  "invoices": [
    {
      "id": "d3f1a645-e82f-4895-afc0-997ef0b82ee1",
      "filename": "01_inv_northwind_clean.pdf",
      "status": "completed",
      "decision": "APPROVE",
      "final_status": "APPROVED",
      "vendor_id": "VEND-001",
      "vendor_name": "Northwind Office Supplies Inc.",
      "invoice_number": "INV-2026-0412",
      "invoice_date": "2026-03-15",
      "total": 12312.0,
      "currency": "USD",
      "created_at": "2026-11-28T16:48:23.431198Z",
      "finished_at": "2026-11-28T16:48:25.938910Z",
      "processing_ms": 2507
    }
  ],
  "total": 1
}
```

---

### 3.5 Invoice Detail
```http
GET /api/invoices/{id}
```
Returns enriched invoice record with extracted fields, rule check results, matched PO object, reasons, explanations, and email drafts.

#### Response (200 OK)
```json
{
  "id": "df9b0105-6dc3-4fe4-afb7-4163302e209b",
  "filename": "02_inv_brightline_variance.pdf",
  "content_type": "application/pdf",
  "status": "completed",
  "decision": "REVIEW",
  "final_status": "PENDING_REVIEW",
  "reasons": [
    {
      "code": "LINE_VARIANCE",
      "message": "Line item unit price variance exceeds 10% (Desk Organizer: invoice $45.00 vs PO $35.00, variance 28.6%)",
      "severity": "REVIEW"
    }
  ],
  "triggered_by": ["check_amounts"],
  "vendor_id": "VEND-002",
  "vendor_name": "Brightline Technologies",
  "vendor": {
    "id": "VEND-002",
    "name": "Brightline Technologies",
    "aliases": ["Brightline Tech", "Brightline"],
    "status": "active",
    "currency": "USD"
  },
  "po_id": "PO-2026-1002",
  "po_inferred": false,
  "po": {
    "po_number": "PO-2026-1002",
    "vendor_id": "VEND-002",
    "description": "IT & Office Hardware",
    "amount": 8750.0,
    "currency": "USD",
    "status": "open",
    "issued_date": "2026-02-10",
    "lines": [
      {
        "id": 1,
        "po_number": "PO-2026-1002",
        "description": "Ergonomic Chairs",
        "qty": 25,
        "unit_price": 300.0
      },
      {
        "id": 2,
        "po_number": "PO-2026-1002",
        "description": "Desk Organizer",
        "qty": 35,
        "unit_price": 35.0
      }
    ]
  },
  "duplicate_of_id": null,
  "duplicate_of": null,
  "extracted": {
    "invoice_number": "INV-2026-0889",
    "invoice_date": "2026-03-18",
    "due_date": "2026-04-18",
    "po_reference": "PO-2026-1002",
    "vendor_name": "Brightline Technologies",
    "vendor_tax_id": "US-849201928",
    "subtotal": 8250.0,
    "tax": 712.5,
    "total": 8962.5,
    "currency": "USD",
    "payment_terms": "Net 30",
    "line_items": [
      {
        "description": "Ergonomic Chairs",
        "quantity": 25.0,
        "unit_price": 300.0,
        "amount": 7500.0
      },
      {
        "description": "Desk Organizer",
        "quantity": 35.0,
        "unit_price": 45.0,
        "amount": 1575.0
      }
    ],
    "confidence_scores": {
      "invoice_number": 0.99,
      "total": 0.98
    }
  },
  "checks": [
    {
      "name": "check_vendor",
      "status": "pass",
      "outcome": null,
      "code": "VENDOR_MATCHED",
      "message": "Vendor 'Brightline Technologies' matched active vendor 'Brightline Technologies' (VEND-002)",
      "details": {"vendor_id": "VEND-002"}
    },
    {
      "name": "check_duplicate",
      "status": "pass",
      "outcome": null,
      "code": "DUPLICATE_NONE",
      "message": "No duplicate found",
      "details": {}
    },
    {
      "name": "match_po",
      "status": "pass",
      "outcome": null,
      "code": "PO_MATCHED",
      "message": "PO PO-2026-1002 matched from invoice reference",
      "details": {"po_id": "PO-2026-1002"}
    },
    {
      "name": "check_amounts",
      "status": "warning",
      "outcome": "REVIEW",
      "code": "LINE_VARIANCE",
      "message": "Line item unit price variance exceeds 10% (Desk Organizer: invoice $45.00 vs PO $35.00, variance 28.6%)",
      "details": {"line": "Desk Organizer", "variance_pct": 28.6}
    }
  ],
  "explanation": "Invoice INV-2026-0889 from Brightline Technologies has been flagged for REVIEW due to a 28.6% price variance on line item 'Desk Organizer' ($45.00 invoiced vs $35.00 on PO-2026-1002).",
  "explanation_source": "llm",
  "email_draft": "Subject: Price Variance on Invoice INV-2026-0889\n\nDear Brightline Technologies,\n\nWe noticed a unit price variance of 28.6% on 'Desk Organizer'...",
  "events_count": 20,
  "created_at": "2026-11-28T16:48:26.157782Z",
  "finished_at": "2026-11-28T16:48:27.422771Z",
  "processing_ms": 1264
}
```

---

### 3.6 Stream Stage Events (Polling)
```http
GET /api/invoices/{id}/events?after_seq=0
```
Returns all pipeline lifecycle events occurring strictly after sequence number `after_seq`. When polling every 500ms, client UI passes the maximum `seq` received so far.

#### Response (200 OK)
```json
{
  "invoice_id": "d3f1a645-e82f-4895-afc0-997ef0b82ee1",
  "invoice_status": "processing",
  "events": [
    {
      "seq": 1,
      "stage": "read_document",
      "status": "running",
      "message": "Reading document with text layer parsing (PyMuPDF)...",
      "details": {},
      "created_at": "2026-11-28T16:48:23.441200Z"
    },
    {
      "seq": 2,
      "stage": "read_document",
      "status": "passed",
      "message": "Extracted 1284 characters from 1 page(s) via text_layer",
      "details": {
        "method": "text_layer",
        "page_count": 1,
        "char_count": 1284
      },
      "created_at": "2026-11-28T16:48:23.468310Z"
    }
  ]
}
```

---

### 3.7 Download Original File
```http
GET /api/invoices/{id}/file
```
Returns the original binary file with proper `Content-Type` (`application/pdf`, `image/png`, etc.) and `Content-Disposition: inline; filename="..."`.

---

### 3.8 Samples & Demo Processing
```http
GET /api/samples
```
Lists pre-packaged sample files available in `backend/samples/`.

#### Response (200 OK)
```json
{
  "samples": [
    {
      "filename": "01_inv_northwind_clean.pdf",
      "size_bytes": 48214,
      "expected_decision": "APPROVE",
      "scenario": "Clean 3-way match, exact totals"
    },
    {
      "filename": "02_inv_brightline_variance.pdf",
      "size_bytes": 49012,
      "expected_decision": "REVIEW",
      "scenario": "Price variance >10% on line item"
    }
  ]
}
```

```http
POST /api/samples/{filename}/process
```
Loads the specified sample file directly from disk and submits it to the pipeline. Returns `202 Accepted` with the created invoice object.

---

### 3.9 Dashboard Summary
```http
GET /api/dashboard/summary
```
Aggregated AP overview metrics: total counts, decision breakdown, final statuses, pending review count, human overrides count, auto-approve rate, and top rejection reasons.

#### Response (200 OK)
```json
{
  "total_invoices": 10,
  "total_processed": 10,
  "by_status": {
    "completed": 10
  },
  "by_decision": {
    "APPROVE": 4,
    "REVIEW": 2,
    "HOLD": 1,
    "REJECT": 3
  },
  "by_final_status": {
    "APPROVED": 5,
    "PENDING_REVIEW": 0,
    "ON_HOLD": 1,
    "REJECTED": 4
  },
  "by_outcome": {
    "APPROVED": 5,
    "PENDING_REVIEW": 0,
    "ON_HOLD": 1,
    "REJECTED": 4
  },
  "pending_review_count": 0,
  "human_overrides": 2,
  "human": {
    "pending_review": 0,
    "reviewed_approved": 1,
    "reviewed_rejected": 1,
    "total_reviewed": 2
  },
  "amounts": {
    "auto_approved_amount": 50312.0,
    "human_approved_amount": 8962.5
  },
  "auto_approve_rate": 0.4,
  "stp_rate": 40.0,
  "effective_approval_rate": 0.5,
  "avg_processing_ms": 1850.0,
  "avg_processing_seconds": 1.85,
  "est_minutes_saved": 40,
  "manual_minutes_per_invoice": 8,
  "current_stp_streak": 2,
  "best_streak": 3,
  "exceptions": {
    "duplicate": 1,
    "vendor_unknown_blocked": 1,
    "po_mismatch": 1,
    "po_not_found": 0,
    "amount_variance": 1,
    "tax_or_line_mismatch": 0,
    "missing_fields": 0,
    "low_confidence": 0,
    "processing_error": 0
  },
  "achievements": [
    {
      "key": "first_stp",
      "label": "First STP",
      "description": "First invoice auto-approved straight-through",
      "unlocked": true
    }
  ],
  "total_amount_by_decision": {
    "APPROVE": 50312.0,
    "REVIEW": 18562.5,
    "HOLD": 2000.0,
    "REJECT": 31812.0
  },
  "total_amount_by_outcome": {
    "APPROVED": 59274.5,
    "PENDING_REVIEW": 0.0,
    "ON_HOLD": 2000.0,
    "REJECTED": 41412.0
  },
  "top_reasons": [
    {
      "code": "DUPLICATE",
      "count": 1
    },
    {
      "code": "VENDOR_UNKNOWN",
      "count": 1
    },
    {
      "code": "PO_EXCEEDED",
      "count": 1
    }
  ],
  "recent_invoices": [...],
  "recent_reviews": [
    {
      "id": "c98d076e-5099-43e6-87be-50ea53b83773",
      "invoice_number": "BL-88317",
      "vendor_id": "V002",
      "vendor_name": "Brightline Logistics LLC",
      "total": 8962.5,
      "currency": "USD",
      "machine_decision": "REVIEW",
      "review_action": "APPROVED",
      "reviewed_by": "ops-manager",
      "review_note": "Price variance accepted per manager approval.",
      "reviewed_at": "2026-11-28T18:32:00.123456Z"
    }
  ]
}
```

---

### 3.10 Human Review Centre
```http
POST /api/invoices/{id}/review
```
Allows an AP reviewer to manually approve or reject an invoice whose `final_status == "PENDING_REVIEW"`.
All review operations run under the server pipeline lock in a single database transaction.

#### Concurrency Behavior
- Concurrent review calls or uploads serialize cleanly across requests via server-side locking (`_pipeline_lock`).
- When a lock is held, incoming review requests wait for the transaction to complete rather than raising unhandled errors.

#### Request Body
```json
{
  "action": "approve",
  "reviewer": "ops-manager",
  "note": "Price variance accepted per manager approval."
}
```
*Fields:*
- `action` (string, required): Either `"approve"` or `"reject"`.
- `reviewer` (string, required): Reviewer identifier (2–60 characters, trimmed).
- `note` (string, optional/required): Required when action is `"reject"`, optional when action is `"approve"`, max 500 characters.

#### Approve Action Behavior
- Transitions `final_status` from `"PENDING_REVIEW"` to `"APPROVED"`.
- Machine decision (`decision`) remains unchanged (`REVIEW`).
- Consumes PO balance against the purchase order. If approving the invoice would cause the cumulative approved total on that PO to exceed the allowed balance (factoring in the 5% variance threshold), returns `409 Conflict` with `"insufficient PO balance"`.
- Appends a `"human_review"` event to `stage_events`.

#### Reject Action Behavior
- Transitions `final_status` from `"PENDING_REVIEW"` to `"REJECTED"`.
- Machine decision (`decision`) remains unchanged (`REVIEW`).
- Does not consume PO balance.
- Appends a `"human_review"` event to `stage_events`.

#### Response (200 OK)
```json
{
  "status": "ok",
  "invoice_id": "c98d076e-5099-43e6-87be-50ea53b83773",
  "decision": "REVIEW",
  "final_status": "APPROVED",
  "reviewed_by": "ops-manager",
  "reviewed_at": "2026-11-28T18:32:00.123456Z",
  "review_action": "approve",
  "review_note": "Price variance accepted per manager approval."
}
```

#### Error Responses
- **404 Not Found**: Invoice ID does not exist.
- **409 Conflict**:
  - Invoice is not in `PENDING_REVIEW` status (e.g. already approved/rejected, or in `ON_HOLD`).
  ```json
  {
    "detail": {
      "error": "Invoice cannot be reviewed in status 'APPROVED'. Allowed only when final_status is 'PENDING_REVIEW'.",
      "current_status": "APPROVED"
    }
  }
  ```
  - Insufficient PO balance:
  ```json
  {
    "detail": {
      "error": "insufficient PO balance: remaining balance is $250.00, but invoice requires $300.00.",
      "current_status": "PENDING_REVIEW",
      "po_number": "PO-2026-1002",
      "remaining_balance": 250.0
    }
  }
  ```
- **422 Unprocessable Entity**: Invalid action (must be `"approve"` or `"reject"`), missing/invalid `reviewer` (must be 2–60 chars), note exceeding 500 chars, or empty/missing note when rejecting.

---

### 3.10.1 List Human Reviews
```http
GET /api/reviews?action=&limit=50&offset=0
```
Returns human-reviewed invoices ordered newest first by `reviewed_at`.

Query parameters:
- `action` (optional): Filter by `"APPROVED"` or `"REJECTED"`.
- `limit` (integer, default 50, max 200).
- `offset` (integer, default 0).

#### Response (200 OK)
```json
{
  "items": [
    {
      "id": "c98d076e-5099-43e6-87be-50ea53b83773",
      "filename": "02_inv_brightline_variance.pdf",
      "po_number": "PO-2026-1002",
      "invoice_number": "BL-88317",
      "vendor_id": "V002",
      "vendor_name": "Brightline Logistics LLC",
      "total": 8962.5,
      "currency": "USD",
      "machine_decision": "REVIEW",
      "review_action": "APPROVED",
      "reviewed_by": "ops-manager",
      "review_note": "Price variance accepted per manager approval.",
      "reviewed_at": "2026-11-28T18:32:00.123456Z"
    }
  ],
  "total": 1
}
```

---

### 3.11 Admin Reset
```http
POST /api/admin/reset
```
Clears all processed invoices, stage events, and human reviews. Preserves reference data (vendors, purchase orders, PO lines) and LLM extraction cache. If running in SQLite and reference tables are empty, it auto-seeds them.

#### Response (200 OK)
```json
{
  "status": "ok",
  "message": "Demo invoice data reset successfully. Reference vendors and POs preserved."
}
```
