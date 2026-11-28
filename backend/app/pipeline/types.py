"""Types and enums for deterministic decision pipeline."""
from __future__ import annotations

from enum import Enum
from typing import Any, Optional
from pydantic import BaseModel, Field


class Decision(str, Enum):
    APPROVE = "APPROVE"
    REVIEW = "REVIEW"
    HOLD = "HOLD"
    REJECT = "REJECT"

    @property
    def severity(self) -> int:
        """Severity order: REJECT (4) > HOLD (3) > REVIEW (2) > APPROVE (1)."""
        orders = {
            Decision.APPROVE: 1,
            Decision.REVIEW: 2,
            Decision.HOLD: 3,
            Decision.REJECT: 4,
        }
        return orders[self]

    def __lt__(self, other: Decision) -> bool:
        if not isinstance(other, Decision):
            return NotImplemented
        return self.severity < other.severity

    def __gt__(self, other: Decision) -> bool:
        if not isinstance(other, Decision):
            return NotImplemented
        return self.severity > other.severity

    def __le__(self, other: Decision) -> bool:
        if not isinstance(other, Decision):
            return NotImplemented
        return self.severity <= other.severity

    def __ge__(self, other: Decision) -> bool:
        if not isinstance(other, Decision):
            return NotImplemented
        return self.severity >= other.severity


class ReasonItem(BaseModel):
    code: str
    message: str
    severity: str


class CheckResult(BaseModel):
    name: str
    status: str  # "pass" | "warning" | "failed" | "skipped"
    outcome: Optional[Decision] = None
    code: Optional[str] = None
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class DecisionResult(BaseModel):
    decision: Decision
    reasons: list[ReasonItem] = Field(default_factory=list)
    triggered_by: list[str] = Field(default_factory=list)
    po_id: Optional[str] = None
    po_inferred: bool = False
