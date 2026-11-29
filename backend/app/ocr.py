"""Pluggable OCR provider layer: auto | local | ocrspace | none."""
from __future__ import annotations

import importlib.util
import io
import logging
from typing import Optional

import httpx
from PIL import Image

from app.config import settings

logger = logging.getLogger(__name__)

_OCR_SPACE_URL = "https://api.ocr.space/parse/image"
_OCR_SPACE_MAX_BYTES = 1_000_000  # 1 MB free-tier limit
_OCR_SPACE_TIMEOUT_S = 20.0

_local_engine = None


class OCRUnavailableError(Exception):
    """Raised when OCR is unavailable or fails."""


def _local_importable() -> bool:
    return (
        importlib.util.find_spec("rapidocr_onnxruntime") is not None
        or importlib.util.find_spec("rapidocr") is not None
    )


def resolve_ocr_provider(
    provider_setting: Optional[str] = None,
    ocr_space_key: Optional[str] = None,
) -> str:
    """Resolve effective OCR provider: 'local', 'ocrspace', or 'none'."""
    raw = (provider_setting if provider_setting is not None else settings.OCR_PROVIDER).strip().lower()
    key = (ocr_space_key if ocr_space_key is not None else settings.OCR_SPACE_API_KEY).strip()

    if raw == "local":
        return "local" if _local_importable() else "none"
    if raw == "ocrspace":
        return "ocrspace" if key else "none"
    if raw == "none":
        return "none"
    # Default: auto
    if _local_importable():
        return "local"
    if key:
        return "ocrspace"
    return "none"


def is_ocr_available() -> bool:
    return resolve_ocr_provider() != "none"


def _get_local_engine():
    global _local_engine
    if _local_engine is not None:
        return _local_engine
    try:
        from rapidocr_onnxruntime import RapidOCR  # type: ignore
        _local_engine = RapidOCR()
        logger.info("RapidOCR loaded (rapidocr_onnxruntime).")
        return _local_engine
    except ImportError:
        try:
            from rapidocr import RapidOCR  # type: ignore
            _local_engine = RapidOCR()
            logger.info("RapidOCR loaded (rapidocr).")
            return _local_engine
        except ImportError as exc:
            raise OCRUnavailableError("Scanned document: OCR is not available on this instance") from exc


def _run_local_ocr(img_bytes: bytes) -> tuple[str, float]:
    import numpy as np

    engine = _get_local_engine()
    img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    arr = np.array(img)
    result, _ = engine(arr)
    if not result:
        return "", 0.0
    lines: list[str] = []
    confs: list[float] = []
    for item in result:
        if len(item) >= 3:
            text = str(item[1]).strip()
            conf = float(item[2])
            if text:
                lines.append(text)
                confs.append(conf)
    avg_conf = sum(confs) / len(confs) if confs else 0.0
    return "\n".join(lines), avg_conf


def _compress_jpeg_under_limit(img_bytes: bytes, max_bytes: int = _OCR_SPACE_MAX_BYTES) -> bytes:
    if len(img_bytes) <= max_bytes:
        return img_bytes
    img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    for quality in (85, 70, 55, 40, 25):
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality, optimize=True)
        data = buf.getvalue()
        if len(data) <= max_bytes:
            return data
    # Last resort: downscale by 50%
    w, h = img.size
    img = img.resize((max(1, w // 2), max(1, h // 2)), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=60, optimize=True)
    return buf.getvalue()


def parse_ocrspace_response(payload: dict) -> tuple[str, float]:
    """Parse OCR.space JSON response, raising OCRUnavailableError on body-level errors."""
    if payload.get("IsErroredOnProcessing"):
        err = payload.get("ErrorMessage") or payload.get("ErrorDetails") or "unknown processing error"
        if isinstance(err, list):
            err = "; ".join(str(x) for x in err)
        raise OCRUnavailableError(f"OCR service failed: {str(err)[:160]}")

    parsed_results = payload.get("ParsedResults") or []
    if not parsed_results:
        raise OCRUnavailableError("OCR service failed: empty ParsedResults")

    texts: list[str] = []
    for item in parsed_results:
        if item.get("ErrorMessage"):
            raise OCRUnavailableError(f"OCR service failed: {str(item['ErrorMessage'])[:160]}")
        txt = str(item.get("ParsedText") or "").strip()
        if txt:
            texts.append(txt)

    if not texts:
        return "", 0.0
    return "\n".join(texts), 0.85


def _run_ocrspace(img_bytes: bytes, client: Optional[httpx.Client] = None) -> tuple[str, float]:
    key = settings.OCR_SPACE_API_KEY.strip()
    if not key:
        raise OCRUnavailableError("Scanned document: OCR is not available on this instance")

    compressed = _compress_jpeg_under_limit(img_bytes)
    last_err: Optional[Exception] = None

    for attempt in range(2):  # 1 initial attempt + 1 retry
        try:
            if client is not None:
                resp = client.post(
                    _OCR_SPACE_URL,
                    headers={"apikey": key},
                    data={
                        "OCREngine": "2",
                        "isOverlayRequired": "false",
                        "language": "eng",
                    },
                    files={"file": ("page.jpg", compressed, "image/jpeg")},
                    timeout=_OCR_SPACE_TIMEOUT_S,
                )
            else:
                with httpx.Client(timeout=_OCR_SPACE_TIMEOUT_S) as c:
                    resp = c.post(
                        _OCR_SPACE_URL,
                        headers={"apikey": key},
                        data={
                            "OCREngine": "2",
                            "isOverlayRequired": "false",
                            "language": "eng",
                        },
                        files={"file": ("page.jpg", compressed, "image/jpeg")},
                    )
            resp.raise_for_status()
            return parse_ocrspace_response(resp.json())
        except OCRUnavailableError:
            raise
        except Exception as exc:
            last_err = exc
            logger.warning("OCR.space attempt %d failed: %s", attempt + 1, type(exc).__name__)

    raise OCRUnavailableError(f"OCR service failed: {type(last_err).__name__ if last_err else 'request error'}")


def run_ocr_on_image(img_bytes: bytes) -> tuple[str, float]:
    """Run OCR using the resolved provider; raises OCRUnavailableError if none/failed."""
    provider = resolve_ocr_provider()
    if provider == "local":
        return _run_local_ocr(img_bytes)
    if provider == "ocrspace":
        return _run_ocrspace(img_bytes)
    raise OCRUnavailableError("Scanned document: OCR is not available on this instance")
