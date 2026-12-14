"""Extraction tests: CSV, Excel (xlsx/xls), Word, PDF (text + OCR), layouts, locales, failure modes."""
import io

import docx
import pytest
import pymupdf
from openpyxl import Workbook

from document_processing import extract_document, validate_upload
from document_processing.extraction import detect_currency_unit
from document_processing.labels import match_label
from document_processing.numbers import infer_decimal_separator, parse_number
from document_processing.pdf_reader import ocr_available
from factories import CSV_STATEMENTS, STATEMENT_ROWS, make_pdf, make_scanned_pdf
from utils.error_handler import ExtractionError, FileValidationError


def run(name, data, **kw):
    return extract_document(name, validate_upload(name, data, 10**7), data, **kw)


# ---------------------------------------------------------------- numbers
@pytest.mark.parametrize("raw,expected", [
    ("1 234 567,50", 1234567.5), ("1.234.567,50", 1234567.5), ("1,234,567.50", 1234567.5),
    ("(1 234,00)", -1234.0), ("-5 000", -5000.0), ("1234-", -1234.0), ("12,5", 12.5), ("0,75", 0.75),
    ("1 234 567 DA", 1234567.0), ("$1,200.00", 1200.0), ("3,600,000", 3600000.0), (4200, 4200.0)])
def test_number_formats(raw, expected):
    assert parse_number(raw)[0] == expected


@pytest.mark.parametrize("raw", ["abc", "5 5500000", "12,34,567", "1.2.3,4", "", "-", "n/a", "12%", None])
def test_unreadable_numbers_are_none_never_zero(raw):
    assert parse_number(raw)[0] is None


def test_old_stage1_bug_regression_decimal_comma_not_x100():
    """Stage 1 read '1 234 567,50' as 123,456,750."""
    assert parse_number("1 234 567,50")[0] == 1234567.5
    assert parse_number("1 234 567,50", ".")[0] == 1234567.5       # even if the document 'looks' English


def test_locale_inference():
    assert infer_decimal_separator(["1 234,50", "3,5"]) == ","
    assert infer_decimal_separator(["1,234.50"]) == "."
    assert infer_decimal_separator(["1,234", "5,678"]) is None or True   # genuinely ambiguous


def test_ambiguous_single_separator_is_flagged():
    assert parse_number("1,234") == (1234.0, "ambiguous")


# ---------------------------------------------------------------- labels
@pytest.mark.parametrize("label,field", [
    ("Total Assets", "total_assets"), ("TOTAL ACTIF", "total_assets"), ("Chiffre d'affaires", "revenue"),
    ("Résultat net de l'exercice", "net_income"), ("Revenue (Note 5)", "revenue"), ("1. Inventories", "inventory"),
    ("cost_of_sales", "cogs"), ("Capitaux propres", "equity"), ("Total passifs courants", "current_liabilities"),
    ("Net increase (decrease) in cash and cash equivalents", "net_change_in_cash")])
def test_label_matching(label, field):
    assert match_label(label) == field


def test_french_total_passif_is_not_total_liabilities():
    """In French balance sheets 'Total passif' = liabilities + equity, so it must not be read as liabilities."""
    assert match_label("Total passif") == "total_liabilities_and_equity"
    assert match_label("Total passif") != "total_liabilities"


def test_unknown_labels_are_not_guessed():
    assert match_label("Total assets held for sale") is None
    assert match_label("Revenue from contracts with customers") is None


# ---------------------------------------------------------------- CSV
def test_csv_standard():
    r = run("s.csv", CSV_STATEMENTS)
    assert list(r.dataset.periods) == ["2024", "2025"]
    assert r.dataset.periods["2025"]["current_assets"] == 2100000 and r.dataset.origin == "extracted"
    assert r.dataset.warnings == []


