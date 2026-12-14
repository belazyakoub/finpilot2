"""Upload validation, dataset validation, security-oriented behaviour."""
import io
import zipfile

import pytest

from document_processing import safe_filename, validate_dataset, validate_upload
from financial_engine import FinancialDataset
from utils.error_handler import FileValidationError, RedactingFilter, redact, user_message
from utils.helpers import safe_csv_cell
from factories import CSV_STATEMENTS, make_pdf, STATEMENT_ROWS

LIMIT = 10 * 1024 * 1024


@pytest.mark.parametrize("name,data,msg", [
    ("a.exe", b"MZ", "Unsupported"), ("a", b"x", "Unsupported"), ("a.csv", b"", "empty"),
    ("a.pdf", b"not a pdf at all", "not a valid PDF"), ("a.xlsx", b"junk", "not a valid .xlsx"),
    ("a.docx", b"junk", "not a valid .docx"), ("a.xls", b"junk", "not a valid .xls"),
    ("a.csv", b"a,b\x00\x01", "binary")])
def test_rejections_have_clear_messages(name, data, msg):
    with pytest.raises(FileValidationError, match=msg):
        validate_upload(name, data, LIMIT)


def test_size_limit():
    with pytest.raises(FileValidationError, match="limit"):
        validate_upload("a.csv", b"x" * 2000, 1000)


def test_valid_files_pass():
    assert validate_upload("a.csv", CSV_STATEMENTS, LIMIT) == "csv"
    assert validate_upload("A.PDF", make_pdf(STATEMENT_ROWS), LIMIT) == "pdf"


def test_zip_bomb_and_wrong_member_rejected():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/workbook.xml", "<x/>")
        z.writestr("big.bin", b"0" * (210 * 1024 * 1024 // 20))    # compresses well; sum of sizes checked
        for i in range(2100):
            z.writestr(f"f{i}.txt", "a")
    with pytest.raises(FileValidationError):
        validate_upload("a.xlsx", buf.getvalue(), 10**9)


def test_corrupted_files_never_crash_extraction_pipeline(tmp_path):
    from storage.ingest import ingest
    from storage.repository import Repository
    repo = Repository()
    for name, data in [("a.pdf", b"%PDF-1.4 broken"), ("b.csv", b"\xff\xfe\x00\x01\x02garbage"),
                       ("c.docx", None)]:
        if data is None:
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as z:
                z.writestr("word/document.xml", "<broken")
            data = buf.getvalue()
        out = ingest(repo, "w", name, data, LIMIT)
        assert out.status == "failed" and out.error and "Traceback" not in out.error


def test_filename_sanitised():
    assert safe_filename("../../etc/passwd") == "passwd"
    assert safe_filename("a\\b\\c.csv") == "c.csv"
    assert safe_filename("x\x00y.csv") == "xy.csv"
    assert safe_filename("") == "document" and len(safe_filename("a" * 500 + ".csv")) <= 120


def test_csv_formula_injection_neutralised():
    assert safe_csv_cell("=HYPERLINK(\"http://x\")") == "'=HYPERLINK(\"http://x\")"
    assert safe_csv_cell("+1") == "'+1" and safe_csv_cell("normal") == "normal" and safe_csv_cell(5) == 5


def test_secrets_are_redacted_from_logs():
    assert "AIzaSyA1234567890abcdefghijklmnop" not in redact("key AIzaSyA1234567890abcdefghijklmnop failed")
    assert "sk-abcdefghijklmnopqrstuv" not in redact("Authorization: Bearer sk-abcdefghijklmnopqrstuv")
    assert "supersecretvalue" not in redact("api_key=supersecretvalue")


def test_internal_errors_are_not_exposed():
    assert "secret" not in user_message(RuntimeError("secret path /etc/x"))


def test_dataset_validation_flags_problems():
    ds = FinancialDataset(periods={"2025": {"total_assets": 100, "total_liabilities": 50, "equity": 10,
                                            "current_assets": 150, "inventory": -5}}, currency=None)
    msgs = " ".join(i.message for i in validate_dataset(ds))
    assert "differ" in msgs and "exceed total assets" in msgs and "negative" in msgs
    assert [i.level for i in validate_dataset(FinancialDataset())] == ["error"]


def test_clean_dataset_has_no_warnings():
    ds = FinancialDataset(periods={"2025": {"total_assets": 100, "total_liabilities": 60, "equity": 40}},
                          currency="DZD", unit="units")
    assert not [i for i in validate_dataset(ds) if i.level in ("warning", "error")]
