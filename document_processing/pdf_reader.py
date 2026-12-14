"""PDF reader: text layer with word positions, column detection, OCR fallback for scanned pages.

Numbers are grouped using horizontal gaps, so '4 600 000' (space-separated thousands) is read as ONE
number and neighbouring columns are never merged.
"""
from __future__ import annotations

import os
import re
import shutil
from dataclasses import dataclass
from typing import Any, List, Optional, Tuple

from utils.error_handler import ExtractionError, FileValidationError, log_exception
from .grids import Grid, ReadResult
from .labels import is_header_word, match_label
from .periods import YEAR_RE, normalize_period

MAX_PAGES = 60
MAX_OCR_PAGES = 12
OCR_DPI = 200
MIN_TEXT_CHARS = 30
_NUMERIC = re.compile(r"^[(\-–−+]?\d[\d.,']*\)?-?$")
_DASH_TOKENS = {"-", "–", "—"}
_CURRENCY_ONLY = {"da", "dzd", "eur", "usd", "$", "€", "£"}


@dataclass
class Word:
    x0: float
    y0: float
    x1: float
    y1: float
    text: str

    @property
    def yc(self) -> float:
        return (self.y0 + self.y1) / 2

    @property
    def xc(self) -> float:
        return (self.x0 + self.x1) / 2


# ------------------------------------------------------------------ OCR
def _ocr_lang() -> str:
    if os.getenv("FINPILOT_OCR_LANG"):
        return os.environ["FINPILOT_OCR_LANG"]
    try:
        import pytesseract
        langs = set(pytesseract.get_languages(config=""))
        return "eng+fra" if {"eng", "fra"} <= langs else "eng"
    except Exception:
        return "eng"


def ocr_available() -> bool:
    try:
        import pytesseract
        if not shutil.which("tesseract"):
            return False
        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


def _ocr_words(page) -> List[Word]:
    import pytesseract
    from PIL import Image
    pix = page.get_pixmap(dpi=OCR_DPI)
    image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    data = pytesseract.image_to_data(image, lang=_ocr_lang(), config="--psm 6",
                                     output_type=pytesseract.Output.DICT, timeout=90)
    scale = 72.0 / OCR_DPI
    words = []
    for i, text in enumerate(data["text"]):
        text = (text or "").strip()
        try:
            conf = float(data["conf"][i])
        except (TypeError, ValueError):
            conf = -1
        if text and conf >= 25:
            x, y, w, h = (data[k][i] for k in ("left", "top", "width", "height"))
            words.append(Word(x * scale, y * scale, (x + w) * scale, (y + h) * scale, text))
    return words


def _text_words(page) -> List[Word]:
    return [Word(w[0], w[1], w[2], w[3], w[4].strip()) for w in page.get_text("words") if w[4].strip()]


