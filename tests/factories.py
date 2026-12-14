"""Builders for synthetic test documents (PDF text layer, scanned PDF, Excel, CSV)."""
from __future__ import annotations

import io

import pymupdf


def make_pdf(rows, header=("2025", "2024"), title="Balance sheet", note_col=False, fontsize=10,
             col_right=(430, 520), label_x=50, notes=None) -> bytes:
    """rows: [(label, v1, v2)] where v are strings. Numbers are right-aligned at col_right."""
    doc = pymupdf.open()
    page = doc.new_page()
    y = 60
    page.insert_text((label_x, y), title, fontsize=fontsize + 3)
    y += 30
    if header:
        if note_col:
            page.insert_text((330, y), "Notes", fontsize=fontsize)
        for text, right in zip(header, col_right):
            page.insert_text((right - pymupdf.get_text_length(text, fontsize=fontsize), y), text, fontsize=fontsize)
        y += 20
    for i, row in enumerate(rows):
        label, *vals = row
        page.insert_text((label_x, y), label, fontsize=fontsize)
        if note_col and notes and notes.get(label):
            page.insert_text((340, y), notes[label], fontsize=fontsize)
        for text, right in zip(vals, col_right):
            if text:
                page.insert_text((right - pymupdf.get_text_length(text, fontsize=fontsize), y), text, fontsize=fontsize)
        y += 18
    return doc.tobytes()


def make_scanned_pdf(text_pdf: bytes, dpi=200) -> bytes:
    """Rasterise a text PDF into an image-only PDF (no text layer)."""
    src = pymupdf.open(stream=text_pdf, filetype="pdf")
    out = pymupdf.open()
    for page in src:
        pix = page.get_pixmap(dpi=dpi)
        new = out.new_page(width=page.rect.width, height=page.rect.height)
        new.insert_image(new.rect, stream=pix.tobytes("jpg", jpg_quality=85))
    return out.tobytes(deflate=True, garbage=3)


STATEMENT_ROWS = [
    ("Cash and cash equivalents", "250,000", "400,000"),
    ("Inventory", "950,000", "600,000"),
    ("Total current assets", "2,100,000", "1,800,000"),
    ("Total assets", "4,600,000", "4,000,000"),
    ("Total current liabilities", "1,500,000", "1,000,000"),
    ("Total liabilities", "2,500,000", "2,000,000"),
    ("Total equity", "2,100,000", "2,000,000"),
    ("Revenue", "5,500,000", "5,000,000"),
    ("Cost of goods sold", "(3,600,000)", "(3,000,000)"),
    ("Net income", "200,000", "500,000"),
]

CSV_STATEMENTS = (b"item,2024,2025\ncash,400000,250000\ninventory,600000,950000\ncurrent_assets,1800000,2100000\n"
                  b"total_assets,4000000,4600000\ncurrent_liabilities,1000000,1500000\ntotal_liabilities,2000000,2500000\n"
                  b"equity,2000000,2100000\nrevenue,5000000,5500000\ncogs,3000000,3600000\n"
                  b"operating_expenses,1300000,1600000\nnet_income,500000,200000\n")
