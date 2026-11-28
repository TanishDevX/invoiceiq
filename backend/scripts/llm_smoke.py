"""llm_smoke.py — sanity-check the LLM configuration.

Lists available Groq model IDs, verifies both configured models are present,
runs a tiny extraction on a hard-coded text, and reports the strategy + latency.
Never prints the API key.

Usage:
    python -m scripts.llm_smoke
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings
from app.llm import extract_invoice_data, list_available_models

SAMPLE_TEXT = """\
INVOICE
Acme Widgets Ltd
Invoice #: TEST-001
Date: 2026-01-15
Bill To: TestCo Inc.
PO Number: PO-TEST-99

Description          Qty   Unit Price   Amount
Widget Type A        10    $5.00        $50.00
Shipping             1     $10.00       $10.00

Subtotal: $60.00
Tax (10%): $6.00
Total: $66.00
"""


def main() -> None:
    print("=" * 60)
    print("InvoiceIQ — LLM Smoke Test")
    print("=" * 60)

    # List models
    print("\nFetching available Groq models …")
    try:
        models = list_available_models()
        print(f"  Found {len(models)} model(s):")
        for m in sorted(models):
            print(f"    - {m}")
    except Exception as e:
        print(f"  ERROR listing models: {e}")
        models = []

    # Verify configured models
    primary = settings.LLM_MODEL
    fallback = settings.LLM_FALLBACK_MODEL
    print(f"\nConfigured primary : {primary}")
    print(f"Configured fallback: {fallback}")

    if models:
        if primary not in models:
            print(f"  ⚠️  WARNING: '{primary}' not found in available models!")
        else:
            print(f"  ✓ Primary model confirmed.")
        if fallback not in models:
            print(f"  ⚠️  WARNING: '{fallback}' not found in available models!")
        else:
            print(f"  ✓ Fallback model confirmed.")

    # Run extraction
    print(f"\nRunning extraction with '{primary}' …")
    import time
    t0 = time.monotonic()
    try:
        data, strategy = extract_invoice_data(SAMPLE_TEXT, primary)
        latency_ms = int((time.monotonic() - t0) * 1000)
        print(f"  ✓ Extraction succeeded.")
        print(f"  Strategy : {strategy}")
        print(f"  Latency  : {latency_ms} ms")
        print(f"  Vendor   : {data.vendor_name}")
        print(f"  Inv #    : {data.invoice_number}")
        print(f"  Date     : {data.invoice_date}")
        print(f"  Total    : {data.total}")
        print(f"  PO Ref   : {data.po_reference}")
        print(f"  Confidence: {data.confidence.model_dump()}")
    except Exception as e:
        print(f"  ✗ Extraction FAILED: {e}")
        sys.exit(1)

    print("\nSmoke test passed.")


if __name__ == "__main__":
    main()
