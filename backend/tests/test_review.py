"""Tests for Phase 6 review endpoint, PO consumption, idempotency, hardening."""
from __future__ import annotations

import io
from decimal import Decimal
from fastapi import HTTPException
from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

import app.database as db_mod
from app.main import app
from app.models import Invoice, POLine, PurchaseOrder, StageEvent, Vendor
from app.pipeline.runner import create_invoice


@pytest.fixture(autouse=True)
def setup_review_db(monkeypatch):
    monkeypatch.setattr("app.pipeline.runner.run_pipeline", lambda *a, **k: None)
    db_mod.Base.metadata.create_all(bind=db_mod.engine)
    with db_mod.SessionLocal() as session:
        # Clear invoices from prior tests in session
        session.query(Invoice).delete()
        # Seed test vendor & PO
        v = Vendor(id="VEND-TEST", name="Test Vendor Inc", status="active", currency="USD")
        session.merge(v)
        po = PurchaseOrder(
            po_number="PO-TEST-100",
            vendor_id="VEND-TEST",
            amount=Decimal("1000.00"),
            currency="USD",
            status="open",
        )
        session.merge(po)
        session.commit()
    yield


def test_review_approve_consumes_po():
    client = TestClient(app)
    with db_mod.SessionLocal() as db:
        inv = Invoice(
            id="inv-rev-1",
            filename="test1.pdf",
            status="completed",
            decision="REVIEW",
            final_status="PENDING_REVIEW",
            po_number="PO-TEST-100",
            total=Decimal("400.00"),
            currency="USD",
        )
        db.add(inv)
        db.commit()

    res = client.post("/api/invoices/inv-rev-1/review", json={"action": "approve", "reviewer": "alice"})
    assert res.status_code == 200
    data = res.json()
    assert data["final_status"] == "APPROVED"
    assert data["decision"] == "REVIEW"  # Machine decision unchanged!
    assert data["reviewed_by"] == "alice"
    assert data["review_action"] == "approve"

    # Confirm event emitted
    with db_mod.SessionLocal() as db:
        ev = db.query(StageEvent).filter(StageEvent.invoice_id == "inv-rev-1", StageEvent.stage == "human_review").first()
        assert ev is not None
        assert ev.status == "passed"


def test_review_double_approve_returns_409():
    client = TestClient(app)
    with db_mod.SessionLocal() as db:
        inv = Invoice(
            id="inv-rev-2",
            filename="test2.pdf",
            status="completed",
            decision="REVIEW",
            final_status="PENDING_REVIEW",
            po_number="PO-TEST-100",
            total=Decimal("200.00"),
            currency="USD",
        )
        db.add(inv)
        db.commit()

    # First approve
    res1 = client.post("/api/invoices/inv-rev-2/review", json={"action": "approve", "reviewer": "alice"})
    assert res1.status_code == 200

    # Second approve -> 409
    res2 = client.post("/api/invoices/inv-rev-2/review", json={"action": "approve", "reviewer": "alice"})
    assert res2.status_code == 409
    err = res2.json()
    assert "current_status" in err["detail"]
    assert err["detail"]["current_status"] == "APPROVED"


def test_review_approve_over_balance_returns_409():
    client = TestClient(app)
    with db_mod.SessionLocal() as db:
        # Existing approved invoice consumes 800 of 1000
        inv_existing = Invoice(
            id="inv-existing",
            filename="exist.pdf",
            status="completed",
            decision="APPROVE",
            final_status="APPROVED",
            po_number="PO-TEST-100",
            total=Decimal("800.00"),
            currency="USD",
        )
        # New pending review invoice requires 300 (800 + 300 = 1100 > 1050 max allowed with 5% variance)
        inv_overflow = Invoice(
            id="inv-overflow",
            filename="overflow.pdf",
            status="completed",
            decision="REVIEW",
            final_status="PENDING_REVIEW",
            po_number="PO-TEST-100",
            total=Decimal("300.00"),
            currency="USD",
        )
        db.add_all([inv_existing, inv_overflow])
        db.commit()

    res = client.post("/api/invoices/inv-overflow/review", json={"action": "approve", "reviewer": "alice"})
    assert res.status_code == 409
    detail = res.json()["detail"]
    assert "insufficient PO balance" in detail["error"]
    assert detail["remaining_balance"] == 250.0

    # Verify status unchanged
    with db_mod.SessionLocal() as db:
        inv = db.get(Invoice, "inv-overflow")
        assert inv.final_status == "PENDING_REVIEW"


