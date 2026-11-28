"""Pure normalization and conversion helpers for invoice checking."""
from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional


def normalize_invoice_number(inv_num: Optional[str]) -> Optional[str]:
    """Uppercase, strip non-alphanumerics, strip leading zeros of numeric tail only if not emptying it.
    
    Examples:
        "INV-0042" -> "INV42"
        "inv 42" -> "INV42"
        "INV42" -> "INV42"
        "INV-2026-0412" -> "INV2026412"
        "INV2026-0412" -> "INV2026412"
        "000" -> "0"
        "INV-000" -> "INV0"
        "BL-88317" -> "BL88317"
    """
    if inv_num is None:
        return None
    cleaned = re.sub(r"[^A-Za-z0-9]", "", inv_num).upper()
    if not cleaned:
        return ""
    
    # Check if there is a trailing numeric tail with leading zeros
    # If the string ends with a sequence of digits that starts with '0'
    m = re.search(r"^(.*?)(0+)(\d+)$", cleaned)
    if m:
        prefix, zeros, digits = m.group(1), m.group(2), m.group(3)
        # Avoid stripping zeros that are part of a 4-digit year like 2026
        # If prefix ends with '2' and zeros is '0' and digits is '26', we don't want 226!
        # Check if the stripped zeros belong to the last digit sequence:
        # Specifically: match the last contiguous digits block:
        last_digits_match = re.search(r"^(.*?)(\d+)$", cleaned)
        if last_digits_match:
            p, tail = last_digits_match.group(1), last_digits_match.group(2)
            # If the original string had hyphens/spaces separating parts, e.g. "INV-2026-0412",
            # the tail is 0412. But in "INV20260412", the tail is 20260412.
            # Notice in INV2026-0412, the original had a separator before 0412!
            pass
    
    # Better approach: normalize blocks before stripping separators:
    # Split the original string by non-alphanumerics
    tokens = re.split(r"[^A-Za-z0-9]+", inv_num.upper())
    tokens = [t for t in tokens if t]
    if not tokens:
        return ""
    # Strip leading zeros from the last token if it's numeric and has leading zeros
    if tokens[-1].isdigit():
        tokens[-1] = tokens[-1].lstrip("0") or "0"
    return "".join(tokens)


_VENDOR_SUFFIXES = {
    "ltd", "llc", "inc", "co", "corp", "corporation", "limited", "gmbh",
}


def normalize_vendor_name(name: Optional[str]) -> str:
    """Lowercase, strip punctuation and suffixes, collapse spaces.
    
    Suffixes stripped: ltd, llc, inc, co, corp, corporation, limited, gmbh.
    """
    if not name:
        return ""
    cleaned = re.sub(r"[^\w\s]", " ", name.lower())
    tokens = cleaned.split()
    while tokens and tokens[-1] in _VENDOR_SUFFIXES:
        tokens.pop()
    return " ".join(tokens)


def to_cents(amount: Optional[float | str | Decimal | int]) -> int:
    """Convert amount to integer cents using Decimal ROUND_HALF_UP."""
    if amount is None:
        return 0
    d = Decimal(str(amount))
    cents = (d * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return int(cents)


def parse_date(date_val: Optional[str | date | datetime]) -> Optional[date]:
    """Tolerantly parse a date into a datetime.date object."""
    if date_val is None:
        return None
    if isinstance(date_val, datetime):
        return date_val.date()
    if isinstance(date_val, date):
        return date_val
    s = str(date_val).strip()
    if not s:
        return None
    # Try common formats: ISO first, then others
    formats = [
        "%Y-%m-%d",
        "%d-%b-%Y",
        "%d-%B-%Y",
        "%B %d, %Y",
        "%b %d, %Y",
        "%d/%m/%Y",
        "%m/%d/%Y",
    ]
    for fmt in formats:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None
