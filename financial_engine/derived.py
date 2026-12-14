"""Figures that can be calculated from other reported figures.

They are always labelled as derived and never overwrite a figure that was reported.
"""
from __future__ import annotations

from typing import Dict, Tuple

from .common import get


def derive(values: Dict[str, float]) -> Tuple[Dict[str, float], Dict[str, str]]:
    """Return (values + derived figures, {field: explanation} for the derived ones)."""
    out, notes = dict(values), {}
    revenue, cogs, opex = get(values, "revenue"), get(values, "cogs"), get(values, "operating_expenses")

    if "gross_profit" not in out and revenue is not None and cogs is not None:
        out["gross_profit"] = revenue - cogs
        notes["gross_profit"] = "Derived: revenue - cost of goods sold."

    gross = get(out, "gross_profit")
    if "operating_income" not in out and gross is not None and opex is not None:
        out["operating_income"] = gross - opex
        notes["operating_income"] = ("Derived: gross profit - operating expenses. Assumes operating expenses "
                                     "exclude cost of goods sold, interest and tax.")

    if "total_expenses" not in out and cogs is not None and opex is not None:
        out["total_expenses"] = cogs + opex
        notes["total_expenses"] = ("Derived: cost of goods sold + operating expenses "
                                   "(excludes interest and tax unless included in those lines).")
    return out, notes
