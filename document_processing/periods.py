"""Recognising and ordering period labels (2024, FY2024, 31/12/2024, N, N-1 ...)."""
from __future__ import annotations

import re
from typing import Any, List, Optional, Tuple

YEAR_RE = re.compile(r"(?<!\d)(?:19|20)\d{2}(?!\d)")
_N_RE = re.compile(r"^N(?:\s*-\s*(\d))?$", re.IGNORECASE)
_FULL_DATE = re.compile(r"^\d{1,2}[/.\-]\d{1,2}[/.\-](?:19|20)\d{2}$")
_SPLIT_YEAR = re.compile(r"^(?:19|20)\d{2}\s*[/\-]\s*\d{2,4}$")


def normalize_period(cell: Any) -> Optional[str]:
    """Return a period label if `cell` looks like one, else None."""
    if cell is None or isinstance(cell, bool):
        return None
    if isinstance(cell, (int, float)):
        return str(int(cell)) if float(cell).is_integer() and 1900 <= cell <= 2100 else None
    s = str(cell).strip()
    if not s or len(s) > 40:
        return None
    m = _N_RE.match(s)
    if m:
        return "N" if not m.group(1) else f"N-{m.group(1)}"
    if _FULL_DATE.match(s) or _SPLIT_YEAR.match(s):
        return re.sub(r"\s+", "", s)
    years = YEAR_RE.findall(s)
    if not years:
        return None
    rest = YEAR_RE.sub(" ", s)
    if re.search(r"\d{3,}", rest) or re.search(r"\d[.,]\d", rest):
        return None                      # contains an amount, not just a date
    return YEAR_RE.search(s).group(0)


def order_periods(labels: List[str]) -> Tuple[List[str], Optional[str]]:
    """Return labels oldest-first plus a warning describing any re-ordering or uncertainty."""
    if len(labels) <= 1:
        return labels, None
    n_style = [re.fullmatch(r"N(?:-(\d))?", lab) for lab in labels]
    if all(n_style):
        ordered = sorted(labels, key=lambda lab: -int(re.fullmatch(r"N(?:-(\d))?", lab).group(1) or 0))
        return ordered, ("Periods labelled N, N-1... were ordered oldest to newest." if ordered != labels else None)
    years = [(int(YEAR_RE.search(lab).group(0)) if YEAR_RE.search(lab) else None) for lab in labels]
    if all(y is not None for y in years) and len(set(years)) == len(years):
        ordered = [lab for _, lab in sorted(zip(years, labels), key=lambda t: t[0])]
        return ordered, ("Periods were listed newest-first in the document and were re-ordered oldest to newest."
                         if ordered != labels else None)
    return labels, ("Period labels could not be ordered by year. The order of the columns in the document "
                    "was kept: please check that the oldest period comes first.")