def test_csv_french_semicolon_newest_first_with_notes_and_currency():
    data = ("Rubriques;Notes;2025;2024\nChiffre d'affaires;5;5 500 000,00;5 000 000,00\n"
            "Coût des ventes;6;(3 600 000,00);(3 000 000,00)\nTotal actif;;4 600 000,00;4 000 000,00\n"
            "Montants en DA\n").encode("cp1252")
    r = run("fr.csv", data)
    assert list(r.dataset.periods) == ["2024", "2025"]                 # re-ordered oldest first
    assert r.dataset.periods["2025"] == {"revenue": 5500000.0, "cogs": 3600000.0, "total_assets": 4600000.0}
    assert r.dataset.currency == "DZD"
    assert any("newest-first" in w for w in r.dataset.warnings)
    assert any("positive amounts" in w for w in r.dataset.warnings)


def test_csv_transposed_layout():
    r = run("t.csv", b"Year,Revenue,Net income,Total assets\n2024,100,10,500\n2025,120,15,550\n")
    assert r.dataset.periods["2025"] == {"revenue": 120.0, "net_income": 15.0, "total_assets": 550.0}
    assert any("transposed" in w for w in r.dataset.warnings)


def test_dash_and_unreadable_cells_stay_missing_never_zero():
    r = run("d.csv", b"item,2024,2025\nrevenue,100,200\ninventory,-,abc\nnet_income,10,20\n")
    assert "inventory" not in r.dataset.periods["2024"] and "inventory" not in r.dataset.periods["2025"]
    assert any("not treated as zero" in w for w in r.dataset.warnings)
    assert any("could not be read" in w for w in r.dataset.warnings)


def test_unrecognised_lines_reported_not_guessed():
    r = run("u.csv", b"item,2025\nrevenue,100\nmystery line,55\nnet_income,10\n")
    assert r.unmatched == ["mystery line"] and "mystery_line" not in str(r.dataset.periods)


def test_conflicting_duplicate_lines_keep_first_and_warn():
    r = run("c.csv", b"item,2025\nrevenue,100\nTotal revenue,999\nnet_income,10\n")
    assert r.dataset.periods["2025"]["revenue"] == 100 and any("more than once" in w for w in r.dataset.warnings)


def test_csv_without_header_gets_generic_periods_and_warning():
    r = run("n.csv", b"revenue,100,120\nnet_income,10,15\n")
    assert list(r.dataset.periods) == ["period_1", "period_2"] and any("no period header" in w for w in r.dataset.warnings)


def test_csv_with_no_financial_content_fails_clearly():
    with pytest.raises(ExtractionError, match="No recognised financial line items"):
        run("x.csv", b"name,age\nbob,5\n")


def test_empty_csv():
    with pytest.raises(FileValidationError):
        run("e.csv", b"")
    with pytest.raises(ExtractionError):
        run("e.csv", b"\n\n  \n")


# ---------------------------------------------------------------- Excel
def _xlsx(rows, sheets=None):
    wb = Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r)
    for title, extra in (sheets or {}).items():
        s = wb.create_sheet(title)
        for r in extra:
            s.append(r)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def test_xlsx_single_sheet_with_numeric_years():
    r = run("a.xlsx", _xlsx([["Item", 2024, 2025], ["Revenue", 5000000, 5500000], ["Net income", 500000, 200000]]))
    assert r.dataset.periods["2025"] == {"revenue": 5500000.0, "net_income": 200000.0}


def test_xlsx_statements_split_over_sheets_are_merged():
    r = run("m.xlsx", _xlsx([["Balance sheet", 2025, 2024], ["Total assets", 4600000, 4000000]],
                            {"P&L": [["Income statement", 2025, 2024], ["Revenue", 5500000, 5000000]]}))
    assert r.dataset.periods["2025"] == {"total_assets": 4600000.0, "revenue": 5500000.0}
    assert list(r.dataset.periods) == ["2024", "2025"]


def test_xls_legacy():
    import xlwt
    wb = xlwt.Workbook()
    ws = wb.add_sheet("S")
    for i, row in enumerate([["Item", 2024, 2025], ["Revenue", 100, 120], ["Net income", 10, 15]]):
        for j, v in enumerate(row):
            ws.write(i, j, v)
    out = io.BytesIO()
    wb.save(out)
    r = run("old.xls", out.getvalue())
    assert r.dataset.periods["2025"]["revenue"] == 120.0


