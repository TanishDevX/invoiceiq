"""Document ingestion: text-layer extraction with OCR fallback.

Supports PDF, PNG, JPG, JPEG.
Uses `import pymupdf` (not fitz) as required.
"""
from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import pymupdf  # PyMuPDF >= 1.24

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class IngestError(Exception):
    """Base class for all ingestion errors."""


class UnsupportedFileError(IngestError):
    """File type is not supported."""


class CorruptDocumentError(IngestError):
    """PDF or image is corrupt / unreadable."""


class EmptyDocumentError(IngestError):
    """No text could be extracted (< 20 characters)."""


class OCRUnavailableError(IngestError):
    """OCR engine is not installed; cannot process image-only documents."""


# ---------------------------------------------------------------------------
# OCR singleton (lazy-loaded)
# ---------------------------------------------------------------------------

_ocr_engine = None
_ocr_available: Optional[bool] = None


def _get_ocr_engine():
    global _ocr_engine, _ocr_available
    if _ocr_available is not None:
        if not _ocr_available:
            raise OCRUnavailableError(
                "RapidOCR is not installed. Install rapidocr-onnxruntime to process scanned documents."
            )
        return _ocr_engine

    try:
        from rapidocr_onnxruntime import RapidOCR  # type: ignore
        _ocr_engine = RapidOCR()
        _ocr_available = True
        logger.info("RapidOCR loaded (rapidocr_onnxruntime).")
    except ImportError:
        try:
            from rapidocr import RapidOCR  # type: ignore
            _ocr_engine = RapidOCR()
            _ocr_available = True
            logger.info("RapidOCR loaded (rapidocr).")
        except ImportError:
            _ocr_available = False
            raise OCRUnavailableError(
                "RapidOCR is not installed. Install rapidocr-onnxruntime to process scanned documents."
            )

    return _ocr_engine


# ---------------------------------------------------------------------------
# Dataclass result
# ---------------------------------------------------------------------------

SUPPORTED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg"}
_MIN_CHARS_PER_PAGE = 40     # below this we assume the PDF is scanned
_MIN_CHARS_AFTER_OCR = 20    # below this we raise EmptyDocumentError
_OCR_DPI = 200


@dataclass
class ExtractedDocument:
    text: str
    method: str                 # "text_layer" | "ocr"
    page_count: int
    char_count: int
    ocr_confidence: Optional[float]
    file_hash: str              # sha256 hex of raw bytes
    warnings: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _boxes_to_text(ocr_result) -> tuple[str, float]:
    """Convert RapidOCR result boxes into a string and mean confidence.

    ocr_result is a list of [box, text, confidence] or similar.
    Groups boxes into lines by y-coordinate proximity.
    """
    if not ocr_result:
        return "", 0.0

    items = []
    for entry in ocr_result:
        if entry is None:
            continue
        # entry: [[x0,y0],[x1,y0],[x1,y1],[x0,y1]], text, conf
        box, text, conf = entry[0], entry[1], float(entry[2]) if len(entry) > 2 else 1.0
        ys = [pt[1] for pt in box]
        xs = [pt[0] for pt in box]
        y_center = sum(ys) / len(ys)
        x_left = min(xs)
        height = max(ys) - min(ys)
        items.append((y_center, x_left, height, text, conf))

    if not items:
        return "", 0.0

    # Sort by y_center then x_left
    items.sort(key=lambda t: (t[0], t[1]))

    # Group into lines: boxes whose y_center is within 0.6 * height of previous group
    lines: list[list[tuple]] = []
    current_line: list[tuple] = []
    for item in items:
        y_c, x_l, h, txt, conf = item
        if not current_line:
            current_line.append(item)
        else:
            ref_h = current_line[0][2] if current_line[0][2] > 0 else h
            if abs(y_c - current_line[0][0]) <= 0.6 * ref_h:
                current_line.append(item)
            else:
                lines.append(current_line)
                current_line = [item]
    if current_line:
        lines.append(current_line)

    text_lines = []
    all_confs = []
    for line in lines:
        line.sort(key=lambda t: t[1])
        text_lines.append(" ".join(t[3] for t in line))
        all_confs.extend(t[4] for t in line)

    mean_conf = sum(all_confs) / len(all_confs) if all_confs else 0.0
    return "\n".join(text_lines), mean_conf


def _run_ocr_on_image(img_bytes: bytes) -> tuple[str, float]:
    """Run OCR on raw PNG/JPEG bytes; return (text, mean_confidence)."""
    import numpy as np
    from PIL import Image
    import io

    engine = _get_ocr_engine()

    # Convert to numpy array for RapidOCR
    img = Image.open(io.BytesIO(img_bytes)).convert("L")  # grayscale
    arr = np.array(img)

    result, elapse = engine(arr)
    if not result:
        return "", 0.0
    return _boxes_to_text(result)


