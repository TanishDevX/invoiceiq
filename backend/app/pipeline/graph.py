"""LangGraph invoice processing pipeline.

Stages:
  read_document -> extract_fields -> validate_fields
    -> [conditional: if critical missing -> decide]
    -> check_vendor -> check_duplicate -> match_po -> check_amounts
    -> decide -> explain -> save_result
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Optional, TypedDict

from langgraph.graph import END, StateGraph
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import Invoice, StageEvent
from app.pipeline.event_writer import EventWriter
from app.pipeline.checks import (
    check_amounts,
    check_duplicate,
    check_vendor,
    match_po,
    validate_fields,
)
from app.pipeline.decide import decide
from app.pipeline.explain import build_email_draft, deterministic_explanation, explain
from app.pipeline.ingest import ExtractedDocument, extract_document
from app.pipeline.persist import persist_result
from app.pipeline.types import CheckResult, Decision, DecisionResult, ReasonItem
from app.schemas import InvoiceData

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Pipeline State
# ---------------------------------------------------------------------------

class PipelineState(TypedDict, total=False):
    invoice_id: str
    filename: str
    file_bytes: Optional[bytes]
    doc: Optional[ExtractedDocument]
    data: Optional[InvoiceData]
    checks: list[CheckResult]
    vendor_id: Optional[str]
    po_id: Optional[str]
    po_inferred: bool
    decision: Optional[DecisionResult]
    explanation: Optional[str]
    explanation_source: Optional[str]
    email_draft: Optional[str]
    error: Optional[str]
    unreadable: bool
    critical_missing: bool
    event_seq: int


@dataclass
class PipelineDependencies:
    session_factory: Callable[[], Session] = SessionLocal
    ingest_fn: Optional[Callable[[Any, str], ExtractedDocument]] = None
    extract_fn: Optional[Callable[..., Any]] = None
    extractor: Optional[Callable[..., Any]] = None  # alias
    explain_fn: Optional[Callable[..., Any]] = None
    explainer: Optional[Callable[..., Any]] = None  # alias
    stage_min_delay_ms: int = 0
    slow_ms: int = 0  # alias
    event_writer: Optional[EventWriter] = None
    use_llm_explain: bool = True


# ---------------------------------------------------------------------------
# Helper: commit individual stage event
# ---------------------------------------------------------------------------

def _commit_event(
    session_factory: Callable[[], Session],
    invoice_id: str,
    stage: str,
    status: str,
    message: str,
    detail: Optional[dict[str, Any]] = None,
    seq: Optional[int] = None,
    writer: Optional[EventWriter] = None,
) -> None:
    """Commit or enqueue a single StageEvent."""
    if writer is not None:
        writer.enqueue(
            invoice_id=invoice_id,
            stage=stage,
            status=status,
            message=message,
            detail=detail,
            seq=seq,
        )
        return

    with session_factory() as session:
        # If seq is not explicitly passed, query current max seq
        if seq is None:
            count = session.query(StageEvent).filter(StageEvent.invoice_id == invoice_id).count()
            seq = count + 1

        now = datetime.now(timezone.utc)
        event = StageEvent(
            invoice_id=invoice_id,
            seq=seq,
            stage=stage,
            status=status,
            message=message[:500] if message else "",
            detail=detail or {},
            started_at=now,
            ended_at=now if status != "running" else None,
        )
        session.add(event)
        session.commit()


# ---------------------------------------------------------------------------
# Graph Builder
# ---------------------------------------------------------------------------

def build_graph(deps: Optional[PipelineDependencies] = None):
    if deps is None:
        deps = PipelineDependencies()

    session_factory = deps.session_factory
    event_writer = deps.event_writer

    def emit_event(inv_id: str, stage: str, status: str, msg: str, detail: Optional[dict[str, Any]] = None, seq: Optional[int] = None) -> None:
        _commit_event(session_factory, inv_id, stage, status, msg, detail=detail, seq=seq, writer=event_writer)

    # 1. read_document
    def read_document_node(state: PipelineState) -> dict:
        invoice_id = state["invoice_id"]
        seq = state.get("event_seq", 0) + 1
        emit_event(invoice_id, "read_document", "running", "Ingesting document text...", seq=seq)
        delay_ms = deps.slow_ms or deps.stage_min_delay_ms
        if delay_ms > 0:
            time.sleep(delay_ms / 1000.0)

        # Retrieve file_bytes from DB or state
        file_bytes = state.get("file_bytes")
        filename = state.get("filename", "invoice.pdf")
        if not file_bytes:
            with session_factory() as session:
                inv = session.get(Invoice, invoice_id)
                if inv and inv.file_bytes:
                    file_bytes = inv.file_bytes
                    filename = inv.filename or filename

        try:
            if deps.ingest_fn:
                doc = deps.ingest_fn(file_bytes or b"", filename)
            else:
                if not file_bytes:
                    raise ValueError("No document bytes found for ingestion.")
                doc = extract_document(file_bytes, filename)

            if not doc.text or not doc.text.strip():
                seq += 1
                emit_event(
                    invoice_id,
                    "read_document",
                    "failed",
                    "Document contains no readable text.",
                    {"method": doc.method, "chars": doc.char_count, "pages": doc.page_count},
                    seq=seq,
                )
                return {"doc": doc, "unreadable": True, "event_seq": seq}

            seq += 1
            emit_event(
                invoice_id,
                "read_document",
                "passed",
                f"Document read successfully via {doc.method} ({doc.char_count} chars, {doc.page_count} page(s)).",
                {
                    "method": doc.method,
                    "pages": doc.page_count,
                    "chars": doc.char_count,
                    "ocr_confidence": doc.ocr_confidence,
                    "file_hash": doc.file_hash,
                },
                seq=seq,
            )
            return {"doc": doc, "unreadable": False, "event_seq": seq}
        except Exception as e:
            logger.warning(f"read_document error on invoice {invoice_id}: {e}")
            seq += 1
            emit_event(
                invoice_id,
                "read_document",
                "failed",
                f"Failed to read document: {str(e)[:200]}",
                {"error": str(e)[:200]},
                seq=seq,
            )
            return {"unreadable": True, "error": f"read_document failed: {str(e)[:200]}", "event_seq": seq}

    # 2. extract_fields
    def extract_fields_node(state: PipelineState) -> dict:
        invoice_id = state["invoice_id"]
        seq = state.get("event_seq", 0) + 1
        emit_event(invoice_id, "extract_fields", "running", "Extracting fields via LLM/Cache...", seq=seq)
        delay_ms = deps.slow_ms or deps.stage_min_delay_ms
        if delay_ms > 0:
            time.sleep(delay_ms / 1000.0)

        doc = state.get("doc")
        if not doc:
            seq += 1
            emit_event(invoice_id, "extract_fields", "failed", "No document available.", seq=seq)
            return {"error": "extract_fields failed: no document", "event_seq": seq}

        try:
            extract_fn = deps.extract_fn or deps.extractor
            if extract_fn:
                with session_factory() as session:
                    try:
                        ext_res = extract_fn(doc, session, True)
                    except TypeError:
                        ext_res = extract_fn(session, doc.file_hash, doc.text)
                if isinstance(ext_res, tuple):
                    inv_data = ext_res[0]
                    model_used = ext_res[1] if len(ext_res) > 1 else "mock"
                    from_cache = ext_res[2] if len(ext_res) > 2 else False
                    strategy = "mock"
                    latency_ms = 0
                elif hasattr(ext_res, "data"):
                    inv_data = ext_res.data
                    model_used = ext_res.model_used
                    from_cache = ext_res.from_cache
                    strategy = getattr(ext_res, "strategy", "llm")
                    latency_ms = getattr(ext_res, "latency_ms", 0)
                else:
                    inv_data = ext_res
                    model_used = "mock"
                    from_cache = False
                    strategy = "mock"
                    latency_ms = 0
            else:
                from app.pipeline.extract_fields import extract_with_cache
                with session_factory() as session:
                    ext_res = extract_with_cache(session, doc.file_hash, doc.text, use_cache=True)
                inv_data = ext_res.data
                model_used = ext_res.model_used
                from_cache = ext_res.from_cache
                strategy = ext_res.strategy
                latency_ms = ext_res.latency_ms

            seq += 1
            emit_event(
                invoice_id,
                "extract_fields",
                "passed",
                f"Fields extracted ({model_used}, from_cache={from_cache}, {latency_ms}ms).",
                {
                    "model": model_used,
                    "strategy": strategy,
                    "cache_hit": from_cache,
                    "latency_ms": latency_ms,
                    "vendor_name": inv_data.vendor_name,
                    "invoice_number": inv_data.invoice_number,
                    "total": inv_data.total,
                },
                seq=seq,
            )
            return {"data": inv_data, "event_seq": seq}
        except Exception as e:
            logger.warning(f"extract_fields error on invoice {invoice_id}: {e}")
            seq += 1
            emit_event(
                invoice_id,
                "extract_fields",
                "failed",
                f"Extraction failed: {str(e)[:200]}",
                {"error": str(e)[:200]},
                seq=seq,
            )
            return {"error": f"extract_fields failed: {str(e)[:200]}", "event_seq": seq}

    # 3. validate_fields
    def validate_fields_node(state: PipelineState) -> dict:
        invoice_id = state["invoice_id"]
        seq = state.get("event_seq", 0) + 1
        emit_event(invoice_id, "validate_fields", "running", "Validating critical fields and confidence...", seq=seq)
        delay_ms = deps.slow_ms or deps.stage_min_delay_ms
        if delay_ms > 0:
            time.sleep(delay_ms / 1000.0)

        data = state.get("data")
        if not data:
            chk = CheckResult(
                name="validate_fields",
                status="failed",
                outcome=Decision.HOLD,
                code="MISSING_CRITICAL",
                message="No extracted data to validate.",
                details={"missing": ["all"]},
            )
            seq += 1
            emit_event(invoice_id, "validate_fields", "failed", chk.message, chk.details, seq=seq)
            return {"checks": [chk], "critical_missing": True, "event_seq": seq}

        chk = validate_fields(data)
        event_status = "passed" if chk.status == "pass" else chk.status
        seq += 1
        emit_event(invoice_id, "validate_fields", event_status, chk.message, chk.details, seq=seq)

        is_critical_missing = (chk.status == "failed" and chk.outcome == Decision.HOLD)
        return {"checks": [chk], "critical_missing": is_critical_missing, "event_seq": seq}

    # 4. check_vendor
    def check_vendor_node(state: PipelineState) -> dict:
        invoice_id = state["invoice_id"]
        seq = state.get("event_seq", 0) + 1
        emit_event(invoice_id, "check_vendor", "running", "Checking vendor in master list...", seq=seq)
        delay_ms = deps.slow_ms or deps.stage_min_delay_ms
        if delay_ms > 0:
            time.sleep(delay_ms / 1000.0)

        data = state.get("data")
        checks = list(state.get("checks", []))

        with session_factory() as session:
            chk, vendor = check_vendor(session, data)

        checks.append(chk)
        event_status = "passed" if chk.status == "pass" else chk.status
        seq += 1
        emit_event(invoice_id, "check_vendor", event_status, chk.message, chk.details, seq=seq)
        return {"checks": checks, "vendor_id": vendor.id if vendor else None, "event_seq": seq}

    # 5. check_duplicate
    def check_duplicate_node(state: PipelineState) -> dict:
        invoice_id = state["invoice_id"]
        seq = state.get("event_seq", 0) + 1
        emit_event(invoice_id, "check_duplicate", "running", "Checking for duplicate invoices...", seq=seq)
        delay_ms = deps.slow_ms or deps.stage_min_delay_ms
        if delay_ms > 0:
            time.sleep(delay_ms / 1000.0)

        data = state.get("data")
        checks = list(state.get("checks", []))
        vendor_id = state.get("vendor_id")

        with session_factory() as session:
            from app.models import Vendor
            vendor = session.get(Vendor, vendor_id) if vendor_id else None
            chk = check_duplicate(session, data, vendor, exclude_invoice_id=invoice_id)

        checks.append(chk)
        event_status = "passed" if chk.status == "pass" else chk.status
        seq += 1
        emit_event(invoice_id, "check_duplicate", event_status, chk.message, chk.details, seq=seq)
        return {"checks": checks, "event_seq": seq}

    # 6. match_po
    def match_po_node(state: PipelineState) -> dict:
        invoice_id = state["invoice_id"]
        seq = state.get("event_seq", 0) + 1
        emit_event(invoice_id, "match_po", "running", "Matching or inferring purchase order...", seq=seq)
        delay_ms = deps.slow_ms or deps.stage_min_delay_ms
        if delay_ms > 0:
            time.sleep(delay_ms / 1000.0)

        data = state.get("data")
        checks = list(state.get("checks", []))
        vendor_id = state.get("vendor_id")

        with session_factory() as session:
            from app.models import Vendor
            vendor = session.get(Vendor, vendor_id) if vendor_id else None
            chk, po, po_inferred = match_po(session, data, vendor)

        checks.append(chk)
        event_status = "passed" if chk.status == "pass" else chk.status
        seq += 1
        emit_event(invoice_id, "match_po", event_status, chk.message, chk.details, seq=seq)
        return {
            "checks": checks,
            "po_id": po.po_number if po else None,
            "po_inferred": po_inferred,
            "event_seq": seq,
        }

    # 7. check_amounts
    def check_amounts_node(state: PipelineState) -> dict:
        invoice_id = state["invoice_id"]
        seq = state.get("event_seq", 0) + 1
        emit_event(invoice_id, "check_amounts", "running", "Checking line math, currency, and PO variance...", seq=seq)
        delay_ms = deps.slow_ms or deps.stage_min_delay_ms
        if delay_ms > 0:
            time.sleep(delay_ms / 1000.0)

        data = state.get("data")
        checks = list(state.get("checks", []))
        vendor_id = state.get("vendor_id")
        po_id = state.get("po_id")

        # Determine if duplicate check failed
        dup_failed = any(c.name == "check_duplicate" and c.status == "failed" and c.code == "DUPLICATE" for c in checks)

        with session_factory() as session:
            from app.models import PurchaseOrder, Vendor
            vendor = session.get(Vendor, vendor_id) if vendor_id else None
            po = session.get(PurchaseOrder, po_id) if po_id else None
            amount_checks = check_amounts(
                session=session,
                data=data,
                po=po,
                vendor=vendor,
                current_invoice_id=invoice_id,
                duplicate_failed=dup_failed,
            )

        checks.extend(amount_checks)
        has_failed = any(c.status == "failed" for c in amount_checks)
        has_warning = any(c.status == "warning" for c in amount_checks)
        stage_status = "failed" if has_failed else ("warning" if has_warning else "passed")
        summary_msg = "; ".join(c.message for c in amount_checks if c.message) or "Amounts and variance checked."
        seq += 1
        emit_event(
            invoice_id,
            "check_amounts",
            stage_status,
            summary_msg,
            {"checks": [c.name for c in amount_checks]},
            seq=seq,
        )

        return {"checks": checks, "event_seq": seq}

    # 8. decide
    def decide_node(state: PipelineState) -> dict:
        invoice_id = state["invoice_id"]
        seq = state.get("event_seq", 0)
        checks = list(state.get("checks", []))
        critical_missing = state.get("critical_missing", False)
        error = state.get("error")

        if state.get("unreadable"):
            chk = CheckResult(
                name="read_document",
                status="failed",
                outcome=Decision.HOLD,
                code="UNREADABLE",
                message="Document could not be ingested or contains no text.",
                details={},
            )
            checks.append(chk)
            # Commit skipped events for stages between read_document and decide BEFORE decide: running
            skipped_stages = ["extract_fields", "validate_fields", "check_vendor", "check_duplicate", "match_po", "check_amounts"]
            for sname in skipped_stages:
                seq += 1
                emit_event(invoice_id, sname, "skipped", "Skipped: document is unreadable.", seq=seq)
            dec_result = DecisionResult(
                decision=Decision.HOLD,
                reasons=[ReasonItem(code="UNREADABLE", message=chk.message, severity=Decision.HOLD.value)],
                triggered_by=["read_document"],
            )
        elif critical_missing:
            # Commit skipped events for stages between validate_fields and decide BEFORE decide: running
            skipped_stages = ["check_vendor", "check_duplicate", "match_po", "check_amounts"]
            for sname in skipped_stages:
                seq += 1
                emit_event(invoice_id, sname, "skipped", "Skipped: critical fields missing.", seq=seq)
            for sub_name in ["check_vendor", "check_duplicate", "match_po", "amount_math", "currency", "po_variance"]:
                chk = CheckResult(
                    name=sub_name,
                    status="skipped",
                    outcome=None,
                    code=None,
                    message="Skipped because critical fields are missing.",
                    details={},
                )
                checks.append(chk)
            dec_result = decide(checks, critical_missing=True)
            dec_result.po_id = state.get("po_id")
            dec_result.po_inferred = state.get("po_inferred", False)
        elif error:
            dec_result = DecisionResult(
                decision=Decision.HOLD,
                reasons=[
                    ReasonItem(
                        code="PROCESSING_ERROR",
                        message=f"Pipeline error during processing: {error}",
                        severity=Decision.HOLD.value,
                    )
                ],
                triggered_by=["system_error"],
                po_id=state.get("po_id"),
                po_inferred=state.get("po_inferred", False),
            )
        else:
            dec_result = decide(checks, critical_missing=False)
            dec_result.po_id = state.get("po_id")
            dec_result.po_inferred = state.get("po_inferred", False)

        # Now emit decide: running
        seq += 1
        emit_event(invoice_id, "decide", "running", "Synthesising business decision...", seq=seq)
        delay_ms = deps.slow_ms or deps.stage_min_delay_ms
        if delay_ms > 0:
            time.sleep(delay_ms / 1000.0)

        # Then emit decide: passed
        seq += 1
        emit_event(
            invoice_id,
            "decide",
            "passed",
            f"Decision: {dec_result.decision.value} (reasons: {len(dec_result.reasons)}).",
            {
                "decision": dec_result.decision.value,
                "reason_codes": [r.code for r in dec_result.reasons],
            },
            seq=seq,
        )
        return {"decision": dec_result, "checks": checks, "event_seq": seq}

    # 9. explain
    def explain_node(state: PipelineState) -> dict:
        invoice_id = state["invoice_id"]
        seq = state.get("event_seq", 0) + 1
        emit_event(invoice_id, "explain", "running", "Generating explanation and vendor email...", seq=seq)
        delay_ms = deps.slow_ms or deps.stage_min_delay_ms
        if delay_ms > 0:
            time.sleep(delay_ms / 1000.0)

        data = state.get("data")
        decision_res = state.get("decision")
        checks = state.get("checks", [])
        error = state.get("error")

        if not data:
            # Fallback data if extraction never happened
            from app.schemas import InvoiceData
            data = InvoiceData()

        explain_fn = deps.explain_fn or deps.explainer
        if error or not decision_res:
            exp_text = f"Invoice processing encountered an error: {error}. Placed on hold for manual review."
            source = "template"
            email_draft = None
        elif explain_fn:
            try:
                res = explain_fn(data, decision_res, checks, True)
            except TypeError:
                res = explain_fn(data, decision_res)
            if isinstance(res, tuple):
                exp_text, source = res
            else:
                exp_text = res
                source = "custom"
            email_draft = build_email_draft(data, decision_res)
        else:
            exp_text, source = explain(data, decision_res, checks, use_llm=deps.use_llm_explain)
            email_draft = build_email_draft(data, decision_res)

        seq += 1
        emit_event(
            invoice_id,
            "explain",
            "passed",
            f"Explanation generated via {source}.",
            {"source": source, "has_email_draft": bool(email_draft)},
            seq=seq,
        )
        return {
            "explanation": exp_text,
            "explanation_source": source,
            "email_draft": email_draft,
            "event_seq": seq,
        }

    # 10. save_result
    def save_result_node(state: PipelineState) -> dict:
        invoice_id = state["invoice_id"]
        seq = state.get("event_seq", 0) + 1
        emit_event(invoice_id, "save_result", "running", "Persisting invoice record to database...", seq=seq)
        delay_ms = deps.slow_ms or deps.stage_min_delay_ms
        if delay_ms > 0:
            time.sleep(delay_ms / 1000.0)

        with session_factory() as session:
            persist_result(session, invoice_id, state)

        decision_res = state.get("decision")
        final_stat = "APPROVED" if (decision_res and decision_res.decision == Decision.APPROVE) else "PENDING_REVIEW"
        if decision_res:
            if decision_res.decision == Decision.REJECT:
                final_stat = "REJECTED"
            elif decision_res.decision == Decision.HOLD:
                final_stat = "ON_HOLD"

        seq += 1
        emit_event(
            invoice_id,
            "save_result",
            "passed",
            f"Result persisted with final status {final_stat}.",
            {"final_status": final_stat},
            seq=seq,
        )
        return {"event_seq": seq}


    # Build Graph
    workflow = StateGraph(PipelineState)

    workflow.add_node("read_document", read_document_node)
    workflow.add_node("extract_fields", extract_fields_node)
    workflow.add_node("validate_fields", validate_fields_node)
    workflow.add_node("check_vendor", check_vendor_node)
    workflow.add_node("check_duplicate", check_duplicate_node)
    workflow.add_node("match_po", match_po_node)
    workflow.add_node("check_amounts", check_amounts_node)
    workflow.add_node("decide", decide_node)
    workflow.add_node("explain", explain_node)
    workflow.add_node("save_result", save_result_node)

    # Entry
    workflow.set_entry_point("read_document")

    # Condition 1: after read_document
    def after_read_document(state: PipelineState) -> str:
        if state.get("unreadable") or state.get("error"):
            return "decide"
        return "extract_fields"

    workflow.add_conditional_edges(
        "read_document",
        after_read_document,
        {"decide": "decide", "extract_fields": "extract_fields"},
    )

    # Condition after extract_fields: if error -> decide
    def after_extract_fields(state: PipelineState) -> str:
        if state.get("error"):
            return "decide"
        return "validate_fields"

    workflow.add_conditional_edges(
        "extract_fields",
        after_extract_fields,
        {"decide": "decide", "validate_fields": "validate_fields"},
    )

    # Condition 2: after validate_fields
    def after_validate_fields(state: PipelineState) -> str:
        if state.get("critical_missing") or state.get("error"):
            return "decide"
        return "check_vendor"

    workflow.add_conditional_edges(
        "validate_fields",
        after_validate_fields,
        {"decide": "decide", "check_vendor": "check_vendor"},
    )

    # Normal linear flow through checks
    workflow.add_edge("check_vendor", "check_duplicate")
    workflow.add_edge("check_duplicate", "match_po")
    workflow.add_edge("match_po", "check_amounts")
    workflow.add_edge("check_amounts", "decide")

    # Decide -> Explain -> Save -> END
    workflow.add_edge("decide", "explain")
    workflow.add_edge("explain", "save_result")
    workflow.add_edge("save_result", END)

    return workflow.compile()
