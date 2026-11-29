"""Pydantic v2 response/request schemas for InvoiceIQ."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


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
    reviewed_by: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    review_action: Optional[str] = None
    review_note: Optional[str] = None
    created_at: datetime
    finished_at: Optional[datetime] = None


class ReviewRequest(BaseModel):
    action: str  # "approve" | "reject"
    reviewer: str
    note: Optional[str] = None

    @field_validator("action")
    @classmethod
    def validate_action(cls, v: str) -> str:
        act = v.strip().lower()
        if act not in ("approve", "reject"):
            raise ValueError("action must be 'approve' or 'reject'")
        return act

    @field_validator("reviewer")
    @classmethod
    def validate_reviewer(cls, v: str) -> str:
        trimmed = v.strip() if isinstance(v, str) else ""
        if len(trimmed) < 2 or len(trimmed) > 60:
            raise ValueError("Reviewer name is required and must be between 2 and 60 characters.")
        return trimmed

    @field_validator("note")
    @classmethod
    def validate_note(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        trimmed = v.strip()
        if len(trimmed) > 500:
            raise ValueError("Review note must be at most 500 characters.")
        return trimmed if trimmed else None


class HealthResponse(BaseModel):
    status: str
    db: str
    dialect: str
    llm_configured: bool
    ocr_provider: str = "none"
    ocr_available: bool = False
    message: Optional[str] = None


# ---------------------------------------------------------------------------
# Phase 2: LLM Extraction models
# ---------------------------------------------------------------------------

from pydantic import Field, field_validator


class LineItem(BaseModel):
    description: str
    quantity: Optional[float] = None
    unit_price: Optional[float] = None
    amount: Optional[float] = None


class FieldConfidence(BaseModel):
    vendor_name: float = Field(ge=0.0, le=1.0)
    invoice_number: float = Field(ge=0.0, le=1.0)
    invoice_date: float = Field(ge=0.0, le=1.0)
    total: float = Field(ge=0.0, le=1.0)


class Evidence(BaseModel):
    field: str
    snippet: str


class InvoiceData(BaseModel):
    """Structured data extracted from an invoice by the LLM."""
    vendor_name: Optional[str] = None
    bill_to_name: Optional[str] = None
    invoice_number: Optional[str] = None
    invoice_date: Optional[str] = None      # ISO YYYY-MM-DD
    due_date: Optional[str] = None
    po_reference: Optional[str] = None
    currency: Optional[str] = None          # ISO code, e.g. "USD"
    subtotal: Optional[float] = None
    tax_amount: Optional[float] = None
    total: Optional[float] = None
    tax_inclusive: Optional[bool] = None
    line_items: list[LineItem] = Field(default_factory=list)
    confidence: FieldConfidence = Field(
        default_factory=lambda: FieldConfidence(
            vendor_name=0.0, invoice_number=0.0, invoice_date=0.0, total=0.0
        )
    )
    evidence: list[Evidence] = Field(default_factory=list)
    notes: Optional[str] = None


class ExtractionResult(BaseModel):
    data: InvoiceData
    model_used: str
    from_cache: bool
    strategy: str
    latency_ms: int
