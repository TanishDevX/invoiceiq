"""Tests for the InvoiceIQ REST API endpoints."""
from __future__ import annotations

import io
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.database as db_mod
from app.main import app
from app.models import Invoice, StageEvent
from scripts.seed_db import _seed_reference_data


@pytest.fixture(autouse=True)
def setup_api_db(monkeypatch):
    monkeypatch.setattr("app.pipeline.runner.run_pipeline", lambda *a, **k: None)
    db_mod.Base.metadata.create_all(bind=db_mod.engine)
    with db_mod.SessionLocal() as s:
        _seed_reference_data(s)
    yield


@pytest.fixture
def client():
    return TestClient(app)


def test_upload_invoice_valid_pdf(client):
    file_content = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"
    response = client.post(
        "/api/invoices",
        files={"file": ("invoice_test.pdf", file_content, "application/pdf")},
    )
    assert response.status_code == 202
    data = response.json()
    assert "id" in data
    assert data["status"] == "queued"
    assert data["filename"] == "invoice_test.pdf"


def test_upload_invoice_unsupported_media_type(client):
    response = client.post(
        "/api/invoices",
        files={"file": ("malware.exe", b"MZ...", "application/x-msdownload")},
    )
    assert response.status_code == 415
    assert "Unsupported media type" in response.json()["detail"]


def test_upload_invoice_file_too_large(client):
    large_content = b"0" * (10 * 1024 * 1024 + 10)  # > 10MB
    response = client.post(
        "/api/invoices",
        files={"file": ("huge.pdf", large_content, "application/pdf")},
    )
    assert response.status_code == 413
    assert "File too large" in response.json()["detail"]


def test_list_and_detail_invoices(client):
    # Seed an invoice directly
    with db_mod.SessionLocal() as s:
        inv = Invoice(
            filename="seeded_test.pdf",
            file_hash="hash-1234",
            status="completed",
            decision="APPROVE",
            final_status="APPROVED",
            invoice_number="INV-SEED-01",
            total=150.00,
            currency="USD",
            created_at=datetime.now(timezone.utc),
            finished_at=datetime.now(timezone.utc),
        )
        s.add(inv)
        s.commit()
        inv_id = inv.id

    # List endpoint
    list_resp = client.get("/api/invoices?decision=APPROVE")
    assert list_resp.status_code == 200
    items = list_resp.json()
    assert any(i["id"] == inv_id for i in items)

    # Detail endpoint
    detail_resp = client.get(f"/api/invoices/{inv_id}")
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["id"] == inv_id
    assert detail["invoice_number"] == "INV-SEED-01"
    assert detail["total"] == 150.00


def test_invoice_events_polling(client):
    with db_mod.SessionLocal() as s:
        inv = Invoice(
            filename="events_test.pdf",
            status="processing",
            created_at=datetime.now(timezone.utc),
        )
        s.add(inv)
        s.commit()
        inv_id = inv.id

        ev1 = StageEvent(
            invoice_id=inv_id,
            seq=1,
            stage="read_document",
            status="passed",
            message="Read successfully",
        )
        ev2 = StageEvent(
            invoice_id=inv_id,
            seq=2,
            stage="extract_fields",
            status="passed",
            message="Extracted fields",
        )
        s.add_all([ev1, ev2])
        s.commit()

    # Poll from seq 0
    resp_all = client.get(f"/api/invoices/{inv_id}/events?after_seq=0")
    assert resp_all.status_code == 200
    data = resp_all.json()
    assert data["invoice_id"] == inv_id
    assert data["status"] == "processing"
    assert len(data["events"]) == 2
    assert [e["seq"] for e in data["events"]] == [1, 2]

    # Poll from seq 1
    resp_after = client.get(f"/api/invoices/{inv_id}/events?after_seq=1")
    assert resp_after.status_code == 200
    data_after = resp_after.json()
    assert len(data_after["events"]) == 1
    assert data_after["events"][0]["seq"] == 2


def test_download_invoice_file(client):
    sample_bytes = b"%PDF-1.4 sample content"
    with db_mod.SessionLocal() as s:
        inv = Invoice(
            filename="downloadable.pdf",
            file_bytes=sample_bytes,
            status="queued",
            created_at=datetime.now(timezone.utc),
        )
        s.add(inv)
        s.commit()
        inv_id = inv.id

    resp = client.get(f"/api/invoices/{inv_id}/file")
    assert resp.status_code == 200
    assert resp.content == sample_bytes
    assert resp.headers["content-type"] == "application/pdf"


def test_samples_endpoint_no_leak_of_expected_decision(client):
    resp = client.get("/api/samples")
    assert resp.status_code == 200
    samples = resp.json()
    assert len(samples) >= 10
    for s in samples:
        assert "filename" in s
        assert "label" in s
        assert "expected_decision" not in s
        assert "expected_status" not in s


def test_process_sample_endpoint(client):
    # Test valid sample
    resp = client.post("/api/samples/01_inv_northwind_clean.pdf/process")
    assert resp.status_code == 202
    data = resp.json()
    assert "id" in data
    assert data["filename"] == "01_inv_northwind_clean.pdf"

    # Test nonexistent sample
    resp_404 = client.post("/api/samples/nonexistent_file.pdf/process")
    assert resp_404.status_code == 404


def test_dashboard_summary_and_admin_reset(client):
    # Reset
    reset_resp = client.post("/api/admin/reset")
    assert reset_resp.status_code == 200
    assert reset_resp.json()["status"] == "ok"

    # Check dashboard is empty
    dash_resp = client.get("/api/dashboard/summary")
    assert dash_resp.status_code == 200
    dash = dash_resp.json()
    assert dash["total_invoices"] == 0
    assert dash["auto_approve_rate"] == 0.0
    assert "by_decision" in dash
    assert "by_final_status" in dash
    assert "top_reasons" in dash
