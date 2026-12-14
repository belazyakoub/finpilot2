"""Turn the grids produced by the readers into a structured FinancialDataset.

Rules enforced here:
- a missing, dashed or unreadable cell is left MISSING (never 0);
- a line that does not match a known label is reported as unrecognised (never guessed);
- periods listed newest-first are re-ordered oldest-first, with a warning;
- costs printed as negatives are stored as positive magnitudes, with a warning;
- the result is an EXTRACTED draft: it must be confirmed by the user before analysis.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from financial_engine.models import BALANCE_FIELDS, COST_FIELDS, FIELD_LABELS, FinancialDataset, INCOME_FIELDS
from utils.error_handler import ExtractionError
from .csv_reader import read_csv
from .docx_reader import read_docx
from .excel_reader import read_excel
from .grids import Grid, ReadResult
from .labels import is_header_word, match_label
from .numbers import AMBIGUOUS, DASH, INVALID, PERCENT, infer_decimal_separator, parse_number
from .pdf_reader import read_pdf
from .periods import normalize_period, order_periods

_CURRENCIES = [
    ("DZD", re.compile(r"\b(?:DZD|DA)\b|dinars?\s+alg[eé]riens?|دج")),
    ("EUR", re.compile(r"\bEUR\b|€|\beuros?\b", re.I)),
    ("USD", re.compile(r"\bUSD\b|\$|\bUS dollars?\b", re.I)),
    ("GBP", re.compile(r"\bGBP\b|£")),
    ("MAD", re.compile(r"\bMAD\b")),
    ("TND", re.compile(r"\bTND\b")),
]
_THOUSANDS = re.compile(r"in thousands|\(\s*000s?\s*\)|'000|\b000s\b|en milliers|milliers de|\bmilliers\b|\bk\s?(?:da|dzd|eur|usd)\b", re.I)
_MILLIONS = re.compile(r"in millions|en millions|millions? (?:de )?(?:da|dzd|dinars|eur|usd|euros|dollars)|\bmio\b", re.I)


@dataclass
class ExtractionResult:
    dataset: FinancialDataset
    unmatched: List[str] = field(default_factory=list)
    preview: str = ""
    method: str = ""


def detect_currency_unit(text: str) -> Tuple[Optional[str], str, List[str]]:
    warnings: List[str] = []
    hits = [code for code, rx in _CURRENCIES if rx.search(text)]
    currency = hits[0] if len(hits) == 1 else None
    if len(hits) > 1:
        warnings.append("Several currencies are mentioned (" + ", ".join(hits) + "). Please select the correct one.")
    th, mi = bool(_THOUSANDS.search(text)), bool(_MILLIONS.search(text))
    unit = "unspecified"
    if th and mi:
        warnings.append("Both thousands and millions are mentioned. Please select the correct unit.")
    elif th:
        unit = "thousands"
    elif mi:
        unit = "millions"
    return currency, unit, warnings


# --------------------------------------------------------------------- grid parsing
def _is_label_cell(cell: Any) -> bool:
    if not isinstance(cell, str) or not cell.strip():
        return False
    value, flag = parse_number(cell)
    return value is None and flag not in (DASH, PERCENT)


def _label_index(row: List[Any]) -> Optional[int]:
    for i, cell in enumerate(row):
        if _is_label_cell(cell):
            return i
    return None


def _transpose_if_needed(rows: List[List[Any]]) -> Tuple[List[List[Any]], bool]:
    """Support statements laid out with periods down the rows and line items across the columns."""
    row_labels = sum(1 for r in rows if (i := _label_index(r)) is not None and match_label(r[i]))
    if row_labels:
        return rows, False
    best = max((sum(1 for c in r if isinstance(c, str) and match_label(c)) for r in rows[:6]), default=0)
    if best < 2:
        return rows, False
    width = max(len(r) for r in rows)
    padded = [list(r) + [""] * (width - len(r)) for r in rows]
    return [list(col) for col in zip(*padded)], True


class _Acc:
    """Accumulates figures across grids and records everything worth telling the user."""

    def __init__(self):
        self.periods: Dict[str, Dict[str, float]] = {}
        self.provenance: Dict[str, str] = {}
        self.conflicts: set = set()
        self.negated: set = set()
        self.dash = self.unreadable = self.ambiguous = 0
        self.unmatched: Dict[str, None] = {}
        self.warnings: List[str] = []

    def store(self, period: str, fld: str, value: float, where: str):
        if fld in COST_FIELDS and value < 0:
            value = -value
            self.negated.add(FIELD_LABELS[fld])
        bucket = self.periods.setdefault(period, {})
        if fld in bucket:
            if abs(bucket[fld] - value) > 1e-9:
                self.conflicts.add(f"{FIELD_LABELS[fld]} ({period})")
            return
        bucket[fld] = value
        self.provenance[f"{period}|{fld}"] = where


def _parse_grid(grid: Grid, acc: _Acc, decimal: Optional[str], multi: bool) -> None:
    rows, transposed = _transpose_if_needed(grid.rows)
    if transposed:
        acc.warnings.append(f"'{grid.name}': periods were laid out down the rows; the table was transposed.")
    header: Dict[int, str] = {}
    generic: Dict[int, Dict[str, Tuple[float, str]]] = {}
    for r_no, row in enumerate(rows, 1):
        where = f"{grid.name}, row {r_no}"
        li = _label_index(row)
        if li is None:
            periods = {c: p for c, cell in enumerate(row) if (p := normalize_period(cell))}
            if periods:
                header = periods
            continue
        label = row[li]
        right = list(enumerate(row))[li + 1:]
        fld = match_label(label)
        if fld is None:
            periods = {c: p for c, cell in right if (p := normalize_period(cell))}
            non_period = [cell for c, cell in right if cell not in (None, "") and c not in periods]
            if periods and (is_header_word(label) or normalize_period(label) or len(periods) >= 2) \
                    and all(isinstance(x, str) and not parse_number(x)[0] for x in non_period):
                header = periods
                continue
            if normalize_period(label) and not periods:
                continue
            numeric = [parse_number(cell, decimal)[0] for _, cell in right]
            if any(v is not None for v in numeric):
                acc.unmatched[str(label).strip()] = None
            continue
        for c, cell in right:
            if cell in (None, ""):
                continue
            value, flag = parse_number(cell, decimal)
            if flag == DASH:
                acc.dash += 1
            elif flag == INVALID:
                if header.get(c) or not header:
                    acc.unreadable += 1
            elif flag == AMBIGUOUS:
                acc.ambiguous += 1
            if value is None:
                continue
            if header:
                if c in header:
                    acc.store(header[c], fld, value, where)
            else:
                generic.setdefault(c, {})[fld] = (value, where)
    if generic:
        acc.warnings.append(f"'{grid.name}': no period header was found; columns are named period_1, period_2... "
                            "Rename them in the verification step.")
        for k, c in enumerate(sorted(generic), 1):
            name = f"{grid.name} period_{k}" if multi else f"period_{k}"
            for fld, (value, where) in generic[c].items():
                acc.store(name, fld, value, where)


def extract_from_read(read: ReadResult, source: str) -> ExtractionResult:
    acc = _Acc()
    cells = [c for g in read.grids for row in g.rows for c in row]
    decimal = infer_decimal_separator(cells)
    for grid in read.grids:
        _parse_grid(grid, acc, decimal, multi=len(read.grids) > 1)

    periods = {p: v for p, v in acc.periods.items() if v}
    if not periods:
        raise ExtractionError(
            "No recognised financial line items were found. FinPilot expects line items as rows "
            "(for example 'Revenue', 'Total assets', 'Net income') and periods as columns (for example 2024, 2025). "
            + (f"{len(acc.unmatched)} line(s) with numbers were not recognised. " if acc.unmatched else "")
            + "See the sample file for the expected layout, or upload a different document.")

    ordered, order_warning = order_periods(list(periods))
    warnings = list(read.warnings) + acc.warnings
    if order_warning:
        warnings.append(order_warning)
    if acc.conflicts:
        warnings.append("The same line appears more than once with different values; the first was kept: "
                        + ", ".join(sorted(acc.conflicts)) + ".")
    if acc.negated:
        warnings.append("Costs shown as negative numbers were stored as positive amounts: "
                        + ", ".join(sorted(acc.negated)) + ".")
    if acc.dash:
        warnings.append(f"{acc.dash} cell(s) contained a dash or 'n/a'. They were left MISSING, not treated as zero.")
    if acc.unreadable:
        warnings.append(f"{acc.unreadable} cell(s) in recognised lines could not be read as numbers and were left missing.")
    if acc.ambiguous:
        warnings.append(f"{acc.ambiguous} number(s) such as '1,234' could be read two ways; they were read as "
                        "thousands separators. Check them against the original.")
    present = {f for v in periods.values() for f in v}
    if not present & set(BALANCE_FIELDS):
        warnings.append("No balance sheet figures were found; liquidity, solvency and return ratios will be unavailable.")
    if not present & set(INCOME_FIELDS):
        warnings.append("No income statement figures were found; profitability and efficiency ratios will be unavailable.")

    currency, unit, cu_warnings = detect_currency_unit(read.text)
    warnings += cu_warnings
    dataset = FinancialDataset(
        periods={p: periods[p] for p in ordered}, currency=currency, unit=unit, source=source,
        origin="extracted", warnings=warnings,
        provenance={k: v for k, v in acc.provenance.items() if k.split("|")[0] in periods})
    return ExtractionResult(dataset=dataset, unmatched=list(acc.unmatched)[:200],
                            preview=read.text[:5000], method=read.method)


# --------------------------------------------------------------------- entry point
def read_file(name: str, ext: str, data: bytes, allow_ocr: bool = True) -> ReadResult:
    if ext == "csv":
        return read_csv(data, name)
    if ext in ("xlsx", "xls"):
        return read_excel(data, ext)
    if ext == "pdf":
        return read_pdf(data, allow_ocr=allow_ocr)
    if ext == "docx":
        return read_docx(data)
    raise ExtractionError(f"Unsupported file type: .{ext}")


def extract_document(name: str, ext: str, data: bytes, allow_ocr: bool = True) -> ExtractionResult:
    """Read and extract a validated file. Raises ExtractionError with a user-safe message."""
    return extract_from_read(read_file(name, ext, data, allow_ocr), name)
