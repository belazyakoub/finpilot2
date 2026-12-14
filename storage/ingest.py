"""validate -> checksum -> (optionally store original) -> extract a copy -> record the outcome."""
from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from document_processing import ExtractionResult, extract_document, safe_filename, validate_upload
from utils.error_handler import FinPilotError, log_exception, user_message
from .repository import Repository


@dataclass
class IngestOutcome:
    doc_id: str
    status: str                         # extracted | failed
    result: Optional[ExtractionResult] = None
    error: str = ""
    duplicate: bool = False


def ingest(repo: Repository, workspace: str, name: str, data: bytes, max_bytes: int, *,
           allow_ocr: bool = True, store_dir: Optional[Path] = None) -> IngestOutcome:
    """Raises FileValidationError for files that must be rejected outright. Extraction problems are
    recorded and returned as a failed outcome with a user-safe message."""
    name = safe_filename(name)
    ext = validate_upload(name, data, max_bytes)
    digest = hashlib.sha256(data).hexdigest()
    result: Optional[ExtractionResult] = None
    error, status = "", "extracted"
    try:
        result = extract_document(name, ext, data, allow_ocr=allow_ocr)
    except FinPilotError as exc:
        status, error = "failed", user_message(exc)
    except Exception as exc:                       # a parser bug must never crash the app
        log_exception(exc, "document extraction")
        status, error = "failed", "The document could not be processed. Try another file or format."

    location = ""
    if store_dir is not None:                      # only when the operator enabled retention
        path = Path(store_dir) / "originals" / workspace / f"{uuid.uuid4().hex}.{ext}"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        location = str(path)
    doc_id = repo.add("documents", workspace, filename=name, filetype=ext, size=len(data), sha256=digest,
                      location=location, status=status)
    repo.add("extraction_jobs", workspace, document_id=doc_id, status=status, error=error,
             preview=(result.preview if result else ""), method=(result.method if result else ""))
    if result:
        repo.add("financial_statements", workspace, document_id=doc_id,
                 data=json.dumps({"dataset": result.dataset.to_dict(), "unmatched": result.unmatched}))
    repo.add("audit_events", workspace, event=f"upload:{status}:{doc_id}")
    return IngestOutcome(doc_id=doc_id, status=status, result=result, error=error)
