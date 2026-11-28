"""Pipeline runner and execution coordinator."""
from __future__ import annotations

import hashlib
import logging
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import Invoice, ReviewAction, StageEvent
from app.pipeline.event_writer import EventWriter
from app.pipeline.graph import PipelineDependencies, build_graph
from app.pipeline.types import Decision

logger = logging.getLogger(__name__)

# Enforce 1-by-1 invoice processing order across threads/background tasks
_pipeline_lock = threading.Lock()

ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg"}
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB


def create_invoice(
    session: Session,
    filename: str,
    content_type: Optional[str],
    file_bytes: bytes,
) -> Invoice:
    """Validate file metadata and store a newly queued invoice row."""
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported media type '{ext}'. Allowed types: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    if not file_bytes or len(file_bytes) == 0:
        raise HTTPException(
            status_code=400,
            detail="Uploaded file is empty (0 bytes). Please upload a valid document.",
        )

    if len(file_bytes) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"File too large ({len(file_bytes)} bytes). Maximum allowed size is {MAX_FILE_SIZE_BYTES} bytes (10MB).",
        )

    file_hash = hashlib.sha256(file_bytes).hexdigest()

    invoice = Invoice(
        filename=filename,
        file_hash=file_hash,
        file_bytes=file_bytes,
        status="queued",
        created_at=datetime.now(timezone.utc),
    )
    session.add(invoice)
    session.commit()
    session.refresh(invoice)
    return invoice


def run_pipeline(
    invoice_id: str,
    deps: Optional[PipelineDependencies] = None,
) -> dict[str, Any]:
    """Execute the pipeline for a single invoice under a lock to enforce 1-by-1 processing.
    
    Guarantees status is updated from 'queued' -> 'processing' -> 'completed'.
    """
    session_factory = deps.session_factory if (deps and deps.session_factory) else SessionLocal

    # Determine if synchronous event writer should be used (e.g. in tests using SQLite)
    sync_mode = False
    try:
        from app.database import engine
        if engine.dialect.name == "sqlite":
            sync_mode = True
    except Exception:
        pass

    if deps and deps.event_writer is not None:
        writer = deps.event_writer
        owns_writer = False
    else:
        writer = EventWriter(session_factory=session_factory, sync_mode=sync_mode)
        owns_writer = True
        if deps is None:
            deps = PipelineDependencies(session_factory=session_factory, event_writer=writer)
        else:
            deps.event_writer = writer

    with _pipeline_lock:
        with session_factory() as session:
            inv = session.get(Invoice, invoice_id)
            if not inv:
                logger.error(f"Cannot run pipeline: Invoice {invoice_id} not found in database.")
                if owns_writer:
                    writer.close()
                return {"error": f"Invoice {invoice_id} not found", "invoice_id": invoice_id}
            inv.status = "processing"
            session.commit()

        try:
            graph = build_graph(deps)
            result = graph.invoke({"invoice_id": invoice_id})
            return result
        except Exception as e:
            logger.exception(f"Unhandled error in pipeline execution for invoice {invoice_id}: {e}")
            with session_factory() as session:
                inv = session.get(Invoice, invoice_id)
                if inv and inv.status == "processing":
                    inv.status = "completed"
                    inv.decision = Decision.HOLD.value
                    inv.final_status = "ON_HOLD"
                    inv.error = f"Pipeline execution error: {e}"
                    inv.finished_at = datetime.now(timezone.utc)
                    session.commit()
            return {"error": str(e), "invoice_id": invoice_id}
        finally:
            if owns_writer:
                try:
                    writer.flush()
                except Exception as ex:
                    logger.warning(f"Error flushing event writer: {ex}")
                finally:
                    writer.close()


def reset_demo_data(session: Session) -> None:
    """Clear all processed invoice data, review actions, and stage events.
    
    Retains reference data (Vendors, Purchase Orders, PO Lines) and LLM ExtractionCache.
    If reference data is missing (e.g. in fresh SQLite demo mode), auto-seeds it.
    """
    session.execute(delete(ReviewAction))
    session.execute(delete(StageEvent))
    session.execute(delete(Invoice))
    session.commit()

    from app.models import Vendor
    if session.query(Vendor).count() == 0:
        from scripts.seed_db import _seed_reference_data
        _seed_reference_data(session)
