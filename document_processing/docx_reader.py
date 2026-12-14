"""Word reader (preserved from Stage 1): every table becomes a Grid."""
from __future__ import annotations

import io

from utils.error_handler import ExtractionError
from .grids import Grid, ReadResult


def read_docx(data: bytes) -> ReadResult:
    import docx
    try:
        document = docx.Document(io.BytesIO(data))
    except Exception as exc:
        raise ExtractionError("The Word document is corrupted or could not be read.") from exc
    grids = []
    for i, table in enumerate(document.tables[:30], 1):
        rows = [[cell.text.strip() for cell in row.cells] for row in table.rows]
        rows = [r for r in rows if any(r)]
        if rows:
            grids.append(Grid(name=f"table {i}", rows=rows))
    if not grids:
        raise ExtractionError("No table was found in the Word document. Financial statements must be in a table.")
    text = "\n".join(p.text for p in document.paragraphs[:200]) + "\n" + "\n".join(
        "\t".join(map(str, r)) for g in grids for r in g.rows[:200])
    return ReadResult(grids=grids, text=text, method="docx")
