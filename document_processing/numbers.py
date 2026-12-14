"""Locale-aware number parsing.

Handles 1,234,567.50 | 1.234.567,50 | 1 234 567,50 | (1,234) | -1234 | 1234- | currency labels.
A figure that cannot be read with certainty is returned as None, never as 0.
"""
from __future__ import annotations

import math
import re
from typing import Any, Iterable, Optional, Tuple

_CURRENCY = re.compile(r"(?i)(?<![a-z])(dzd|da|dinars?|eur|usd|gbp|mad|tnd|euros?|dollars?)(?![a-z])|[$€£]")
_DASHES = {"", "-", "–", "—", "−", "--", "n/a", "na", "n.a", "n.a.", "nil", "néant", "neant"}
_SPACES = "\u00a0\u202f\u2009\u2007 "
_GROUPED = re.compile(r"^\d{1,3}(?: \d{3})+(?:[.,]\d+)?$")

DASH = "dash"
AMBIGUOUS = "ambiguous"
INVALID = "invalid"
PERCENT = "percent"


def _clean(raw: str) -> str:
    s = str(raw).strip().replace("\u2212", "-")
    for ch in "\u00a0\u202f\u2009\u2007":
        s = s.replace(ch, " ")
    return _CURRENCY.sub("", s).strip()


def _convert_with_locale(s: str, decimal: str) -> Optional[str]:
    """Normalise `s` to plain digits with '.' decimal, or None if `s` is not valid in that locale
    (e.g. a ',' that is followed by two digits cannot be a thousands separator)."""
    thou = "," if decimal == "." else "."
    if s.count(decimal) > 1:
        return None
    integer, _, fraction = s.partition(decimal)
    if thou in fraction:
        return None
    if thou in integer:
        groups = integer.split(thou)
        if not 1 <= len(groups[0]) <= 3 or not all(len(g) == 3 for g in groups[1:]):
            return None
        integer = "".join(groups)
    return integer + ("." + fraction if fraction or decimal in s else "")


def parse_number(raw: Any, decimal: Optional[str] = None) -> Tuple[Optional[float], Optional[str]]:
    """Return (value, flag). flag in {None, 'dash', 'ambiguous', 'invalid', 'percent'}.

    `decimal` is the document's decimal separator ('.' or ',') when known; otherwise it is inferred
    from the single value, and a lone separator followed by exactly 3 digits is flagged 'ambiguous'.
    """
    if raw is None:
        return None, None
    if isinstance(raw, bool):
        return None, INVALID
    if isinstance(raw, (int, float)):
        return (float(raw), None) if math.isfinite(raw) else (None, INVALID)
    if hasattr(raw, "item") and not isinstance(raw, str):      # numpy scalars
        try:
            return parse_number(raw.item(), decimal)
        except Exception:
            return None, INVALID

    s = _clean(raw)
    if s.lower() in _DASHES:
        return None, (DASH if s else None)
    if s.endswith("%"):
        return None, PERCENT

    negative = False
    if s.startswith("(") and s.endswith(")"):
        negative, s = True, s[1:-1].strip()
    if s.startswith("-"):
        negative, s = True, s[1:].strip()
    elif s.startswith("+"):
        s = s[1:].strip()
    if s.endswith("-"):
        negative, s = True, s[:-1].strip()
    if s.startswith("(") and s.endswith(")"):
        negative, s = True, s[1:-1].strip()
    if not s or not re.fullmatch(r"[\d.,' ]+", s):
        return None, INVALID

    s = s.replace("'", "")                       # Swiss-style thousands
    if " " in s:
        if not _GROUPED.match(s):
            return None, INVALID                  # e.g. "5 5500000": two numbers, not one
        s = s.replace(" ", "")

    flag = None
    converted = _convert_with_locale(s, decimal) if decimal in (".", ",") else None
    if converted is not None:
        s = converted
    else:                                         # locale unknown or inconsistent with this value
        has_dot, has_comma = "." in s, "," in s
        if has_dot and has_comma:
            dec = "." if s.rfind(".") > s.rfind(",") else ","
            converted = _convert_with_locale(s, dec)
            if converted is None:
                return None, INVALID
            s = converted
        elif has_dot or has_comma:
            sep = "." if has_dot else ","
            parts = s.split(sep)
            if len(parts) > 2:                    # 1,234,567 or 1.234.567
                if not all(len(p) == 3 for p in parts[1:]) or not 1 <= len(parts[0]) <= 3:
                    return None, INVALID
                s = "".join(parts)
            elif len(parts[1]) == 3 and 1 <= len(parts[0]) <= 3 and parts[0] != "0":
                s, flag = "".join(parts), AMBIGUOUS   # 1,234 -> thousands (statement convention)
            else:
                s = parts[0] + "." + parts[1]
    if not re.fullmatch(r"\d+(\.\d+)?", s):
        return None, INVALID
    value = float(s)
    return (-value if negative else value), flag


def infer_decimal_separator(cells: Iterable[Any]) -> Optional[str]:
    """Look at every cell of a document and decide whether it uses '.' or ',' for decimals.

    Returns None when the evidence is absent or conflicting (per-value heuristics then apply).
    """
    comma = dot = 0
    for cell in cells:
        if not isinstance(cell, str):
            continue
        s = _clean(cell).strip("()- ")
        if not re.fullmatch(r"[\d.,' ]+", s) or not re.search(r"\d", s):
            continue
        s = s.replace("'", "")
        if " " in s and _GROUPED.match(s):
            s = s.replace(" ", "")
        if "." in s and "," in s:
            if s.rfind(",") > s.rfind("."):
                comma += 1
            else:
                dot += 1
        elif re.fullmatch(r"\d+,\d{1,2}|\d+,\d{4,}", s):
            comma += 1
        elif re.fullmatch(r"\d+\.\d{1,2}|\d+\.\d{4,}", s):
            dot += 1
        elif s.count(",") > 1 and s.count(".") == 0:
            dot += 1                               # 1,234,567 -> comma is thousands
        elif s.count(".") > 1 and s.count(",") == 0:
            comma += 1                             # 1.234.567 -> dot is thousands
    if comma and not dot:
        return ","
    if dot and not comma:
        return "."
    if comma and dot and (comma >= 3 * dot or dot >= 3 * comma):
        return "," if comma > dot else "."
    return None
