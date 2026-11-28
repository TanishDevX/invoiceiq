"""Verify live server execution, Groq explanations for 07 and 08, and live polling with delay."""
from __future__ import annotations

import time
from pathlib import Path
import httpx
from sqlalchemy.orm import Session

from app.database import SessionLocal, init_db
from app.models import Invoice, StageEvent
from app.pipeline.runner import run_pipeline, reset_demo_data
from app.pipeline.graph import PipelineDependencies
from scripts.seed_db import _seed_reference_data

BASE_URL = "http://127.0.0.1:8000"

def run_verification():
    samples_dir = Path(__file__).resolve().parent.parent / "samples"
    with SessionLocal() as s:
        reset_demo_data(s)
        _seed_reference_data(s)

    client = httpx.Client(base_url=BASE_URL, timeout=60.0)

    # 1. Verify GET /api/meta
    res_meta = client.get("/api/meta")
    print(f"GET /api/meta status: {res_meta.status_code}")
    print("GET /api/meta response:")
    print(res_meta.json())

    # 2. Process sample 07 (duplicate)
    s07_file = samples_dir / "07_inv_northwind_duplicate.pdf"
    with open(s07_file, "rb") as f:
        r07_up = client.post("/api/invoices", files={"file": ("07_inv_northwind_duplicate.pdf", f, "application/pdf")})
    id_07 = r07_up.json()["id"]
    print(f"\nUploaded sample 07: id={id_07}")

    # Wait for completion
    for _ in range(30):
        time.sleep(1.0)
        det = client.get(f"/api/invoices/{id_07}").json()
        if det["status"] in ("completed", "failed"):
            break

    print(f"Sample 07 finished with decision={det['decision']}, final_status={det['final_status']}")
    print(f"Sample 07 explanation_source: {det['explanation_source']}")
    print(f"Sample 07 explanation: {det['explanation']}")
    print(f"Sample 07 reasons: {det['reasons']}")
    print(f"Sample 07 duplicate_of: {det['duplicate_of']}")

    # 3. Process sample 08 (missing critical fields)
    s08_file = samples_dir / "08_inv_apex_missing_fields.pdf"
    with open(s08_file, "rb") as f:
        r08_up = client.post("/api/invoices", files={"file": ("08_inv_apex_missing_fields.pdf", f, "application/pdf")})
    id_08 = r08_up.json()["id"]
    print(f"\nUploaded sample 08: id={id_08}")

    for _ in range(30):
        time.sleep(1.0)
        det08 = client.get(f"/api/invoices/{id_08}").json()
        if det08["status"] in ("completed", "failed"):
            break

    print(f"Sample 08 finished with decision={det08['decision']}, final_status={det08['final_status']}")
    print(f"Sample 08 explanation_source: {det08['explanation_source']}")
    print(f"Sample 08 explanation: {det08['explanation']}")
    print(f"Sample 08 reasons: {det08['reasons']}")
    print(f"Sample 08 po: {det08['po']}")

    # 4. Live polling proof with STAGE_DELAY_MS=400
    print("\n--- Live Polling Proof (STAGE_DELAY_MS=400) ---")
    s01_file = samples_dir / "01_inv_northwind_clean.pdf"
    with open(s01_file, "rb") as f:
        r01_up = client.post("/api/invoices", files={"file": ("01_inv_northwind_clean.pdf", f, "application/pdf")})
    id_01 = r01_up.json()["id"]
    print(f"Uploaded sample 01 for delayed polling: id={id_01}")

    # Call /events 3 times ~1s apart
    for poll_num in range(1, 4):
        time.sleep(1.0)
        ev_resp = client.get(f"/api/invoices/{id_01}/events?after_seq=0").json()
        print(f"Poll #{poll_num} (~{poll_num}s): status={ev_resp.get('status')}, events_returned={len(ev_resp.get('events', []))}")
        stages_seen = [e['stage'] + ':' + e['status'] for e in ev_resp.get('events', [])]
        print(f"  Stages: {stages_seen}")

    # Wait for 01 to complete
    for _ in range(30):
        time.sleep(1.0)
        det01 = client.get(f"/api/invoices/{id_01}").json()
        if det01["status"] in ("completed", "failed"):
            break
    print(f"Sample 01 final status: {det01['status']}, decision={det01['decision']}, total_events={det01['events_count']}")


if __name__ == "__main__":
    run_verification()
