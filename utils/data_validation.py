"""Validation for free-text and numeric user input."""
from __future__ import annotations

import math
import re
from typing import Optional

from .error_handler import FinPilotError

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean_text(value: Optional[str], max_len: int = 200) -> str:
    """Strip control characters and surrounding whitespace, and cap the length."""
    if value is None:
        return ""
    return _CONTROL.sub("", str(value)).strip()[:max_len]


def clean_question(value: Optional[str], max_len: int = 4000) -> str:
    text = clean_text(value, max_len)
    if not text:
        raise FinPilotError("Please type a question first.")
    return text


def require_finite(value, name: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise FinPilotError(f"{name} must be a number.")
    if not math.isfinite(number):
        raise FinPilotError(f"{name} must be a finite number.")
    return number


def clean_currency_code(value: Optional[str]) -> str:
    """Short currency label such as DZD, DA, EUR, USD."""
    return re.sub(r"[^A-Za-z$€£]", "", clean_text(value, 8)).upper()[:5]
