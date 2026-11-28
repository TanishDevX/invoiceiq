"""Admin maintenance endpoints."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.pipeline.runner import reset_demo_data

router = APIRouter(prefix="/admin")


@router.post("/reset")
def reset_database(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Reset all processed invoices, stage events, and review actions while retaining reference data."""
    reset_demo_data(db)
    return {
        "status": "ok",
        "message": "Demo invoice data reset successfully. Reference vendors and POs preserved.",
    }