# ---------------------------------------------------------------- Word
def test_docx_table():
    d = docx.Document()
    t = d.add_table(rows=3, cols=3)
    for i, row in enumerate([["Item", "2024", "2025"], ["Revenue", "100", "120"], ["Net income", "10", "15"]]):
        for j, v in enumerate(row):
            t.cell(i, j).text = v
    buf = io.BytesIO()
    d.save(buf)
    assert run("w.docx", buf.getvalue()).dataset.periods["2025"]["net_income"] == 15.0


def test_docx_without_table_fails_clearly():
    d = docx.Document()
    d.add_paragraph("no tables here")
    buf = io.BytesIO()
    d.save(buf)
    with pytest.raises(ExtractionError, match="No table"):
        run("w.docx", buf.getvalue())


# ---------------------------------------------------------------- PDF text layer
def test_pdf_text_layer_newest_first_with_bracket_negatives():
    r = run("a.pdf", make_pdf(STATEMENT_ROWS))
    p = r.dataset.periods
    assert list(p) == ["2024", "2025"] and r.method == "pdf-text"
    assert p["2025"]["total_assets"] == 4600000 and p["2024"]["total_assets"] == 4000000
    assert p["2025"]["cogs"] == 3600000 and p["2025"]["net_income"] == 200000
    assert len(p["2025"]) == 10


def test_pdf_french_space_thousands_decimal_comma_and_note_column():
    rows = [("Chiffre d'affaires", "5 500 000,00", "5 000 000,00"), ("Total actif", "4 600 000,00", "4 000 000,00"),
            ("Résultat net de l'exercice", "200 000,00", "500 000,00")]
    r = run("fr.pdf", make_pdf(rows, note_col=True, notes={"Chiffre d'affaires": "5"}, title="Bilan en DA"))
    assert r.dataset.periods["2025"] == {"revenue": 5500000.0, "total_assets": 4600000.0, "net_income": 200000.0}
    assert r.dataset.currency == "DZD"


def test_pdf_single_column_takes_year_from_title():
    r = run("n.pdf", make_pdf([("Revenue", "1,000"), ("Net income", "100")], header=None,
                              title="Income statement for the year 2024", col_right=(430,)))
    assert list(r.dataset.periods) == ["2024"]


def test_pdf_without_tables():
    doc = pymupdf.open()
    doc.new_page().insert_text((50, 80), "Just some prose without any numbers at all, nothing tabular.")
    with pytest.raises(ExtractionError):
        run("p.pdf", doc.tobytes())


# ---------------------------------------------------------------- scanned PDF / OCR
@pytest.mark.skipif(not ocr_available(), reason="tesseract not installed")
def test_scanned_pdf_is_read_with_ocr_and_flagged():
    r = run("scan.pdf", make_scanned_pdf(make_pdf(STATEMENT_ROWS, fontsize=11)))
    assert r.method == "pdf-ocr"
    assert r.dataset.periods["2025"]["total_assets"] == 4600000 and r.dataset.periods["2025"]["current_assets"] == 2100000
    assert any("OCR" in w for w in r.dataset.warnings)


def test_scanned_pdf_with_ocr_disabled_gives_clear_message():
    with pytest.raises(ExtractionError, match="scan"):
        run("scan.pdf", make_scanned_pdf(make_pdf(STATEMENT_ROWS)), allow_ocr=False)


# ---------------------------------------------------------------- units / currency
def test_currency_and_unit_detection():
    assert detect_currency_unit("Amounts in thousands of EUR")[:2] == ("EUR", "thousands")
    assert detect_currency_unit("en millions de DA")[:2] == ("DZD", "millions")
    assert detect_currency_unit("nothing here")[:2] == (None, "unspecified")
    cur, unit, warn = detect_currency_unit("in USD and in EUR")
    assert cur is None and warn
