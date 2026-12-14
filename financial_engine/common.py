"""Safe arithmetic primitives and the Metric factory used by every ratio module."""
from __future__ import annotations

from typing import Callable, Dict, List, Optional

from utils.helpers import fmt_number, fmt_pct, fmt_ratio, fmt_times, is_number
from .models import FIELD_LABELS, Metric


def get(values: Dict[str, float], key: str) -> Optional[float]:
    v = values.get(key)
    return float(v) if is_number(v) else None


def safe_div(numerator: Optional[float], denominator: Optional[float]) -> Optional[float]:
    """None if an input is missing or the denominator is zero. Never rounds."""
    if numerator is None or denominator is None or denominator == 0:
        return None
    return numerator / denominator


def pct_change(old: Optional[float], new: Optional[float]) -> Optional[float]:
    """(new - old) / |old|. None if either value is missing or old is zero."""
    if old is None or new is None or old == 0:
        return None
    return (new - old) / abs(old)


def _fmt_result(value: float, unit: str) -> str:
    return {"percent": fmt_pct(value, 2), "times": fmt_times(value), "ratio": fmt_ratio(value)}.get(
        unit, fmt_number(value, 2))


def average_balance(values: Dict[str, float], previous: Optional[Dict[str, float]], key: str,
                    basis: str) -> tuple[Optional[float], str, List[str]]:
    """Closing balance, or the average of opening and closing when basis == 'average'.

    Returns (amount, description, notes). Falls back to closing with a note when the
    opening balance is unavailable.
    """
    closing = get(values, key)
    if basis != "average":
        return closing, f"closing {FIELD_LABELS[key].lower()}", []
    opening = get(previous or {}, key)
    if closing is None:
        return None, f"average {FIELD_LABELS[key].lower()}", []
    if opening is None:
        return closing, f"closing {FIELD_LABELS[key].lower()}", [
            f"Average basis requested but the prior-period {FIELD_LABELS[key].lower()} is unavailable; closing balance used."]
    return (opening + closing) / 2, f"average {FIELD_LABELS[key].lower()}", []


def ratio_metric(*, key: str, name: str, category: str, unit: str, formula: str, meaning: str,
                 num_label: str, num: Optional[float], den_label: str, den: Optional[float],
                 interpret: Callable[[float], str], notes: Optional[List[str]] = None,
                 inputs: Optional[Dict[str, Optional[float]]] = None,
                 den_must_be_positive: bool = True, multiplier: float = 1.0,
                 period: str = "") -> Metric:
    """Build a Metric for `num / den` with missing/zero/negative handling.

    - missing input         -> status 'unavailable' (value None, never treated as 0)
    - zero denominator      -> status 'undefined'
    - negative denominator  -> status 'not_meaningful' when `den_must_be_positive`
    """
    notes = list(notes or [])
    inputs = inputs if inputs is not None else {num_label: num, den_label: den}
    missing = [label for label, v in ((num_label, num), (den_label, den)) if v is None]
    m = Metric(key=key, name=name, category=category, unit=unit, value=None, formula=formula,
               inputs=inputs, meaning=meaning, notes=notes, missing=missing, period=period)
    if missing:
        m.status = "unavailable"
        m.calculation = "Not calculated: missing " + ", ".join(missing) + "."
        return m
    if den == 0:
        m.status = "undefined"
        m.calculation = f"{den_label} is zero, so the ratio is undefined."
        m.notes.append("Division by zero avoided.")
        return m
    if den_must_be_positive and den < 0:
        m.status = "not_meaningful"
        m.calculation = f"{den_label} is negative ({fmt_number(den)}); the ratio is not meaningful."
        m.notes.append(f"{den_label} is negative, so this ratio is not interpretable in the usual way.")
        return m
    m.value = (num / den) * multiplier
    mult = f" x {multiplier:g}" if multiplier != 1 else ""
    m.calculation = f"{fmt_number(num, 2)} / {fmt_number(den, 2)}{mult} = {_fmt_result(m.value, unit)}"
    m.interpretation = interpret(m.value)
    if num < 0:
        m.notes.append(f"{num_label} is negative; the result reflects a loss or deficit.")
    return m


def amount_metric(*, key: str, name: str, category: str, formula: str, meaning: str,
                  parts: Dict[str, Optional[float]], compute: Callable[[Dict[str, float]], float],
                  calc_text: Callable[[Dict[str, float], float], str],
                  interpret: Callable[[float], str], notes: Optional[List[str]] = None,
                  period: str = "") -> Metric:
    """Metric whose value is a currency amount (e.g. working capital)."""
    missing = [label for label, v in parts.items() if v is None]
    m = Metric(key=key, name=name, category=category, unit="currency", value=None, formula=formula,
               inputs=dict(parts), meaning=meaning, notes=list(notes or []), missing=missing, period=period)
    if missing:
        m.status = "unavailable"
        m.calculation = "Not calculated: missing " + ", ".join(missing) + "."
        return m
    full = {k: float(v) for k, v in parts.items()}
    m.value = compute(full)
    m.calculation = calc_text(full, m.value)
    m.interpretation = interpret(m.value)
    return m
