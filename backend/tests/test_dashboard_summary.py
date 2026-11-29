"""Tests for the extended GET /api/dashboard/summary endpoint."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models import Invoice


@pytest.fixture()
def mem_client():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, TestingSessionLocal
    app.dependency_overrides.clear()


def _make_invoice(
    *,
    decision: str = "APPROVE",
    final_status: str = "APPROVED",
    created_at: datetime,
    duration_sec: float = 2.0,
    checks: list | None = None,
    review_action: str | None = None,
    reviewed_at: datetime | None = None,
) -> Invoice:
    return Invoice(
        id=str(uuid.uuid4()),
        filename="inv.pdf",
        status="completed",
        decision=decision,
        final_status=final_status,
        total=100.0,
        currency="USD",
        checks=checks or [],
        review_action=review_action,
        reviewed_at=reviewed_at,
        created_at=created_at,
        finished_at=created_at + timedelta(seconds=duration_sec),
    )


def test_dashboard_summary_empty(mem_client):
    client, _ = mem_client
    resp = client.get("/api/dashboard/summary")
    assert resp.status_code == 200
    data = resp.json()

    assert data["total_processed"] == 0
    assert data["stp_rate"] == 0.0
    assert data["avg_processing_seconds"] == 0.0
    assert data["est_minutes_saved"] == 0
    assert data["manual_minutes_per_invoice"] == 8
    assert data["current_stp_streak"] == 0
    assert data["best_streak"] == 0
    assert all(v == 0 for v in data["exceptions"].values())
    assert len(data["achievements"]) == 5
    assert all(a["unlocked"] is False for a in data["achievements"])


def test_dashboard_summary_metrics_streaks_and_achievements(mem_client):
    client, SessionLocal = mem_client
    base = datetime(2026, 11, 29, 10, 0, 0, tzinfo=timezone.utc)

    with SessionLocal() as db:
        # 1: Duplicate rejected
        db.add(_make_invoice(
            decision="REJECT",
            final_status="REJECTED",
            created_at=base + timedelta(minutes=1),
            duration_sec=1.0,
            checks=[{"code": "DUPLICATE", "status": "failed"}],
        ))
        # 2: Unknown vendor rejected
        db.add(_make_invoice(
            decision="REJECT",
            final_status="REJECTED",
            created_at=base + timedelta(minutes=2),
            duration_sec=1.0,
            checks=[{"code": "VENDOR_UNKNOWN", "status": "failed"}],
        ))
        # 3-7: 5 consecutive STP approvals (best_streak = 5)
        for i in range(5):
            db.add(_make_invoice(
                decision="APPROVE",
                final_status="APPROVED",
                created_at=base + timedelta(minutes=3 + i),
                duration_sec=2.0,
            ))
        # 8: Human-reviewed approval (breaks STP streak, counts toward est_minutes_saved)
        db.add(_make_invoice(
            decision="REVIEW",
            final_status="APPROVED",
            created_at=base + timedelta(minutes=8),
            duration_sec=3.0,
            checks=[{"code": "LINE_VARIANCE", "status": "warning"}],
            review_action="approve",
            reviewed_at=base + timedelta(minutes=9),
        ))
        # 9-10: 2 most-recent STP approvals (current_stp_streak = 2)
        for i in range(2):
            db.add(_make_invoice(
                decision="APPROVE",
                final_status="APPROVED",
                created_at=base + timedelta(minutes=10 + i),
                duration_sec=2.0,
            ))
        db.commit()

    resp = client.get("/api/dashboard/summary")
    assert resp.status_code == 200
    data = resp.json()

    assert data["total_processed"] == 10
    assert data["by_decision"] == {"APPROVE": 7, "REVIEW": 1, "HOLD": 0, "REJECT": 2}
    # 7 STP out of 10 = 70.0%
    assert data["stp_rate"] == 70.0
    # (1 + 1 + 5*2 + 3 + 2*2) / 10 = 19 / 10 = 1.9s
    assert data["avg_processing_seconds"] == 1.9
    # 8 APPROVED * 8 min = 64
    assert data["est_minutes_saved"] == 64
    assert data["manual_minutes_per_invoice"] == 8
    assert data["current_stp_streak"] == 2
    assert data["best_streak"] == 5

    assert data["exceptions"]["duplicate"] == 1
    assert data["exceptions"]["vendor_unknown_blocked"] == 1
    assert data["exceptions"]["amount_variance"] == 1
    assert data["exceptions"]["processing_error"] == 0

    ach = {a["key"]: a["unlocked"] for a in data["achievements"]}
    assert ach == {
        "first_stp": True,
        "streak_5": True,
        "duplicate_catcher": True,
        "fraud_shield": True,
        "zero_errors": True,
    }
