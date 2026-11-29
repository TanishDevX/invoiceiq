"""Pre-warm the InvoiceIQ LLM extraction cache for all 10 sample PDFs, then reset demo state."""
from __future__ import annotations

import argparse
import sys

from e2e import SAMPLES_ORDERED, must_api, wait_for_done


def main() -> int:
    parser = argparse.ArgumentParser(description="Pre-warm InvoiceIQ extraction cache.")
    parser.add_argument("base_url", nargs="?", default="http://127.0.0.1:8000", help="Base URL of the running InvoiceIQ server")
    args = parser.parse_args()
    base = args.base_url.rstrip("/")

    print(f"Pre-warming extraction cache at {base}...")
    must_api(base, "/api/admin/reset", "POST")

    for filename, exp_decision, _ in SAMPLES_ORDERED:
        created = must_api(base, f"/api/samples/{filename}/process", "POST")
        inv = wait_for_done(base, created["id"])
        got_dec = inv.get("decision")
        print(f"  {filename}: decision={got_dec} (expected {exp_decision})")

    print("Resetting demo state (keeping ExtractionCache warm)...")
    must_api(base, "/api/admin/reset", "POST")
    print("Pre-warm complete! Demo is ready.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