def _ocr_pdf_page(page: pymupdf.Page) -> tuple[str, float]:
    """Render a PDF page to an image at OCR_DPI and run OCR."""
    mat = pymupdf.Matrix(_OCR_DPI / 72, _OCR_DPI / 72)
    pix = page.get_pixmap(matrix=mat, colorspace=pymupdf.csGRAY)
    img_bytes = pix.tobytes("png")
    return _run_ocr_on_image(img_bytes)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def extract_document(
    source: "str | Path | bytes",
    filename: str,
) -> ExtractedDocument:
    """Extract text from a PDF or image file.

    Args:
        source: File path (str/Path) or raw bytes.
        filename: Used to determine file type from extension.

    Returns:
        ExtractedDocument with extracted text and metadata.

    Raises:
        UnsupportedFileError: for unsupported file types.
        CorruptDocumentError: if the file cannot be parsed.
        EmptyDocumentError: if fewer than 20 characters are extracted.
        OCRUnavailableError: if OCR is needed but not installed.
    """
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise UnsupportedFileError(
            f"File type '{ext}' is not supported. Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
        )

    # Load bytes
    if isinstance(source, bytes):
        raw_bytes = source
    else:
        path = Path(source)
        try:
            raw_bytes = path.read_bytes()
        except (OSError, IOError) as e:
            raise CorruptDocumentError(f"Cannot read file '{filename}': {e}") from e

    file_hash = _sha256(raw_bytes)
    warnings: list[str] = []

    # --- IMAGE ---
    if ext in {".png", ".jpg", ".jpeg"}:
        try:
            text, conf = _run_ocr_on_image(raw_bytes)
        except OCRUnavailableError:
            raise
        except Exception as e:
            raise CorruptDocumentError(f"Cannot process image '{filename}': {e}") from e

        if len(text.strip()) < _MIN_CHARS_AFTER_OCR:
            raise EmptyDocumentError(
                f"OCR produced fewer than {_MIN_CHARS_AFTER_OCR} characters from '{filename}'."
            )
        return ExtractedDocument(
            text=text,
            method="ocr",
            page_count=1,
            char_count=len(text),
            ocr_confidence=round(conf, 4),
            file_hash=file_hash,
            warnings=warnings,
        )

    # --- PDF ---
    try:
        doc = pymupdf.open(stream=raw_bytes, filetype="pdf")
    except Exception as e:
        raise CorruptDocumentError(f"Cannot open PDF '{filename}': {e}") from e

    page_count = len(doc)
    if page_count == 0:
        raise CorruptDocumentError(f"PDF '{filename}' has no pages.")

    # Try text layer first
    pages_text: list[str] = []
    for page in doc:
        pages_text.append(page.get_text("text", sort=True))

    full_text = "\n".join(pages_text)
    total_chars = len(full_text.strip())

    if total_chars >= _MIN_CHARS_PER_PAGE * page_count:
        # Good text layer
        doc.close()
        return ExtractedDocument(
            text=full_text,
            method="text_layer",
            page_count=page_count,
            char_count=len(full_text),
            ocr_confidence=None,
            file_hash=file_hash,
            warnings=warnings,
        )

    # Fallback to OCR
    warnings.append(
        f"Text layer yielded only {total_chars} chars ({page_count} pages); falling back to OCR."
    )

    ocr_texts: list[str] = []
    ocr_confs: list[float] = []

    for page in doc:
        try:
            pg_text, conf = _ocr_pdf_page(page)
            ocr_texts.append(pg_text)
            ocr_confs.append(conf)
        except OCRUnavailableError:
            doc.close()
            raise
        except Exception as e:
            warnings.append(f"OCR failed on page {page.number + 1}: {e}")
            ocr_texts.append("")
            ocr_confs.append(0.0)

    doc.close()

    combined = "\n".join(ocr_texts)
    mean_conf = sum(ocr_confs) / len(ocr_confs) if ocr_confs else 0.0

    if len(combined.strip()) < _MIN_CHARS_AFTER_OCR:
        raise EmptyDocumentError(
            f"OCR produced fewer than {_MIN_CHARS_AFTER_OCR} characters from '{filename}'."
        )

    return ExtractedDocument(
        text=combined,
        method="ocr",
        page_count=page_count,
        char_count=len(combined),
        ocr_confidence=round(mean_conf, 4),
        file_hash=file_hash,
        warnings=warnings,
    )
