"""Tests for Phase 6.7: review outcomes in dashboard, /api/reviews, status filter, and validation."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from fastapi.testclient import TestClient
import pytest

import app.database as db_mod
from app.main import app
from app.models import Invoice, PurchaseOrder, Vendor


@pytest.fixture(autouse=True)
def setup_db(monkeypatch):
    monkeypatch.setattr("app.pipeline.runner.run_pipeline", lambda *a, **k: None)
    db_mod.Base.metadata.create_all(bind=db_mod.engine)
    with db_mod.SessionLocal() as session:
        session.query(Invoice).delete()
        session.merge(Vendor(id="V001", name="Northwind Traders", status="active", currency="USD"))
        session.merge(Vendor(id="V002", name="Brightline Logistics", status="active", currency="USD"))
        session.merge(PurchaseOrder(
            po_number="PO-100",
            vendor_id="V001",
            amount=Decimal("20000.00"),
            currency="USD",
            status="open",
        ))
        session.merge(PurchaseOrder(
            po_number="PO-200",
            vendor_id="V002",
            amount=Decimal("20000.00"),
            currency="USD",
            status="open",
        ))
        session.commit()
    yield


def _seed_sample_invoices():
    now = datetime.now(timezone.utc)
    with db_mod.SessionLocal() as db:
        db.add(Invoice(
            id="inv-auto",
            filename="01.pdf",
            status="completed",
            decision="APPROVE",
            final_status="APPROVED",
            vendor_id="V001",
            po_number="PO-100",
            invoice_number="INV-001",
            total=Decimal("1000.00"),
            currency="USD",
            created_at=now - timedelta(minutes=10),
            finished_at=now - timedelta(minutes=9),
        ))
        db.add(Invoice(
            id="inv-rev-1",
            filename="02.pdf",
            status="completed",
            decision="REVIEW",
            final_status="PENDING_REVIEW",
            vendor_id="V002",
            po_number="PO-200",
            invoice_number="INV-002",
            total=Decimal("500.00"),
            currency="USD",
            created_at=now - timedelta(minutes=5),
            finished_at=now - timedelta(minutes=4),
        ))
        db.add(Invoice(
            id="inv-rev-2",
            filename="06.pdf",
            status="completed",
            decision="REVIEW",
            final_status="PENDING_REVIEW",
            vendor_id="V002",
            po_number="PO-200",
            invoice_number="INV-006",
            total=Decimal("300.00"),
            currency="USD",
            created_at=now - timedelta(minutes=3),
            finished_at=now - timedelta(minutes=2),
        ))
        db.commit()


def test_dashboard_after_approve_and_reject():
    _seed_sample_invoices()
    client = TestClient(app)

    # Approve inv-rev-1
    res1 = client.post("/api/invoices/inv-rev-1/review", json={
        "action": "approve",
        "reviewer": "  Alice Ops  ",
        "note": "Approved variance",
    })
    assert res1.status_code == 200
    assert res1.json()["reviewed_by"] == "Alice Ops"

    dash1 = client.get("/api/dashboard/summary").json()
    assert dash1["by_outcome"]["APPROVED"] == 2
    assert dash1["by_outcome"]["PENDING_REVIEW"] == 1
    assert dash1["total_amount_by_outcome"]["APPROVED"] == 1500.0
    assert dash1["amounts"]["auto_approved_amount"] == 1000.0
    assert dash1["amounts"]["human_approved_amount"] == 500.0
    assert dash1["human"] == {
        "pending_review": 1,
        "reviewed_approved": 1,
        "reviewed_rejected": 0,
        "total_reviewed": 1,
    }
    # Machine-only auto_approve_rate stays 1/3 (~0.3333)
    assert dash1["auto_approve_rate"] == pytest.approx(0.3333, abs=0.001)
    assert dash1["effective_approval_rate"] == pytest.approx(0.6667, abs=0.001)

    # Reject inv-rev-2
    res2 = client.post("/api/invoices/inv-rev-2/review", json={
        "action": "reject",
        "reviewer": "Bob Finance",
        "note": "Missing backup documentation",
    })
    assert res2.status_code == 200

    dash2 = client.get("/api/dashboard/summary").json()
    assert dash2["by_outcome"]["APPROVED"] == 2
    assert dash2["by_outcome"]["REJECTED"] == 1
    assert dash2["by_outcome"]["PENDING_REVIEW"] == 0
    assert dash2["total_amount_by_outcome"]["APPROVED"] == 1500.0
    assert dash2["total_amount_by_outcome"]["REJECTED"] == 300.0
    assert dash2["human"] == {
        "pending_review": 0,
        "reviewed_approved": 1,
        "reviewed_rejected": 1,
        "total_reviewed": 2,
    }
    # Touchless rate unchanged by human approval/rejection!
    assert dash2["auto_approve_rate"] == pytest.approx(0.3333, abs=0.001)
    assert dash2["effective_approval_rate"] == pytest.approx(0.6667, abs=0.001)

    # Recent reviews newest first (inv-rev-2 then inv-rev-1)
    recent = dash2["recent_reviews"]
    assert len(recent) == 2
    assert recent[0]["id"] == "inv-rev-2"
    assert recent[0]["review_action"] == "REJECTED"
    assert recent[0]["machine_decision"] == "REVIEW"
    assert recent[0]["reviewed_by"] == "Bob Finance"
    assert recent[0]["vendor_name"] == "Brightline Logistics"
    assert recent[1]["id"] == "inv-rev-1"
    assert recent[1]["review_action"] == "APPROVED"


def test_reviews_endpoint_filtering_and_status_filter():
    _seed_sample_invoices()
    client = TestClient(app)

    client.post("/api/invoices/inv-rev-1/review", json={"action": "approve", "reviewer": "Alice"})
    client.post("/api/invoices/inv-rev-2/review", json={"action": "reject", "reviewer": "Bob", "note": "Bad"})

    all_rev = client.get("/api/reviews").json()
    assert all_rev["total"] == 2
    assert len(all_rev["items"]) == 2
    assert all_rev["items"][0]["filename"] == "06.pdf"
    assert all_rev["items"][0]["po_number"] == "PO-200"

    app_only = client.get("/api/reviews?action=APPROVED").json()
    assert app_only["total"] == 1
    assert app_only["items"][0]["id"] == "inv-rev-1"

    rej_only = client.get("/api/reviews?action=REJECTED").json()
    assert rej_only["total"] == 1
    assert rej_only["items"][0]["id"] == "inv-rev-2"

    # Verify GET /api/invoices?status=APPROVED works for final_status
    approved_invs = client.get("/api/invoices?status=APPROVED").json()
    assert len(approved_invs) == 2


def test_reviewer_validation():
    _seed_sample_invoices()
    client = TestClient(app)

    # Missing reviewer -> 422
    r1 = client.post("/api/invoices/inv-rev-1/review", json={"action": "approve"})
    assert r1.status_code == 422

    # Reviewer too short (<2 chars after trim) -> 422
    r2 = client.post("/api/invoices/inv-rev-1/review", json={"action": "approve", "reviewer": " A "})
    assert r2.status_code == 422

    # Reviewer too long (>60 chars) -> 422
    r3 = client.post("/api/invoices/inv-rev-1/review", json={"action": "approve", "reviewer": "X" * 61})
    assert r3.status_code == 422

    # Reject without note -> 422
    r4 = client.post("/api/invoices/inv-rev-1/review", json={"action": "reject", "reviewer": "Alice"})
    assert r4.status_code == 422

    # Note > 500 chars -> 422
    r5 = client.post("/api/invoices/inv-rev-1/review", json={"action": "approve", "reviewer": "Alice", "note": "N" * 501})
    assert r5.status_code == 422


def test_event_writer_flush_timeout_does_not_hang():
    import threading
    import time
    from app.pipeline.event_writer import EventWriter

    blocker = threading.Event()

    def slow_session_factory():
        raise RuntimeError("unused")

    writer = EventWriter(slow_session_factory, sync_mode=False)
    # Force a task into the queue and block the worker thread by replacing _write_item or holding a task
    with writer._queue.all_tasks_done:
        writer._queue.unfinished_tasks += 1

    t0 = time.monotonic()
    ok = writer.flush(timeout=0.1)
    elapsed = time.monotonic() - t0
    assert ok is False
    assert elapsed < 1.0

    # Clean up unfinished_tasks so close() doesn't block
    with writer._queue.all_tasks_done:
        writer._queue.unfinished_tasks = max(0, writer._queue.unfinished_tasks - 1)
        writer._queue.all_tasks_done.notify_all()
    blocker.set()
    writer.close()
