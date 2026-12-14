"""Formatting helpers shared by the UI, the AI layer and the PDF generator."""
from __future__ import annotations

import math
import re
from typing import Any, Optional

MISSING = "n/a"


def is_number(value: Any) -> bool:
    """True for finite real numbers (bool excluded)."""
    if isinstance(value, bool):
        return False
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def fmt_number(value: Optional[float], decimals: int = 0) -> str:
    if not is_number(value):
        return MISSING
    text = f"{float(value):,.{decimals}f}"
    return "0" if text in ("-0", "-0.0", "-0.00") else text


def fmt_money(value: Optional[float], currency: Optional[str] = None, decimals: int = 0) -> str:
    if not is_number(value):
        return MISSING
    suffix = f" {currency}" if currency else ""
    return f"{fmt_number(value, decimals)}{suffix}"


def fmt_pct(value: Optional[float], decimals: int = 1) -> str:
    """`value` is a fraction (0.153 -> 15.3%)."""
    if not is_number(value):
        return MISSING
    return f"{float(value) * 100:,.{decimals}f}%"


def fmt_ratio(value: Optional[float], decimals: int = 2) -> str:
    if not is_number(value):
        return MISSING
    return f"{float(value):,.{decimals}f}"


def fmt_times(value: Optional[float], decimals: int = 2) -> str:
    if not is_number(value):
        return MISSING
    return f"{float(value):,.{decimals}f}x"


def format_by_unit(value: Optional[float], unit: str, currency: Optional[str] = None) -> str:
    """unit is one of: currency, percent, ratio, times."""
    if unit == "percent":
        return fmt_pct(value)
    if unit == "times":
        return fmt_times(value)
    if unit == "currency":
        return fmt_money(value, currency)
    return fmt_ratio(value)


_FORMULA_CHARS = ("=", "+", "-", "@", "\t", "\r")


def safe_csv_cell(value: Any) -> Any:
    """Neutralise spreadsheet-formula injection in exported text cells."""
    if isinstance(value, str) and value.startswith(_FORMULA_CHARS):
        return "'" + value
    return value


def to_safe_csv(df) -> bytes:
    """CSV export (UTF-8 with BOM, so Excel opens accents correctly)."""
    safe = df.copy()
    for col in safe.columns:
        if safe[col].dtype == object:
            safe[col] = safe[col].map(safe_csv_cell)
    return ("\ufeff" + safe.to_csv(index=False)).encode("utf-8")


_YEAR = re.compile(r"(?<!\d)(19|20)\d{2}(?!\d)")


def year_of(label: str) -> Optional[int]:
    m = _YEAR.search(str(label))
    return int(m.group(0)) if m else None
