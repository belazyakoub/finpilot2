"""Upload validation (before anything is read) and dataset validation (after extraction)."""
from __future__ import annotations

import io
import os
import re
import zipfile
from dataclasses import dataclass
from typing import List, Optional

from financial_engine.models import FIELD_LABELS, FinancialDataset
from financial_engine.statements import balance_identity, consistency_issues
from utils.error_handler import FileValidationError

SUPPORTED = ("pdf", "xlsx", "xls", "csv", "docx")
OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
MAX_UNZIPPED = 200 * 1024 * 1024
MAX_ZIP_ENTRIES = 2000


def safe_filename(name: str) -> str:
    """Display name only. Files are never written under a user-supplied name."""
    base = os.path.basename(str(name).replace("\\", "/"))
    base = re.sub(r"[\x00-\x1f\x7f]", "", base).strip()
    return base[:120] or "document"


def validate_upload(name: str, data: bytes, max_bytes: int) -> str:
    """Return the validated extension or raise FileValidationError with a clear message."""
    ext = os.path.splitext(safe_filename(name))[1].lower().lstrip(".")
    if ext not in SUPPORTED:
        raise FileValidationError(f"Unsupported file type '.{ext}'. Please upload " +
                                  ", ".join("." + e for e in SUPPORTED) + ".")
    if not data:
        raise FileValidationError("The file is empty.")
    if len(data) > max_bytes:
        raise FileValidationError(f"The file is {len(data) / 1048576:.1f} MB; the limit is {max_bytes / 1048576:.0f} MB.")
    if ext == "pdf" and b"%PDF-" not in data[:1024]:
        raise FileValidationError("This file is not a valid PDF.")
    if ext == "xls" and not data.startswith(OLE_MAGIC):
        raise FileValidationError("This file is not a valid .xls workbook.")
    if ext in ("xlsx", "docx"):
        member = "xl/workbook.xml" if ext == "xlsx" else "word/document.xml"
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                infos = z.infolist()
                if member not in {i.filename for i in infos}:
                    raise FileValidationError(f"This file is not a valid .{ext} document.")
                if len(infos) > MAX_ZIP_ENTRIES or sum(i.file_size for i in infos) > MAX_UNZIPPED:
                    raise FileValidationError("The file is unusually large once unpacked and was rejected.")
        except zipfile.BadZipFile:
            raise FileValidationError(f"This file is not a valid .{ext} document (corrupted or wrong format).")
    if ext == "csv" and b"\x00" in data and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise FileValidationError("This CSV contains binary data and was rejected.")
    return ext


@dataclass
class Issue:
    level: str          # error | warning | info
    message: str
    period: Optional[str] = None


def validate_dataset(ds: FinancialDataset) -> List[Issue]:
    """Plausibility checks on extracted or edited figures."""
    issues: List[Issue] = []
    if not ds.periods or not ds.has_data():
        return [Issue("error", "No figures are available.")]
    seen = set()
    for label in ds.labels:
        if label in seen:
            issues.append(Issue("error", f"Duplicate period label '{label}'.", label))
        seen.add(label)
        values = ds.values(label)
        if not values:
            issues.append(Issue("warning", f"No figures for period '{label}'.", label))
            continue
        ident = balance_identity(values)
        if ident["status"] == "unbalanced":
            issues.append(Issue("warning", ident["message"], label))
        elif ident["status"] == "unavailable":
            issues.append(Issue("info", "Balance sheet equation could not be checked (inputs missing).", label))
        for msg in consistency_issues(values):
            issues.append(Issue("warning", msg, label))
        for k, v in values.items():
            if k not in FIELD_LABELS:
                issues.append(Issue("error", f"Unknown field '{k}'.", label))
    if ds.unit == "unspecified":
        issues.append(Issue("info", "No unit (units / thousands / millions) was detected. Ratios are unaffected, "
                                    "but check absolute amounts."))
    if not ds.currency:
        issues.append(Issue("info", "No currency was detected. Select one if you want amounts labelled."))
    return issues