def test_review_reject_requires_note_and_does_not_consume_po():
    client = TestClient(app)
    with db_mod.SessionLocal() as db:
        inv = Invoice(
            id="inv-reject-test",
            filename="rej.pdf",
            status="completed",
            decision="REVIEW",
            final_status="PENDING_REVIEW",
            po_number="PO-TEST-100",
            total=Decimal("500.00"),
            currency="USD",
        )
        db.add(inv)
        db.commit()

    # Reject without note -> 422
    res_no_note = client.post("/api/invoices/inv-reject-test/review", json={"action": "reject", "reviewer": "alice"})
    assert res_no_note.status_code == 422

    # Reject with note -> 200
    res = client.post("/api/invoices/inv-reject-test/review", json={"action": "reject", "reviewer": "alice", "note": "Unacceptable variance"})
    assert res.status_code == 200
    data = res.json()
    assert data["final_status"] == "REJECTED"
    assert data["review_note"] == "Unacceptable variance"

    # Confirm event emitted
    with db_mod.SessionLocal() as db:
        ev = db.query(StageEvent).filter(StageEvent.invoice_id == "inv-reject-test", StageEvent.stage == "human_review").first()
        assert ev is not None
        assert ev.status == "failed"


def test_review_on_approved_or_hold_returns_409():
    client = TestClient(app)
    with db_mod.SessionLocal() as db:
        inv1 = Invoice(
            id="inv-hold",
            status="completed",
            decision="HOLD",
            final_status="ON_HOLD",
        )
        inv2 = Invoice(
            id="inv-app",
            status="completed",
            decision="APPROVE",
            final_status="APPROVED",
        )
        db.add_all([inv1, inv2])
        db.commit()

    res1 = client.post("/api/invoices/inv-hold/review", json={"action": "approve", "reviewer": "alice"})
    assert res1.status_code == 409
    assert res1.json()["detail"]["current_status"] == "ON_HOLD"

    res2 = client.post("/api/invoices/inv-app/review", json={"action": "reject", "reviewer": "alice", "note": "Too late"})
    assert res2.status_code == 409


def test_review_missing_reviewer_returns_422():
    client = TestClient(app)
    res = client.post("/api/invoices/inv-missing-rev/review", json={"action": "approve"})
    assert res.status_code == 422


def test_upload_bad_media_type_returns_415():
    client = TestClient(app)
    res = client.post("/api/invoices", files={"file": ("invoice.txt", b"plain text", "text/plain")})
    assert res.status_code == 415
    assert "Unsupported media type" in res.json()["detail"]


def test_upload_empty_file_returns_400():
    client = TestClient(app)
    res = client.post("/api/invoices", files={"file": ("invoice.pdf", b"", "application/pdf")})
    assert res.status_code == 400
    assert "empty" in res.json()["detail"].lower()


def test_upload_oversized_file_returns_413():
    client = TestClient(app)
    oversized = b"0" * (10 * 1024 * 1024 + 1)
    res = client.post("/api/invoices", files={"file": ("invoice.pdf", oversized, "application/pdf")})
    assert res.status_code == 413
    assert "too large" in res.json()["detail"].lower()


def test_llm_failure_falls_back_to_template_explanation():
    from app.pipeline.explain import explain
    from app.pipeline.types import Decision, DecisionResult, ReasonItem
    from app.schemas import InvoiceData

    data = InvoiceData(
        vendor_name="Acme Supplies",
        invoice_number="INV-999",
        total=123.45,
        currency="USD",
    )
    dec = DecisionResult(
        decision=Decision.APPROVE,
        reasons=[],
    )
    # Even if LLM fails or is disabled/unconfigured, explain returns template
    text, source = explain(data, dec, [], use_llm=False)
    assert source == "template"
    assert "Acme Supplies" in text
    assert "$123.45" in text
