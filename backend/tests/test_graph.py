"""Unit and integration tests for the LangGraph decision pipeline."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models import Invoice, StageEvent
from app.pipeline.graph import PipelineDependencies, build_graph
from app.pipeline.ingest import ExtractedDocument
from app.pipeline.types import Decision
from app.schemas import FieldConfidence, InvoiceData, LineItem
from scripts.seed_db import _seed_reference_data


@pytest.fixture
def graph_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    with session_factory() as s:
        _seed_reference_data(s)
    return session_factory


def _mock_doc() -> ExtractedDocument:
    return ExtractedDocument(
        text="Sample Invoice Text",
        method="text_layer",
        page_count=1,
        char_count=19,
        ocr_confidence=None,
        file_hash="test-hash-12345",
        warnings=[],
    )


def test_graph_full_flow_approve(graph_db):
    """Test standard 10-stage execution for a clean invoice resulting in APPROVE."""
    with graph_db() as s:
        inv = Invoice(
            filename="test_clean.pdf",
            file_hash="clean-hash-01",
            status="queued",
            created_at=datetime.now(timezone.utc),
        )
        s.add(inv)
        s.commit()
        inv_id = inv.id

    inv_data = InvoiceData(
        vendor_name="Northwind Office Supplies",
        invoice_number="INV-NW-9999",
        invoice_date="2026-03-01",
        po_reference="PO-2026-1001",
        currency="USD",
        total=12312.00,
        subtotal=11400.00,
        tax_amount=912.00,
        line_items=[],
        confidence=FieldConfidence(vendor_name=0.99, invoice_number=0.99, invoice_date=0.99, total=0.99),
    )

    deps = PipelineDependencies(
        session_factory=graph_db,
        stage_min_delay_ms=0,
        ingest_fn=lambda path_or_bytes, fname: _mock_doc(),
        extract_fn=lambda doc, session, use_cache=True: (inv_data, "mock-model", False),
        explain_fn=lambda facts, dec: ("All checks passed cleanly.", "mock_deterministic"),
    )

    graph = build_graph(deps)
    result = graph.invoke({"invoice_id": inv_id})

    assert result["decision"].decision == Decision.APPROVE, f"Reasons: {result['decision'].reasons}"
    assert result["explanation_source"] == "mock_deterministic"

    with graph_db() as s:
        db_inv = s.get(Invoice, inv_id)
        assert db_inv.status == "completed"
        assert db_inv.decision == "APPROVE"
        assert db_inv.final_status == "APPROVED"
        assert db_inv.invoice_number == "INV-NW-9999"

        events = s.scalars(select(StageEvent).where(StageEvent.invoice_id == inv_id).order_by(StageEvent.seq)).all()
        unique_stages = list(dict.fromkeys([e.stage for e in events]))
        expected_stages = [
            "read_document",
            "extract_fields",
            "validate_fields",
            "check_vendor",
            "check_duplicate",
            "match_po",
            "check_amounts",
            "decide",
            "explain",
            "save_result",
        ]
        assert unique_stages == expected_stages
        for ev in events:
            assert ev.status in ("passed", "warning", "running")


def test_graph_conditional_skip_missing_critical(graph_db):
    """Test that missing critical fields skips vendor, duplicate, PO, amounts checks and goes straight to decide."""
    with graph_db() as s:
        inv = Invoice(
            filename="missing_fields.pdf",
            file_hash="missing-hash-08",
            status="queued",
            created_at=datetime.now(timezone.utc),
        )
        s.add(inv)
        s.commit()
        inv_id = inv.id

    # Missing total, invoice_number, invoice_date
    inv_data = InvoiceData(
        vendor_name="Apex Logistics",
        invoice_number=None,
        invoice_date=None,
        total=None,
        confidence=FieldConfidence(vendor_name=0.8, invoice_number=0.0, invoice_date=0.0, total=0.0),
    )

    deps = PipelineDependencies(
        session_factory=graph_db,
        stage_min_delay_ms=0,
        ingest_fn=lambda p, fn: _mock_doc(),
        extract_fn=lambda doc, session, use_cache=True: (inv_data, "mock-model", False),
        explain_fn=lambda facts, dec: ("Invoice is missing critical fields.", "mock_deterministic"),
    )

    graph = build_graph(deps)
    result = graph.invoke({"invoice_id": inv_id})

    assert result["decision"].decision == Decision.HOLD
    reasons = [r.code for r in result["decision"].reasons]
    assert "MISSING_CRITICAL" in reasons

    with graph_db() as s:
        events = s.scalars(select(StageEvent).where(StageEvent.invoice_id == inv_id).order_by(StageEvent.seq)).all()
        event_map = {e.stage: e.status for e in events}
        # Skipped business stages must be logged as skipped
        assert event_map.get("check_vendor") == "skipped"
        assert event_map.get("check_duplicate") == "skipped"
        assert event_map.get("match_po") == "skipped"
        assert event_map.get("check_amounts") == "skipped"
        assert event_map.get("decide") in ("passed", "warning")
        assert event_map.get("save_result") == "passed"


def test_graph_unreadable_document_routes_to_hold(graph_db):
    """Test that an unreadable document (zero chars or corrupt) routes to decide with HOLD."""
    with graph_db() as s:
        inv = Invoice(
            filename="corrupt.pdf",
            file_hash="corrupt-hash-00",
            status="queued",
            created_at=datetime.now(timezone.utc),
        )
        s.add(inv)
        s.commit()
        inv_id = inv.id

    empty_doc = ExtractedDocument(
        text="",
        method="text_layer",
        page_count=0,
        char_count=0,
        ocr_confidence=None,
        file_hash="corrupt-hash-00",
        warnings=["No text extracted"],
    )

    deps = PipelineDependencies(
        session_factory=graph_db,
        stage_min_delay_ms=0,
        ingest_fn=lambda p, fn: empty_doc,
        explain_fn=lambda facts, dec: ("Unreadable document.", "mock_deterministic"),
    )

    graph = build_graph(deps)
    result = graph.invoke({"invoice_id": inv_id})

    assert result["decision"].decision == Decision.HOLD
    reasons = [r.code for r in result["decision"].reasons]
    assert "UNREADABLE" in reasons


def test_graph_duplicate_skips_variance_check(graph_db):
    """Test Part A1: if duplicate check fails, po_variance check must be skipped."""
    # First insert original invoice
    with graph_db() as s:
        orig = Invoice(
            filename="orig.pdf",
            file_hash="orig-hash",
            status="completed",
            decision="APPROVE",
            final_status="APPROVED",
            invoice_number="INV-DUP-1",
            invoice_number_norm="INVDUP1",
            total=1000.0,
            vendor_id="V001",
            created_at=datetime.now(timezone.utc),
        )
        s.add(orig)
        s.commit()

        # Second invoice with same number
        dup = Invoice(
            filename="dup.pdf",
            file_hash="dup-hash",
            status="queued",
            created_at=datetime.now(timezone.utc),
        )
        s.add(dup)
        s.commit()
        dup_id = dup.id

    inv_data = InvoiceData(
        vendor_name="Northwind Office Supplies",
        invoice_number="INV-DUP-1",
        invoice_date="2026-03-01",
        po_reference="PO-2026-1001",
        total=1000.0,
        confidence=FieldConfidence(vendor_name=1.0, invoice_number=1.0, invoice_date=1.0, total=1.0),
    )

    deps = PipelineDependencies(
        session_factory=graph_db,
        stage_min_delay_ms=0,
        ingest_fn=lambda p, fn: _mock_doc(),
        extract_fn=lambda doc, session, use_cache=True: (inv_data, "mock-model", False),
        explain_fn=lambda facts, dec: ("Duplicate invoice rejected.", "mock_deterministic"),
    )

    graph = build_graph(deps)
    result = graph.invoke({"invoice_id": dup_id})

    assert result["decision"].decision == Decision.REJECT
    reason_codes = [r.code for r in result["decision"].reasons]
    assert reason_codes == ["DUPLICATE"]
    # Verify po_variance check was skipped
    for chk in result["checks"]:
        if chk.name == "po_variance":
            assert chk.status == "skipped"
            assert "duplicate" in chk.message.lower()


def test_stage_event_order_happy_path(graph_db):
    """Assert exact stage order for happy path."""
    with graph_db() as s:
        inv = Invoice(filename="clean.pdf", file_hash="hash-hp", status="queued", created_at=datetime.now(timezone.utc))
        s.add(inv)
        s.commit()
        inv_id = inv.id

    inv_data = InvoiceData(
        vendor_name="Northwind Office Supplies",
        invoice_number="INV-NW-100",
        invoice_date="2026-03-01",
        po_reference="PO-2026-1001",
        total=12312.00,
        currency="USD",
        confidence=FieldConfidence(vendor_name=1.0, invoice_number=1.0, invoice_date=1.0, total=1.0),
    )
    deps = PipelineDependencies(
        session_factory=graph_db,
        stage_min_delay_ms=0,
        ingest_fn=lambda p, fn: _mock_doc(),
        extract_fn=lambda doc, session, use_cache=True: (inv_data, "mock", False),
        explain_fn=lambda f, d: ("Approved.", "template"),
    )
    graph = build_graph(deps)
    graph.invoke({"invoice_id": inv_id})

    with graph_db() as s:
        events = s.scalars(select(StageEvent).where(StageEvent.invoice_id == inv_id).order_by(StageEvent.seq)).all()
        pairs = [(e.stage, e.status) for e in events]
        expected_pairs = [
            ("read_document", "running"),
            ("read_document", "passed"),
            ("extract_fields", "running"),
            ("extract_fields", "passed"),
            ("validate_fields", "running"),
            ("validate_fields", "passed"),
            ("check_vendor", "running"),
            ("check_vendor", "passed"),
            ("check_duplicate", "running"),
            ("check_duplicate", "passed"),
            ("match_po", "running"),
            ("match_po", "passed"),
            ("check_amounts", "running"),
            ("check_amounts", "passed"),
            ("decide", "running"),
            ("decide", "passed"),
            ("explain", "running"),
            ("explain", "passed"),
            ("save_result", "running"),
            ("save_result", "passed"),
        ]
        assert pairs == expected_pairs


def test_stage_event_order_critical_missing(graph_db):
    """Assert exact stage order for critical missing fields (file 08 route)."""
    with graph_db() as s:
        inv = Invoice(filename="missing.pdf", file_hash="hash-cm", status="queued", created_at=datetime.now(timezone.utc))
        s.add(inv)
        s.commit()
        inv_id = inv.id

    inv_data = InvoiceData(
        vendor_name="Apex Logistics",
        invoice_number=None,
        invoice_date=None,
        total=None,
        confidence=FieldConfidence(vendor_name=0.9, invoice_number=0.0, invoice_date=0.0, total=0.0),
    )
    deps = PipelineDependencies(
        session_factory=graph_db,
        stage_min_delay_ms=0,
        ingest_fn=lambda p, fn: _mock_doc(),
        extract_fn=lambda doc, session, use_cache=True: (inv_data, "mock", False),
        explain_fn=lambda f, d: ("Hold.", "template"),
    )
    graph = build_graph(deps)
    graph.invoke({"invoice_id": inv_id})

    with graph_db() as s:
        events = s.scalars(select(StageEvent).where(StageEvent.invoice_id == inv_id).order_by(StageEvent.seq)).all()
        pairs = [(e.stage, e.status) for e in events]
        expected_pairs = [
            ("read_document", "running"),
            ("read_document", "passed"),
            ("extract_fields", "running"),
            ("extract_fields", "passed"),
            ("validate_fields", "running"),
            ("validate_fields", "failed"),
            ("check_vendor", "skipped"),
            ("check_duplicate", "skipped"),
            ("match_po", "skipped"),
            ("check_amounts", "skipped"),
            ("decide", "running"),
            ("decide", "passed"),
            ("explain", "running"),
            ("explain", "passed"),
            ("save_result", "running"),
            ("save_result", "passed"),
        ]
        assert pairs == expected_pairs


def test_stage_event_order_unreadable_document(graph_db):
    """Assert exact stage order for corrupt / unreadable document route."""
    with graph_db() as s:
        inv = Invoice(filename="corrupt.pdf", file_hash="hash-bad", status="queued", created_at=datetime.now(timezone.utc))
        s.add(inv)
        s.commit()
        inv_id = inv.id

    empty_doc = ExtractedDocument(
        text="",
        method="text_layer",
        page_count=0,
        char_count=0,
        ocr_confidence=None,
        file_hash="hash-bad",
        warnings=[],
    )
    deps = PipelineDependencies(
        session_factory=graph_db,
        stage_min_delay_ms=0,
        ingest_fn=lambda p, fn: empty_doc,
        explain_fn=lambda f, d: ("Hold.", "template"),
    )
    graph = build_graph(deps)
    graph.invoke({"invoice_id": inv_id})

    with graph_db() as s:
        events = s.scalars(select(StageEvent).where(StageEvent.invoice_id == inv_id).order_by(StageEvent.seq)).all()
        pairs = [(e.stage, e.status) for e in events]
        expected_pairs = [
            ("read_document", "running"),
            ("read_document", "failed"),
            ("extract_fields", "skipped"),
            ("validate_fields", "skipped"),
            ("check_vendor", "skipped"),
            ("check_duplicate", "skipped"),
            ("match_po", "skipped"),
            ("check_amounts", "skipped"),
            ("decide", "running"),
            ("decide", "passed"),
            ("explain", "running"),
            ("explain", "passed"),
            ("save_result", "running"),
            ("save_result", "passed"),
        ]
        assert pairs == expected_pairs


def test_stage_event_order_injected_node_exception(graph_db):
    """Assert exact stage order when a node raises an injected exception."""
    with graph_db() as s:
        inv = Invoice(filename="error.pdf", file_hash="hash-err", status="queued", created_at=datetime.now(timezone.utc))
        s.add(inv)
        s.commit()
        inv_id = inv.id

    def exploding_extractor(*args, **kwargs):
        raise RuntimeError("Injected extractor failure")

    deps = PipelineDependencies(
        session_factory=graph_db,
        stage_min_delay_ms=0,
        ingest_fn=lambda p, fn: _mock_doc(),
        extract_fn=exploding_extractor,
        explain_fn=lambda f, d: ("Hold.", "template"),
    )
    graph = build_graph(deps)
    res = graph.invoke({"invoice_id": inv_id})
    assert res["decision"].decision == Decision.HOLD

    with graph_db() as s:
        events = s.scalars(select(StageEvent).where(StageEvent.invoice_id == inv_id).order_by(StageEvent.seq)).all()
        pairs = [(e.stage, e.status) for e in events]
        expected_pairs = [
            ("read_document", "running"),
            ("read_document", "passed"),
            ("extract_fields", "running"),
            ("extract_fields", "failed"),
            ("decide", "running"),
            ("decide", "passed"),
            ("explain", "running"),
            ("explain", "passed"),
            ("save_result", "running"),
            ("save_result", "passed"),
        ]
        assert pairs == expected_pairs
