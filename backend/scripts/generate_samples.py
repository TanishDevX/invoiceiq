"""Generate synthetic sample invoice PDFs for InvoiceIQ testing.

Produces 10 PDFs + manifest.json in backend/samples/.
Run from backend/:
    python -m scripts.generate_samples
"""
from __future__ import annotations

import io
import json
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import fitz  # PyMuPDF
from PIL import Image, ImageFilter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm, mm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "samples"
SAMPLES_DIR.mkdir(parents=True, exist_ok=True)

W, H = A4
styles = getSampleStyleSheet()


# ---------------------------------------------------------------------------
# Helper: build a PDF buffer and save it
# ---------------------------------------------------------------------------

def _save(buf: io.BytesIO, name: str) -> Path:
    out = SAMPLES_DIR / name
    out.write_bytes(buf.getvalue())
    print(f"  Wrote {name}")
    return out


def _doc(name: str, **kwargs) -> tuple[io.BytesIO, SimpleDocTemplate]:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, **kwargs)
    return buf, doc


# ---------------------------------------------------------------------------
# LAYOUT 1 – Classic bordered table  (01, 03, 04, 05, 08)
# ---------------------------------------------------------------------------

def _classic(
    name: str,
    vendor: str,
    inv_label: str,
    inv_number: str,
    inv_date: str,
    po_label: str,
    po_number: str | None,
    bill_to: str,
    lines: list[tuple[str, str, str, str]],  # (desc, qty, unit, amount)
    subtotal: str,
    tax_label: str,
    tax_amount: str,
    total: str,
    footer: str = "",
) -> None:
    buf, doc = _doc(name, leftMargin=2*cm, rightMargin=2*cm, topMargin=2*cm, bottomMargin=2*cm)
    story = []

    # Header
    hdr = [[
        Paragraph(f"<b>{vendor}</b>", styles["Heading2"]),
        Paragraph(f"<b>INVOICE</b>", styles["Heading1"]),
    ]]
    hdr_tbl = Table(hdr, colWidths=[10*cm, 7*cm])
    hdr_tbl.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 1, colors.black),
        ("BACKGROUND", (1, 0), (1, 0), colors.lightgrey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (1, 0), (1, 0), "CENTER"),
        ("PADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(hdr_tbl)
    story.append(Spacer(1, 0.5*cm))

    # Meta info
    meta_rows = [
        [f"{inv_label}:", inv_number, "Date:", inv_date],
    ]
    if po_number:
        meta_rows.append([f"{po_label}:", po_number, "", ""])
    meta_rows.append(["Bill To:", bill_to, "", ""])

    meta_tbl = Table(meta_rows, colWidths=[3.5*cm, 6.5*cm, 3*cm, 4*cm])
    meta_tbl.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (0, -1), colors.Color(0.95, 0.95, 0.95)),
        ("BACKGROUND", (2, 0), (2, -1), colors.Color(0.95, 0.95, 0.95)),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(meta_tbl)
    story.append(Spacer(1, 0.5*cm))

    # Line items
    line_data = [["Description", "Qty", "Unit Price", "Amount"]] + list(lines)
    line_tbl = Table(line_data, colWidths=[8*cm, 2*cm, 3.5*cm, 3.5*cm])
    line_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.Color(0.2, 0.2, 0.5)),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(line_tbl)
    story.append(Spacer(1, 0.3*cm))

    # Totals
    totals = [
        ["", "", "Subtotal:", subtotal],
        ["", "", tax_label, tax_amount],
        ["", "", Paragraph("<b>TOTAL DUE:</b>", styles["Normal"]), Paragraph(f"<b>{total}</b>", styles["Normal"])],
    ]
    tot_tbl = Table(totals, colWidths=[8*cm, 2*cm, 3.5*cm, 3.5*cm])
    tot_tbl.setStyle(TableStyle([
        ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
        ("LINEABOVE", (2, 2), (-1, 2), 1, colors.black),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(tot_tbl)

    if footer:
        story.append(Spacer(1, 0.5*cm))
        story.append(Paragraph(footer, styles["Italic"]))

    doc.build(story)
    _save(buf, name)


# ---------------------------------------------------------------------------
# LAYOUT 2 – Modern coloured header band  (02, 07, 09)
# ---------------------------------------------------------------------------

def _modern(
    name: str,
    vendor: str,
    inv_label: str,
    inv_number: str,
    inv_date: str,
    po_label: str,
    po_number: str | None,
    bill_to: str,
    lines: list[tuple[str, str, str, str]],
    total: str,
    footer: str = "",
    accent: colors.Color = colors.Color(0.1, 0.5, 0.8),
) -> None:
    buf, doc = _doc(name, leftMargin=2*cm, rightMargin=2*cm, topMargin=1.5*cm, bottomMargin=2*cm)
    story = []

    # Coloured header band
    band = [[
        Paragraph(f"<font color='white'><b>{vendor}</b></font>", styles["Heading2"]),
        Paragraph(f"<font color='white'><b>INVOICE</b></font>", styles["Heading1"]),
    ]]
    band_tbl = Table(band, colWidths=[10*cm, 7*cm])
    band_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), accent),
        ("ALIGN", (1, 0), (1, 0), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("PADDING", (0, 0), (-1, -1), 10),
    ]))
    story.append(band_tbl)
    story.append(Spacer(1, 0.5*cm))

    # Meta (two-column)
    meta_left = [
        ["Bill To:", bill_to],
    ]
    if po_number:
        meta_left.append([f"{po_label}:", po_number])
    meta_right = [
        [f"{inv_label}:", inv_number],
        ["Date:", inv_date],
    ]
    while len(meta_left) < len(meta_right):
        meta_left.append(["", ""])

    combined = [[ml[0], ml[1], mr[0], mr[1]] for ml, mr in zip(meta_left, meta_right)]
    meta_tbl = Table(combined, colWidths=[3*cm, 7*cm, 3*cm, 4*cm])
    meta_tbl.setStyle(TableStyle([
        ("PADDING", (0, 0), (-1, -1), 5),
        ("LINEBELOW", (0, -1), (-1, -1), 0.5, accent),
    ]))
    story.append(meta_tbl)
    story.append(Spacer(1, 0.4*cm))

    # Lines
    line_data = [["Description", "Qty", "Unit Price", "Amount"]] + list(lines)
    line_tbl = Table(line_data, colWidths=[8*cm, 2*cm, 3.5*cm, 3.5*cm])
    line_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), accent),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.Color(0.95, 0.97, 1.0)]),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.lightgrey),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(line_tbl)
    story.append(Spacer(1, 0.3*cm))

    # Total
    tot = Table([["", "", Paragraph(f"<b>TOTAL DUE: {total}</b>", styles["Normal"])]],
                colWidths=[8*cm, 2*cm, 7*cm])
    tot.setStyle(TableStyle([
        ("ALIGN", (2, 0), (2, 0), "RIGHT"),
        ("LINEABOVE", (0, 0), (-1, 0), 1, accent),
        ("PADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(tot)

    if footer:
        story.append(Spacer(1, 0.5*cm))
        story.append(Paragraph(footer, styles["Italic"]))

    doc.build(story)
    _save(buf, name)


# ---------------------------------------------------------------------------
# LAYOUT 3 – Minimal plain text  (06 source, 10)
# ---------------------------------------------------------------------------

def _minimal(
    name: str,
    vendor: str,
    inv_label: str,
    inv_number: str | None,
    inv_date: str | None,
    po_label: str | None,
    po_number: str | None,
    bill_to: str,
    lines: list[tuple[str, str]],  # (desc, amount) – simpler
    total: str,
    footer: str = "",
) -> None:
    buf, doc = _doc(name, leftMargin=2.5*cm, rightMargin=2.5*cm, topMargin=3*cm, bottomMargin=2*cm)
    story = []

    story.append(Paragraph(vendor, styles["Heading2"]))
    story.append(Spacer(1, 0.3*cm))

    if inv_number:
        story.append(Paragraph(f"{inv_label}: {inv_number}", styles["Normal"]))
    if inv_date:
        story.append(Paragraph(f"Date: {inv_date}", styles["Normal"]))
    if po_number:
        story.append(Paragraph(f"{po_label}: {po_number}", styles["Normal"]))
    story.append(Paragraph(f"Bill To: {bill_to}", styles["Normal"]))
    story.append(Spacer(1, 0.5*cm))

    for desc, amt in lines:
        story.append(Paragraph(f"  {desc}  .......  {amt}", styles["Normal"]))
    story.append(Spacer(1, 0.3*cm))
    story.append(Paragraph(f"TOTAL: {total}", styles["Heading3"]))

    if footer:
        story.append(Spacer(1, 0.5*cm))
        story.append(Paragraph(footer, styles["Italic"]))

    doc.build(story)
    _save(buf, name)


# ---------------------------------------------------------------------------
# LAYOUT 4 – Single bundled-line statement  (10 uses modern with one line)
# ---------------------------------------------------------------------------

# (Reuses _modern with one line and footer note)


# ---------------------------------------------------------------------------
# Individual invoice generators
# ---------------------------------------------------------------------------

def inv_01():
    _classic(
        "01_inv_northwind_clean.pdf",
        vendor="Northwind Office Supplies Inc.",
        inv_label="Invoice #",
        inv_number="INV-2026-0412",
        inv_date="2026-11-03",
        po_label="PO Number",
        po_number="PO-2026-1001",
        bill_to="Globex Manufacturing Corp.",
        lines=[
            ("Ergonomic office chairs", "8", "$850.00", "$6,800.00"),
            ("Standing desk converters", "6", "$600.00", "$3,600.00"),
            ("Desk supplies bundle", "1", "$1,000.00", "$1,000.00"),
        ],
        subtotal="$11,400.00",
        tax_label="Tax (8%):",
        tax_amount="$912.00",
        total="$12,312.00",
    )


def inv_02():
    _modern(
        "02_inv_brightline_variance.pdf",
        vendor="Brightline Logistics LLC",
        inv_label="Inv No.",
        inv_number="BL-88317",
        inv_date="05-Nov-2026",
        po_label="Your Ref",
        po_number="PO-2026-1002",
        bill_to="Globex Manufacturing Corp.",
        lines=[
            ("Freight Lane A", "1", "$4,100.00", "$4,100.00"),
            ("Freight Lane B", "1", "$3,850.00", "$3,850.00"),
            ("Fuel surcharge", "1", "$1,012.50", "$1,012.50"),
        ],
        total="$8,962.50",
        footer="Tax: $0.00 | Payment due within 30 days.",
    )


def inv_03():
    _classic(
        "03_inv_meridian_split_1.pdf",
        vendor="Meridian Facilities Management",
        inv_label="Document No.",
        inv_number="MFM-2026-117",
        inv_date="31-Oct-2026",
        po_label="Purchase Order",
        po_number="PO-2026-1004",
        bill_to="Globex Manufacturing Corp.",
        lines=[
            ("Q3 maintenance instalment 1 of 3", "1", "$20,000.00", "$20,000.00"),
        ],
        subtotal="$20,000.00",
        tax_label="Tax:",
        tax_amount="$0.00",
        total="$20,000.00",
    )


def inv_04():
    _classic(
        "04_inv_meridian_split_2.pdf",
        vendor="Meridian Facilities Management",
        inv_label="Document No.",
        inv_number="MFM-2026-131",
        inv_date="November 14, 2026",
        po_label="Purchase Order",
        po_number="PO-2026-1004",
        bill_to="Globex Manufacturing Corp.",
        lines=[
            ("Q4 maintenance instalment 2 of 3", "1", "$20,000.00", "$20,000.00"),
        ],
        subtotal="$20,000.00",
        tax_label="Tax:",
        tax_amount="$0.00",
        total="$20,000.00",
    )


def inv_05():
    _classic(
        "05_inv_meridian_split_3.pdf",
        vendor="Meridian Facilities Management",
        inv_label="Document No.",
        inv_number="MFM-2026-142",
        inv_date="24-Nov-2026",
        po_label="Purchase Order",
        po_number="PO-2026-1004",
        bill_to="Globex Manufacturing Corp.",
        lines=[
            ("Q4 maintenance instalment 3 of 3", "1", "$15,000.00", "$15,000.00"),
        ],
        subtotal="$15,000.00",
        tax_label="Tax:",
        tax_amount="$0.00",
        total="$15,000.00",
    )


def inv_06():
    """Scanned image-only PDF: no text layer."""
    # First generate a clean text PDF to render from
    tmp_name = "06_tmp_orion_clean.pdf"
    _minimal(
        tmp_name,
        vendor="Orion Packaging Co.",
        inv_label="Inv No.",
        inv_number="ORN-5521",
        inv_date="10-Nov-2026",
        po_label=None,
        po_number=None,  # NO PO reference
        bill_to="Globex Manufacturing Corp.",
        lines=[
            ("Corrugated boxes 24x18x12 (2000 x $3.20)", "$6,400.00"),
            ("Corrugated boxes 12x12x8  (2000 x $1.60)", "$3,200.00"),
        ],
        total="$9,600.00",
    )

    # Render clean PDF page to image
    tmp_path = SAMPLES_DIR / tmp_name
    src = fitz.open(str(tmp_path))
    page = src[0]
    mat = fitz.Matrix(2.0, 2.0)  # 2x zoom → ~144 dpi
    pix = page.get_pixmap(matrix=mat, colorspace=fitz.csGRAY)
    src.close()
    tmp_path.unlink()

    # PIL post-processing: grayscale, rotate, noise, blur
    img = Image.frombytes("L", (pix.width, pix.height), pix.samples)
    img = img.rotate(1.2, expand=True, fillcolor=255)

    # Light gaussian noise
    import numpy as np
    arr = np.array(img, dtype=np.float32)
    noise = np.random.normal(0, 4, arr.shape).astype(np.float32)
    arr = np.clip(arr + noise, 0, 255).astype(np.uint8)
    img = Image.fromarray(arr, mode="L")

    # Slight blur
    img = img.filter(ImageFilter.GaussianBlur(radius=0.6))

    # Save as image-only PDF
    img_buf = io.BytesIO()
    img.save(img_buf, format="PNG")
    img_buf.seek(0)

    out_pdf = fitz.open()
    page_rect = fitz.Rect(0, 0, img.width / 2, img.height / 2)  # 72 dpi equivalent
    new_page = out_pdf.new_page(width=page_rect.width, height=page_rect.height)
    new_page.insert_image(page_rect, stream=img_buf.read())
    out_path = SAMPLES_DIR / "06_inv_orion_scanned.pdf"
    out_pdf.save(str(out_path))
    out_pdf.close()
    print("  Wrote 06_inv_orion_scanned.pdf")


def inv_07():
    """Duplicate of invoice 01, different layout, number written without hyphen."""
    _modern(
        "07_inv_northwind_duplicate.pdf",
        vendor="Northwind Office Supplies Inc.",
        inv_label="Inv No.",
        inv_number="INV2026-0412",   # variant spelling
        inv_date="2026-11-03",
        po_label="Your Ref",
        po_number="PO-2026-1001",
        bill_to="Globex Manufacturing Corp.",
        lines=[
            ("Ergonomic office chairs (8 x $850.00)", "8", "$850.00", "$6,800.00"),
            ("Standing desk converters (6 x $600.00)", "6", "$600.00", "$3,600.00"),
            ("Desk supplies bundle", "1", "$1,000.00", "$1,000.00"),
        ],
        total="$12,312.00",
        footer="Subtotal $11,400.00 | Tax 8% $912.00",
        accent=colors.Color(0.2, 0.5, 0.2),
    )


def inv_08():
    """Missing invoice number and date."""
    _minimal(
        "08_inv_apex_missing_fields.pdf",
        vendor="Apex Cloud Services Ltd",
        inv_label="Invoice #",
        inv_number=None,       # NO invoice number
        inv_date=None,         # NO date
        po_label="Purchase Order",
        po_number="PO-2026-1003",
        bill_to="Globex Manufacturing Corp.",
        lines=[
            ("Cloud hosting - November", "$2,000.00"),
        ],
        total="$2,000.00",
    )


def inv_09():
    _modern(
        "09_inv_zenith_unknown_vendor.pdf",
        vendor="Zenith Ventures LLC",
        inv_label="Invoice #",
        inv_number="INV-7781",
        inv_date="12-Nov-2026",
        po_label="Purchase Order",
        po_number="PO-2026-1007",   # references Helios PO
        bill_to="Globex Manufacturing Corp.",
        lines=[
            ("Consulting services", "1", "$4,500.00", "$4,500.00"),
        ],
        total="$4,500.00",
        accent=colors.Color(0.6, 0.1, 0.1),
    )


def inv_10():
    """Single bundled line, tax embedded in total."""
    _modern(
        "10_inv_vertex_tax_embedded.pdf",
        vendor="Vertex Marketing Agency",
        inv_label="Document No.",
        inv_number="VMA-2290",
        inv_date="18-Nov-2026",
        po_label="Your Ref",
        po_number="PO-2026-1005",
        bill_to="Globex Manufacturing Corp.",
        lines=[
            ("Integrated marketing campaign - Q4 (all-inclusive)", "1", "$18,000.00", "$18,000.00"),
        ],
        total="$18,000.00",
        footer="All amounts inclusive of applicable taxes.",
        accent=colors.Color(0.5, 0.1, 0.5),
    )


# ---------------------------------------------------------------------------
# Manifest
# ---------------------------------------------------------------------------

MANIFEST = [
    {
        "file": "01_inv_northwind_clean.pdf",
        "scenario": "Clean match – amounts and PO align exactly",
        "expected_decision": "APPROVE",
        "notes": "Process BEFORE 07 to establish the duplicate baseline.",
    },
    {
        "file": "02_inv_brightline_variance.pdf",
        "scenario": "Invoice total ($8,962.50) is 2.43% above PO amount ($8,750.00)",
        "expected_decision": "REVIEW",
        "notes": "Tolerance check: over-billing by 2.43%.",
    },
    {
        "file": "03_inv_meridian_split_1.pdf",
        "scenario": "Split PO instalment 1 of 3 ($20,000 of $50,000)",
        "expected_decision": "APPROVE",
        "notes": "Process 03 -> 04 -> 05 in order for cumulative balance tracking.",
    },
    {
        "file": "04_inv_meridian_split_2.pdf",
        "scenario": "Split PO instalment 2 of 3 ($20,000; cumulative $40,000)",
        "expected_decision": "APPROVE",
        "notes": "Cumulative $40,000 still within $50,000 PO.",
    },
    {
        "file": "05_inv_meridian_split_3.pdf",
        "scenario": "Split PO instalment 3 of 3 ($15,000; cumulative $55,000 vs PO $50,000)",
        "expected_decision": "REJECT",
        "notes": "Cumulative total exceeds PO by $5,000.",
    },
    {
        "file": "06_inv_orion_scanned.pdf",
        "scenario": "Scanned image-only PDF; no PO reference on document",
        "expected_decision": "REVIEW",
        "notes": "PO must be inferred from vendor lookup -> PO-2026-1006.",
    },
    {
        "file": "07_inv_northwind_duplicate.pdf",
        "scenario": "Duplicate of invoice 01 in different layout (number: INV2026-0412)",
        "expected_decision": "REJECT",
        "notes": "Must process AFTER 01. Normalised invoice number matches INV-2026-0412.",
    },
    {
        "file": "08_inv_apex_missing_fields.pdf",
        "scenario": "Invoice number and date are absent",
        "expected_decision": "HOLD",
        "notes": "Cannot approve without invoice number and date.",
    },
    {
        "file": "09_inv_zenith_unknown_vendor.pdf",
        "scenario": "Vendor Zenith Ventures LLC is not in the vendor master",
        "expected_decision": "REJECT",
        "notes": "Also references PO-2026-1007 which belongs to Helios IT Consulting.",
    },
    {
        "file": "10_inv_vertex_tax_embedded.pdf",
        "scenario": "Single bundled line; tax included in total (no separate tax line)",
        "expected_decision": "APPROVE",
        "notes": "Total $18,000 matches PO-2026-1005 exactly.",
    },
]


def write_manifest() -> None:
    out = SAMPLES_DIR / "manifest.json"
    out.write_text(json.dumps(MANIFEST, indent=2), encoding="utf-8")
    print("  Wrote manifest.json")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    print("Generating sample invoices …")
    inv_01()
    inv_02()
    inv_03()
    inv_04()
    inv_05()
    inv_06()
    inv_07()
    inv_08()
    inv_09()
    inv_10()
    write_manifest()
    print("Done.")


if __name__ == "__main__":
    main()
