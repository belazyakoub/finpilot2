"""Common container produced by every reader and consumed by the extraction step."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, List


@dataclass
class Grid:
    name: str                       # "statements.csv", "Sheet1", "page 3", "table 1"
    rows: List[List[Any]]           # rows of cells; columns are aligned by index
    notes: List[str] = field(default_factory=list)


@dataclass
class ReadResult:
    grids: List[Grid]
    text: str = ""                  # plain text used for currency / unit detection and preview
    method: str = ""                # csv | excel | docx | pdf-text | pdf-ocr
    warnings: List[str] = field(default_factory=list)
