"""Excel reader for .xlsx (openpyxl) and legacy .xls (xlrd). Every visible sheet becomes a Grid."""
from __future__ import annotations

import io
from typing import Any, List

from utils.error_handler import ExtractionError
from .grids import Grid, ReadResult

MAX_SHEETS, MAX_ROWS, MAX_COLS = 30, 5000, 60


def _tidy(value: Any) -> Any:
    if isinstance(value, float) and value.is_integer() and abs(value) < 1e15:
        return int(value)
    if hasattr(value, "isoformat"):
        return value.isoformat()[:10]
    return value


def _read_xlsx(data: bytes) -> ReadResult:
    from openpyxl import load_workbook
    try:
        values_wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        formulas_wb = load_workbook(io.BytesIO(data), read_only=True, data_only=False)
    except Exception as exc:
        raise ExtractionError("The Excel file is corrupted or not a valid .xlsx workbook.") from exc
    grids: List[Grid] = []
    warnings: List[str] = []
    uncached = 0
    try:
        for ws, wf in list(zip(values_wb.worksheets, formulas_wb.worksheets))[:MAX_SHEETS]:
            if getattr(ws, "sheet_state", "visible") != "visible":
                continue
            rows = []
            for rv, rf in zip(ws.iter_rows(max_row=MAX_ROWS, max_col=MAX_COLS, values_only=True),
                              wf.iter_rows(max_row=MAX_ROWS, max_col=MAX_COLS, values_only=True)):
                uncached += sum(1 for v, f in zip(rv, rf) if v is None and isinstance(f, str) and f.startswith("="))
                row = [_tidy(c) for c in rv]
                if any(c not in (None, "") for c in row):
                    rows.append(row)
            if rows:
                grids.append(Grid(name=ws.title, rows=rows))
    finally:
        values_wb.close()
        formulas_wb.close()
    if uncached:
        warnings.append(f"{uncached} formula cell(s) have no saved value (the file was not saved by Excel). "
                        "Open it in Excel, save it again and re-upload for complete figures.")
    text = "\n".join("\t".join("" if c is None else str(c) for c in r) for g in grids for r in g.rows[:300])
    return ReadResult(grids=grids, text=text, method="excel", warnings=warnings)


def _read_xls(data: bytes) -> ReadResult:
    try:
        import xlrd
        book = xlrd.open_workbook(file_contents=data)
    except ImportError as exc:
        raise ExtractionError("Legacy .xls files are not supported on this server. Please save the file as "
                              ".xlsx and upload it again.") from exc
    except Exception as exc:
        raise ExtractionError("The .xls file is corrupted or could not be read.") from exc
    grids = []
    for sheet in book.sheets()[:MAX_SHEETS]:
        if sheet.visibility != 0:
            continue
        rows = []
        for r in range(min(sheet.nrows, MAX_ROWS)):
            row = [_tidy(sheet.cell_value(r, c)) for c in range(min(sheet.ncols, MAX_COLS))]
            if any(c not in (None, "") for c in row):
                rows.append(row)
        if rows:
            grids.append(Grid(name=sheet.name, rows=rows))
    text = "\n".join("\t".join(str(c) for c in r) for g in grids for r in g.rows[:300])
    return ReadResult(grids=grids, text=text, method="excel")


def read_excel(data: bytes, ext: str) -> ReadResult:
    result = _read_xls(data) if ext == "xls" else _read_xlsx(data)
    if not result.grids:
        raise ExtractionError("The workbook has no visible sheet containing data.")
    return result
