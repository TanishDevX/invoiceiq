"""Pydantic v2 response/request schemas for InvoiceIQ."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict


class VendorSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    aliases: Optional[str] = None
    status: str
    currency: str


class POLineSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    po_number: str
    description: Optional[str] = None
    qty: Optional[Decimal] = None
    unit_price: Optional[Decimal] = None


class PurchaseOrderSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    po_number: str
    vendor_id: str
    description: Optional[str] = None
    amount: Optional[Decimal] = None
    currency: str
    status: str
    issued_date: Optional[str] = None
    lines: list[POLineSchema] = []


class InvoiceSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    filename: Optional[str] = None
    file_hash: Optional[str] = None
    status: str
    decision: Optional[str] = None
    final_status: Optional[str] = None
    vendor_id: Optional[str] = None
    po_number: Optional[str] = None
    invoice_number: Optional[str] = None
    invoice_number_norm: Optional[str] = None
    invoice_date: Optional[str] = None
    currency: Optional[str] = None
    total: Optional[Decimal] = None
    extracted: Optional[Any] = None
    checks: Optional[Any] = None
    explanation: Optional[str] = None
    email_draft: Optional[str] = None
    error: Optional[str] = None
    created_at: datetime
    finished_at: Optional[datetime] = None


class HealthResponse(BaseModel):
    status: str
    db: str
    dialect: str
    llm_configured: bool
    message: Optional[str] = None
