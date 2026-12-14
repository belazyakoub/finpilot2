"""CSV reader: encoding and delimiter detection."""
from __future__ import annotations

import csv
import io

from utils.error_handler import ExtractionError
from .grids import Grid, ReadResult

MAX_ROWS = 20000


def _decode(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def read_csv(data: bytes, name: str = "csv") -> ReadResult:
    text = _decode(data)
    if not text.strip():
        raise ExtractionError("The CSV file is empty.")
    sample = text[:8192]
    try:
        delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        delimiter = max(",;\t|", key=sample.count)
    try:
        rows = [row for _, row in zip(range(MAX_ROWS + 1), csv.reader(io.StringIO(text), delimiter=delimiter))]
    except csv.Error as exc:
        raise ExtractionError("The CSV file is malformed and could not be read.") from exc
    warnings = []
    if len(rows) > MAX_ROWS:
        rows, warnings = rows[:MAX_ROWS], [f"Only the first {MAX_ROWS:,} rows were read."]
    rows = [[c.strip() for c in r] for r in rows if any(c.strip() for c in r)]
    if not rows:
        raise ExtractionError("The CSV file contains no data rows.")
    return ReadResult(grids=[Grid(name=name, rows=rows)], text="\n".join(delimiter.join(r) for r in rows[:400]),
                      method="csv", warnings=warnings)
