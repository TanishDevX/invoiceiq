"""Sample invoice endpoints."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.pipeline import runner

router = APIRouter(prefix="/samples")

SAMPLES_DIR = Path(__file__).resolve().parent.parent.parent / "samples"
MANIFEST_PATH = SAMPLES_DIR / "manifest.json"


@router.get("")
def list_samples() -> list[dict[str, Any]]:
    """List available sample invoice files with display labels (without exposing expected decisions)."""
    manifest_map = {}
    if MANIFEST_PATH.exists():
        try:
            raw = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                manifest_map = {item["file"]: item for item in raw}
        except Exception:
            pass

    samples = []
    # Find all PDFs in samples directory
    for pdf_file in sorted(SAMPLES_DIR.glob("*.pdf")):
        fname = pdf_file.name
        manifest_entry = manifest_map.get(fname, {})
        # Note: Deliberately omit 'expected_decision'
        samples.append({
            "filename": fname,
            "label": manifest_entry.get("description") or manifest_entry.get("label") or pdf_file.stem,
            "size": pdf_file.stat().st_size,
        })
    return samples


@router.post("/{filename}/process", status_code=status.HTTP_202_ACCEPTED)
def process_sample(
    filename: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Trigger background pipeline execution on a known sample file."""
    pdf_path = (SAMPLES_DIR / filename).resolve()
    # Path traversal check
    if not pdf_path.is_relative_to(SAMPLES_DIR.resolve()) or not pdf_path.exists() or not pdf_path.is_file():
        raise HTTPException(status_code=404, detail=f"Sample file '{filename}' not found.")

    file_bytes = pdf_path.read_bytes()
    invoice = runner.create_invoice(
        session=db,
        filename=filename,
        content_type="application/pdf",
        file_bytes=file_bytes,
    )

    background_tasks.add_task(runner.run_pipeline, invoice.id)

    return {
        "id": invoice.id,
        "status": invoice.status,
        "filename": filename,
    }
