"""SQLAlchemy ORM models for InvoiceIQ.

All timestamps are timezone-aware UTC.
Portable column types only (JSON, Numeric, LargeBinary, String, Text)
so the same models work on PostgreSQL and SQLite.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import (
    ForeignKey,
    Index,
    JSON,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _new_uuid() -> str:
    return str(uuid.uuid4())


# ---------------------------------------------------------------------------
# Vendor
# ---------------------------------------------------------------------------

class Vendor(Base):
    __tablename__ = "vendors"

    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    aliases: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # '|'-separated
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="approved")
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="USD")

    purchase_orders: Mapped[list["PurchaseOrder"]] = relationship(back_populates="vendor")
    invoices: Mapped[list["Invoice"]] = relationship(back_populates="vendor")


# ---------------------------------------------------------------------------
# PurchaseOrder
# ---------------------------------------------------------------------------

class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"

    po_number: Mapped[str] = mapped_column(String(32), primary_key=True)
    vendor_id: Mapped[str] = mapped_column(String(16), ForeignKey("vendors.id"), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    amount: Mapped[Optional[Any]] = mapped_column(Numeric(14, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="USD")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="open")
    issued_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)

    vendor: Mapped["Vendor"] = relationship(back_populates="purchase_orders")
    lines: Mapped[list["POLine"]] = relationship(back_populates="po", cascade="all, delete-orphan")
    invoices: Mapped[list["Invoice"]] = relationship(back_populates="po")


# ---------------------------------------------------------------------------
# POLine
# ---------------------------------------------------------------------------

class POLine(Base):
    __tablename__ = "po_lines"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    po_number: Mapped[str] = mapped_column(String(32), ForeignKey("purchase_orders.po_number"), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    qty: Mapped[Optional[Any]] = mapped_column(Numeric(14, 4), nullable=True)
    unit_price: Mapped[Optional[Any]] = mapped_column(Numeric(14, 2), nullable=True)

    po: Mapped["PurchaseOrder"] = relationship(back_populates="lines")


# ---------------------------------------------------------------------------
# Invoice
# ---------------------------------------------------------------------------

class Invoice(Base):
    __tablename__ = "invoices"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    filename: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    file_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    file_bytes: Mapped[Optional[bytes]] = mapped_column(LargeBinary, nullable=True)

    status: Mapped[str] = mapped_column(String(16), nullable=False, default="queued")
    decision: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    final_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)

    vendor_id: Mapped[Optional[str]] = mapped_column(String(16), ForeignKey("vendors.id"), nullable=True)
    po_number: Mapped[Optional[str]] = mapped_column(String(32), ForeignKey("purchase_orders.po_number"), nullable=True)

    invoice_number: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    invoice_number_norm: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    invoice_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    currency: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)
    total: Mapped[Optional[Any]] = mapped_column(Numeric(14, 2), nullable=True)

    extracted: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    checks: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    explanation: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    email_draft: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Human review fields (Phase 6)
    reviewed_by: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(nullable=True)
    review_action: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    review_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(nullable=False, default=_now)
    finished_at: Mapped[Optional[datetime]] = mapped_column(nullable=True)

    vendor: Mapped[Optional["Vendor"]] = relationship(back_populates="invoices")
    po: Mapped[Optional["PurchaseOrder"]] = relationship(back_populates="invoices")
    stage_events: Mapped[list["StageEvent"]] = relationship(back_populates="invoice", cascade="all, delete-orphan")
    review_actions: Mapped[list["ReviewAction"]] = relationship(back_populates="invoice", cascade="all, delete-orphan")


# ---------------------------------------------------------------------------
# StageEvent
# ---------------------------------------------------------------------------

class StageEvent(Base):
    __tablename__ = "stage_events"
    __table_args__ = (UniqueConstraint("invoice_id", "seq", name="uq_stage_invoice_seq"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    invoice_id: Mapped[str] = mapped_column(String(36), ForeignKey("invoices.id"), nullable=False)
    seq: Mapped[int] = mapped_column(nullable=False)
    stage: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="running")
    message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    detail: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(nullable=True)
    ended_at: Mapped[Optional[datetime]] = mapped_column(nullable=True)

    invoice: Mapped["Invoice"] = relationship(back_populates="stage_events")


# ---------------------------------------------------------------------------
# ReviewAction
# ---------------------------------------------------------------------------

class ReviewAction(Base):
    __tablename__ = "review_actions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    invoice_id: Mapped[str] = mapped_column(String(36), ForeignKey("invoices.id"), nullable=False)
    outcome: Mapped[str] = mapped_column(String(16), nullable=False)
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=_now)

    invoice: Mapped["Invoice"] = relationship(back_populates="review_actions")


# ---------------------------------------------------------------------------
# ExtractionCache
# ---------------------------------------------------------------------------

class ExtractionCache(Base):
    __tablename__ = "extraction_cache"
    __table_args__ = (UniqueConstraint("file_hash", "model", name="uq_cache_hash_model"),)

    file_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    model: Mapped[str] = mapped_column(String(128), primary_key=True)
    payload: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=_now)
