"""Heuristic check that the figures in an AI answer can be traced to the calculation engine."""
from __future__ import annotations

import re
from typing import Any, Iterable, List, Set

from document_processing.numbers import parse_number

_NUMBER = re.compile(r"(?<![\w.])\d{1,3}(?:[ ,\u00a0\u202f]\d{3})+(?:[.,]\d+)?%?|(?<![\w.])\d+(?:[.,]\d+)?%?")
_SCALES = (1.0, 100.0, 1e-3, 1e-6, 1e-9)


def collect_numbers(obj: Any, out: Set[float] | None = None) -> Set[float]:
    """Every number found anywhere inside a (nested) tool result."""
    out = set() if out is None else out
    if isinstance(obj, bool):
        return out
    if isinstance(obj, (int, float)):
        out.add(float(obj))
    elif isinstance(obj, dict):
        for k, v in obj.items():
            collect_numbers(v, out)
            if isinstance(k, str):
                for token in _NUMBER.findall(k):
                    value, _ = parse_number(token)
                    if value is not None:
                        out.add(value)
    elif isinstance(obj, (list, tuple, set)):
        for v in obj:
            collect_numbers(v, out)
    elif isinstance(obj, str):
        for token in _NUMBER.findall(obj):
            value, _ = parse_number(token)
            if value is not None:
                out.add(value)
    return out


def _decimals(token: str) -> int:
    t = token.rstrip("%")
    m = re.search(r"[.,](\d+)$", t)
    return len(m.group(1)) if m and len(m.group(1)) != 3 else 0


def find_ungrounded(answer: str, allowed_sources: Iterable[Any], limit: int = 8) -> List[str]:
    """Numbers in `answer` that match nothing in `allowed_sources` (tool results and the user's own text).

    Ignored: years, and plain integers below 100 (counts, list numbers). Percentages, decimals and
    larger amounts must be traceable. This is a heuristic: it flags, it does not prove, a problem.
    """
    allowed: Set[float] = set()
    for src in allowed_sources:
        collect_numbers(src, allowed)
    candidates = [abs(a) * s for a in allowed for s in _SCALES]
    flagged: List[str] = []
    for token in _NUMBER.findall(answer):
        is_pct = token.endswith("%")
        value, _ = parse_number(token.rstrip("%"))
        if value is None:
            continue
        value = abs(value)
        plain_int = not is_pct and _decimals(token) == 0 and float(value).is_integer()
        if plain_int and (value < 100 or 1900 <= value <= 2100):
            continue
        tol = max(0.5 * 10 ** -_decimals(token), 0.011 * value)
        if not any(abs(value - c) <= tol for c in candidates) and token not in flagged:
            flagged.append(token)
        if len(flagged) >= limit:
            break
    return flagged