# ------------------------------------------------------------------ line building
def _group_lines(words: List[Word]) -> List[List[Word]]:
    if not words:
        return []
    heights = sorted(w.y1 - w.y0 for w in words)
    med = heights[len(heights) // 2] or 10.0
    ordered = sorted(words, key=lambda w: (w.yc, w.x0))
    lines, cur, cur_y = [], [ordered[0]], ordered[0].yc
    for w in ordered[1:]:
        if abs(w.yc - cur_y) <= 0.6 * med:
            cur.append(w)
            cur_y = sum(x.yc for x in cur) / len(cur)
        else:
            lines.append(sorted(cur, key=lambda x: x.x0))
            cur, cur_y = [w], w.yc
    lines.append(sorted(cur, key=lambda x: x.x0))
    return lines


def _is_numeric_token(text: str) -> bool:
    t = text.strip()
    return bool(_NUMERIC.match(t)) or t in _DASH_TOKENS or t.lower() in _CURRENCY_ONLY


def _merge_numeric(tokens: List[Word], height: float) -> List[dict]:
    """Merge adjacent thousand groups ('4' '600' '000') into one number; keep columns apart."""
    groups: List[dict] = []
    for t in tokens:
        if t.text.lower() in _CURRENCY_ONLY:
            continue
        if groups:
            g = groups[-1]
            if (t.x0 - g["x1"] < 0.55 * height and re.fullmatch(r"\d{3}(?:[.,]\d+)?\)?", t.text)
                    and re.fullmatch(r"[(\-–−+]?\d{1,3}(?: \d{3})*", g["text"])):
                g["text"] += " " + t.text
                g["x1"] = t.x1
                continue
        groups.append({"text": t.text, "x0": t.x0, "x1": t.x1})
    for g in groups:
        g["xc"] = (g["x0"] + g["x1"]) / 2
    return groups


def _split_line(line: List[Word]) -> Tuple[str, List[Word]]:
    """Label text and the trailing run of numeric tokens."""
    k = len(line)
    while k > 0 and _is_numeric_token(line[k - 1].text):
        k -= 1
    return " ".join(w.text for w in line[:k]), line[k:]


# ------------------------------------------------------------------ table assembly
@dataclass
class _Block:
    header: List[Tuple[str, float, float]]      # (label, xc, x1)
    lines: List[Tuple[str, List[dict]]]
    title_year: Optional[str] = None


def _header_of(line: List[Word]) -> Optional[List[Tuple[str, float, float]]]:
    label, numeric = _split_line(line)
    cols = []
    for w in line:
        p = normalize_period(w.text)
        if p is not None and (w in numeric or YEAR_RE.search(w.text) or re.fullmatch(r"N(-\d)?", w.text)):
            cols.append((p, w.xc, w.x1))
    if not cols or match_label(label):
        return None
    if any(_is_numeric_token(w.text) and normalize_period(w.text) is None and w.text.lower() not in _CURRENCY_ONLY
           for w in numeric if w.text not in _DASH_TOKENS):
        return None                              # contains real amounts
    words_in_label = len(label.split())
    if len(cols) >= 2 or words_in_label <= 4 or is_header_word(label):
        return cols
    return None


def _assign(block: _Block, ignored: List[int]) -> Grid:
    header = block.header
    rows: List[List[Any]] = []
    if header:
        spacing = min((abs(a[1] - b[1]) for i, a in enumerate(header) for b in header[i + 1:]), default=120.0)
        bound = 0.6 * spacing
        labels = [h[0] for h in header]
        for label, groups in block.lines:
            row: List[Any] = [label] + [""] * len(labels)
            for g in groups:
                dist = [min(abs(g["xc"] - h[1]), abs(g["x1"] - h[2])) for h in header]
                j = min(range(len(header)), key=dist.__getitem__)
                if dist[j] > bound:
                    ignored.append(1)
                elif row[j + 1] == "":
                    row[j + 1] = g["text"]
            rows.append(row)
        rows.insert(0, [""] + labels)
        return Grid(name="", rows=rows)

    # No header: cluster right edges to find columns
    edges = sorted(g["x1"] for _, groups in block.lines for g in groups)
    if not edges:
        return Grid(name="", rows=[])
    tol = 14.0
    centers: List[List[float]] = [[edges[0]]]
    for e in edges[1:]:
        if e - centers[-1][-1] <= tol:
            centers[-1].append(e)
        else:
            centers.append([e])
    cols = [sum(c) / len(c) for c in centers]
    # note-reference columns: far-left columns holding only small integers
    def is_small_int_col(cx):
        vals = [g["text"] for _, gs in block.lines for g in gs if abs(g["x1"] - cx) <= tol]
        return bool(vals) and all(re.fullmatch(r"\d{1,2}", v) for v in vals)
    while len(cols) > 1 and is_small_int_col(cols[0]):
        cols.pop(0)
        ignored.append(1)
    n = len(cols)
    names = [block.title_year] if n == 1 and block.title_year else [f"period_{i}" for i in range(1, n + 1)]
    rows = [[""] + names]
    for label, groups in block.lines:
        row: List[Any] = [label] + [""] * n
        for g in groups:
            j = min(range(n), key=lambda i: abs(g["x1"] - cols[i]))
            if abs(g["x1"] - cols[j]) <= tol and row[j + 1] == "":
                row[j + 1] = g["text"]
            else:
                ignored.append(1)
        rows.append(row)
    return Grid(name="", rows=rows)


def _page_to_grids(words: List[Word], page_no: int, text_out: List[str]) -> Tuple[List[Grid], int, bool]:
    lines = _group_lines(words)
    heights = sorted(w.y1 - w.y0 for w in words) or [10.0]
    height = heights[len(heights) // 2] or 10.0
    blocks: List[_Block] = []
    cur: Optional[_Block] = None
    title_year: Optional[str] = None
    pending: Optional[str] = None
    for line in lines:
        text_out.append(" ".join(w.text for w in line))
        header = _header_of(line)
        if header:
            if cur and cur.lines:
                blocks.append(cur)
            cur, pending = _Block(header=header, lines=[], title_year=title_year), None
            continue
        label, numeric = _split_line(line)
        groups = _merge_numeric(numeric, height) if numeric else []
        if groups and label and not match_label(label) and all(normalize_period(g["text"]) for g in groups):
            groups = []                          # a title such as "... for the year 2024", not a data row
            label = " ".join(w.text for w in line)
        if not groups:
            if label:
                pending = label
                year = YEAR_RE.search(label)
                if year:
                    title_year = year.group(0)
            continue
        if not label and pending:
            label = pending
        pending = None
        if cur is None:
            cur = _Block(header=[], lines=[], title_year=title_year)
        cur.lines.append((label, groups))
    if cur and cur.lines:
        blocks.append(cur)
    grids, ignored = [], []
    for i, b in enumerate(blocks, 1):
        g = _assign(b, ignored)
        if g.rows:
            g.name = f"page {page_no}" + (f", table {i}" if len(blocks) > 1 else "")
            grids.append(g)
    return grids, len(ignored), any(not b.header for b in blocks)


# ------------------------------------------------------------------ public API
def read_pdf(data: bytes, *, allow_ocr: bool = True) -> ReadResult:
    try:
        import pymupdf
    except ImportError:                      # older PyMuPDF releases
        import fitz as pymupdf
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise FileValidationError("The PDF is corrupted or could not be opened.") from exc
    with doc:
        if getattr(doc, "needs_pass", False):
            raise FileValidationError("The PDF is password-protected. Remove the password and upload it again.")
        if doc.page_count == 0:
            raise ExtractionError("The PDF has no pages.")
        warnings: List[str] = []
        if doc.page_count > MAX_PAGES:
            warnings.append(f"Only the first {MAX_PAGES} pages were read.")
        grids: List[Grid] = []
        text_lines: List[str] = []
        ocr_pages = scanned_pages = ignored_total = 0
        for page_no, page in enumerate(doc, 1):
            if page_no > MAX_PAGES:
                break
            words = _text_words(page)
            if sum(len(w.text) for w in words) < MIN_TEXT_CHARS:
                scanned_pages += 1
                if allow_ocr and ocr_available() and ocr_pages < MAX_OCR_PAGES:
                    try:
                        words = _ocr_words(page)
                        ocr_pages += 1
                    except Exception as exc:
                        log_exception(exc, "OCR")
                        words = []
            page_grids, ignored, generic = _page_to_grids(words, page_no, text_lines) if words else ([], 0, False)
            grids.extend(page_grids)
            ignored_total += ignored
        if scanned_pages and not ocr_pages:
            if not grids:
                hint = ("OCR is not available on this server." if allow_ocr else "OCR was disabled.")
                raise ExtractionError(f"This PDF looks like a scan (no text layer). {hint} Upload a text-based "
                                      "PDF, an Excel file or a CSV instead.")
            warnings.append(f"{scanned_pages} scanned page(s) were skipped because OCR is not available.")
        if ocr_pages:
            warnings.append(f"{ocr_pages} page(s) were read with OCR. OCR can misread digits: check every "
                            "figure against the original.")
        if ignored_total:
            warnings.append(f"{ignored_total} numeric value(s) outside the period columns were ignored "
                            "(for example note references).")
        if not grids:
            raise ExtractionError("No tables with numbers were found in the PDF.")
        return ReadResult(grids=grids, text="\n".join(text_lines)[:60000],
                          method="pdf-ocr" if ocr_pages else "pdf-text", warnings=warnings)
