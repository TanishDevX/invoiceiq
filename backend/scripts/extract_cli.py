"""extract_cli.py — CLI for document ingestion and LLM extraction.

Usage:
    python -m scripts.extract_cli <path> [--no-cache] [--text-only]

Options:
    --no-cache    Bypass the extraction cache and always call the LLM.
    --text-only   Only run ingestion; skip LLM extraction.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.pipeline.ingest import extract_document


def main() -> None:
    parser = argparse.ArgumentParser(description="InvoiceIQ document extractor CLI.")
    parser.add_argument("path", help="Path to PDF or image file.")
    parser.add_argument("--no-cache", action="store_true", help="Bypass cache.")
    parser.add_argument("--text-only", action="store_true", help="Ingest only; skip LLM.")
    args = parser.parse_args()

    path = Path(args.path)
    if not path.exists() and str(path).startswith("backend"):
        alt = Path(*path.parts[1:])
        if alt.exists():
            path = alt

    if not path.exists():
        print(f"Error: file not found: {path}", file=sys.stderr)
        sys.exit(1)

    # Ingest
    print(f"\n{'='*60}")
    print(f"File   : {path.name}")
    print(f"{'='*60}")

    doc = extract_document(path, path.name)

    print(f"Method      : {doc.method}")
    print(f"Pages       : {doc.page_count}")
    print(f"Chars       : {doc.char_count}")
    if doc.ocr_confidence is not None:
        print(f"OCR Conf.   : {doc.ocr_confidence:.4f}")
    print(f"File hash   : {doc.file_hash[:12]}…")
    if doc.warnings:
        for w in doc.warnings:
            print(f"⚠  {w}")

    lines = doc.text.splitlines()
    print(f"\n--- Text (first 30 lines of {len(lines)}) ---")
    for ln in lines[:30]:
        print(ln)

    if args.text_only:
        return

    # LLM extraction
    print(f"\n{'='*60}")
    print("LLM Extraction")
    print(f"{'='*60}")

    from app.database import SessionLocal, init_db
    from app.pipeline.extract_fields import extract_with_cache

    init_db()
    with SessionLocal() as session:
        result = extract_with_cache(
            session=session,
            file_hash=doc.file_hash,
            text=doc.text,
            use_cache=not args.no_cache,
        )

    print(f"Model used  : {result.model_used}")
    print(f"Strategy    : {result.strategy}")
    print(f"From cache  : {result.from_cache}")
    print(f"Latency     : {result.latency_ms} ms")
    print("\n--- Extracted JSON ---")
    print(result.data.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
