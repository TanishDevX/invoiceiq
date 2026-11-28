"""Smoke test script for the InvoiceIQ REST API and event streaming.

Usage:
    python -m scripts.api_smoke [--base-url http://127.0.0.1:8000]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import httpx

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "samples"
MANIFEST_PATH = SAMPLES_DIR / "manifest.json"


def main():
    parser = argparse.ArgumentParser(description="InvoiceIQ API Smoke Test.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000", help="FastAPI server base URL.")
    parser.add_argument("--timeout", type=float, default=60.0, help="Per-invoice polling timeout (seconds).")
    args = parser.parse_args()

    base_url = args.base_url.rstrip("/")
    client = httpx.Client(base_url=base_url, timeout=30.0)

    print(f"Connecting to InvoiceIQ API at {base_url}...")
    try:
        health_resp = client.get("/api/health")
        print(f"Health check: {health_resp.status_code} -> {health_resp.json()}")
    except Exception as e:
        print(f"Error connecting to server at {base_url}: {e}", file=sys.stderr)
        print("Please ensure uvicorn is running: uvicorn app.main:app --port 8000", file=sys.stderr)
        sys.exit(1)

    # 1. Reset demo data
    print("\n1. Resetting demo database via POST /api/admin/reset...")
    reset_resp = client.post("/api/admin/reset")
    if reset_resp.status_code != 200:
        print(f"Reset failed: {reset_resp.status_code} {reset_resp.text}", file=sys.stderr)
        sys.exit(1)
    print(f"✓ Reset response: {reset_resp.json()}")

    # 2. Check samples endpoint
    print("\n2. Checking GET /api/samples...")
    samples_resp = client.get("/api/samples")
    if samples_resp.status_code != 200:
        print(f"Failed to get samples: {samples_resp.status_code}", file=sys.stderr)
        sys.exit(1)
    samples = samples_resp.json()
    print(f"✓ Found {len(samples)} sample files.")

    # 3. Load manifest for expected ground truth
    manifest = []
    if MANIFEST_PATH.exists():
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        manifest.sort(key=lambda x: x["file"])
    else:
        print(f"Warning: {MANIFEST_PATH} not found; proceeding with filenames only.")
        manifest = [{"file": s["filename"], "expected_decision": "UNKNOWN"} for s in samples]

    # Process each sample in order
    print("\n3. Processing all 10 sample invoices via POST /api/samples/{filename}/process and polling events...")
    results = []
    timelines: dict[str, list[dict]] = {}
    details: dict[str, dict] = {}

    for entry in manifest:
        fname = entry["file"]
        expected_dec = entry.get("expected_decision", "UNKNOWN")
        print(f"\nSubmitting {fname}...", end="", flush=True)

        resp = client.post(f"/api/samples/{fname}/process")
        if resp.status_code != 202:
            print(f" FAILED to submit: {resp.status_code} {resp.text}")
            continue

        inv_id = resp.json()["id"]
        print(f" (id: {inv_id[:8]}...) Polling events: ", end="", flush=True)

        # Poll events until completed or timeout
        start_time = time.time()
        last_seq = 0
        all_events = []
        inv_status = "queued"

        while time.time() - start_time < args.timeout:
            ev_resp = client.get(f"/api/invoices/{inv_id}/events", params={"after_seq": last_seq})
            if ev_resp.status_code == 200:
                ev_data = ev_resp.json()
                inv_status = ev_data.get("status", "unknown")
                new_events = ev_data.get("events", [])
                for ev in new_events:
                    all_events.append(ev)
                    last_seq = max(last_seq, ev["seq"])
                    print(f"[{ev['stage']}:{ev['status']}]", end="", flush=True)

                if inv_status in ("completed", "failed"):
                    break
            time.sleep(0.3)

        print(f" -> {inv_status.upper()}")
        timelines[fname] = all_events

        # Fetch full detail
        detail_resp = client.get(f"/api/invoices/{inv_id}")
        if detail_resp.status_code == 200:
            det = detail_resp.json()
            details[fname] = det
            actual_dec = det.get("decision") or "NONE"
            reason_codes = [r["code"] for r in det.get("reasons", [])]
            code_str = ",".join(reason_codes) if reason_codes else "OK"
            matched = (actual_dec == expected_dec)
            results.append((fname, str(expected_dec), str(actual_dec), "PASS" if matched else "FAIL", code_str))
        else:
            results.append((fname, str(expected_dec), "ERROR", "FAIL", "FETCH_ERROR"))

    # 4. Print Event Timeline for File 02 and File 08
    print("\n" + "=" * 90)
    print("TIMELINE FOR FILE 02 (02_inv_brightline_variance.pdf)")
    print("=" * 90)
    for ev in timelines.get("02_inv_brightline_variance.pdf", []):
        msg = f": {ev['message']}" if ev.get("message") else ""
        print(f"  Seq {ev['seq']:<2} | {ev['stage']:<18} | Status: {ev['status']:<8}{msg}")

    print("\n" + "=" * 90)
    print("TIMELINE FOR FILE 08 (08_inv_apex_missing_fields.pdf)")
    print("=" * 90)
    for ev in timelines.get("08_inv_apex_missing_fields.pdf", []):
        msg = f": {ev['message']}" if ev.get("message") else ""
        print(f"  Seq {ev['seq']:<2} | {ev['stage']:<18} | Status: {ev['status']:<8}{msg}")

    # 5. Print Comparison Table
    print("\n" + "=" * 90)
    print(f"{'File':<34} {'Expected':<10} {'Actual':<10} {'Status':<8} {'Reason Codes'}")
    print("=" * 90)
    all_matched = True
    for fn, exp, act, st, cd in results:
        if st != "PASS":
            all_matched = False
        print(f"{str(fn):<34} {str(exp):<10} {str(act):<10} {str(st):<8} {str(cd)}")
    print("=" * 90)

    # 6. Fetch and print Dashboard Summary
    print("\n" + "=" * 90)
    print("DASHBOARD SUMMARY (GET /api/dashboard/summary)")
    print("=" * 90)
    dash_resp = client.get("/api/dashboard/summary")
    if dash_resp.status_code == 200:
        dash = dash_resp.json()
        print(json.dumps(dash, indent=2))
    else:
        print(f"Failed to fetch dashboard summary: {dash_resp.status_code}")

    # 7. Check Explanations for 07 and 08
    print("\n" + "=" * 90)
    print("EXPLANATION VERIFICATIONS (A1 & A2)")
    print("=" * 90)
    det07 = details.get("07_inv_northwind_duplicate.pdf", {})
    print("File 07 (Duplicate) Decision & Reasons:")
    print(f"  Decision: {det07.get('decision')} | Reasons: {[r['code'] for r in det07.get('reasons', [])]}")
    print("File 07 Explanation:\n" + str(det07.get("explanation")))

    det08 = details.get("08_inv_apex_missing_fields.pdf", {})
    print("\nFile 08 (Missing Critical) Decision & Reasons:")
    print(f"  Decision: {det08.get('decision')} | Reasons: {[r['code'] for r in det08.get('reasons', [])]}")
    print("File 08 Explanation:\n" + str(det08.get("explanation")))

    if not all_matched:
        print("\nSmoke test finished with MISMATCHES.", file=sys.stderr)
        sys.exit(1)
    else:
        print("\n✓ Smoke test finished successfully. All 10 samples matched!")


if __name__ == "__main__":
    main()
