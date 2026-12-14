"""PDF report generation: content, layout (nothing cut off), resilience."""
import pymupdf
import pytest

from financial_engine import FinancialDataset, analyze
from reports.pdf_generator import NumberedCanvas, generate_pdf, md_to_flowables, safe
from reports.report_builder import build_report, deterministic_summary
from storage.demo import demo_dataset


def pdf_for(ds, **kw):
    return generate_pdf(build_report(ds, analyze(ds), **kw))


def text_of(pdf: bytes) -> str:
    with pymupdf.open(stream=pdf, filetype="pdf") as d:
        return "\n".join(p.get_text() for p in d)


@pytest.fixture(scope="module")
def demo_pdf():
    return pdf_for(demo_dataset(), company="Demo Company (fictional)", prepared_by="QA",
                   ai={"summary": "Profit **fell** in 2025.", "observations": "### Facts\n- Inventory rose.",
                       "recommendations": "- Review slow stock."}, ai_warnings=["Check 99%."])


def test_pdf_is_valid_and_paginated(demo_pdf):
    assert demo_pdf.startswith(b"%PDF")
    with pymupdf.open(stream=demo_pdf, filetype="pdf") as d:
        n = d.page_count
        assert n >= 4
        for i, page in enumerate(d, 1):
            assert f"Page {i} of {n}" in page.get_text()


def test_all_twelve_report_sections_present(demo_pdf):
    t = text_of(demo_pdf)
    for needle in ("Demo Company (fictional)", "2023 to 2025", "Executive summary", "Financial performance overview",
                   "Financial ratios and formulas", "Balance sheet analysis", "Income statement analysis",
                   "Cash flow analysis", "Identified financial risks", "AI-generated observations", "Recommendations",
                   "Limitations and assumptions", "FinPilot"):
        assert needle in t, needle


def test_formulas_inputs_and_results_are_in_the_report(demo_pdf):
    t = text_of(demo_pdf)
    assert "Current assets / Current liabilities" in t and "2,100,000.00 / 1,500,000.00 = 1.40" in t


def test_demo_data_and_ai_text_are_labelled(demo_pdf):
    t = text_of(demo_pdf)
    assert "DEMONSTRATION DATA" in t and "AI-generated interpretation" in t and "Verification notice" in t


def test_nothing_is_cut_off_the_page(demo_pdf):
    """Every word must lie inside the printable area (page minus margins), on every page."""
    with pymupdf.open(stream=demo_pdf, filetype="pdf") as d:
        for page in d:
            r = page.rect
            for x0, y0, x1, y1, *_ in page.get_text("words"):
                assert x0 >= 0.0 and x1 <= r.width - 0.5 and y0 >= 0 and y1 <= r.height, (page.number, x0, x1)
            # body text must also respect the 2 cm side margins (header/footer excepted: they sit in the margins)
            for x0, y0, x1, y1, *_ in page.get_text("words"):
                if 40 < y0 < r.height - 50:
                    assert x0 >= 56 and x1 <= r.width - 56 + 1, (page.number, round(x0), round(x1))


def test_charts_are_rendered(demo_pdf):
    with pymupdf.open(stream=demo_pdf, filetype="pdf") as d:
        assert sum(len(p.get_drawings()) for p in d) > 50


def test_report_without_ai_says_so_and_still_has_content():
    t = text_of(pdf_for(demo_dataset()))
    assert "AI observations were not requested" in t and "Calculated facts" in t


def test_minimal_data_report_does_not_crash_or_invent():
    ds = FinancialDataset(periods={"2025": {"revenue": 1000}}, origin="confirmed", source="x.csv")
    t = text_of(pdf_for(ds))
    assert "Revenue for 2025 was 1,000" in t and "Current Ratio" in t and "Not calculated: missing" in t
    assert "No cash flow figures were provided" in t


def test_single_period_has_no_line_chart_but_builds():
    ds = demo_dataset()
    ds.periods = {"2025": ds.periods["2025"]}
    assert pdf_for(ds).startswith(b"%PDF")


def test_hostile_and_non_latin_text_does_not_break_the_pdf():
    t = text_of(pdf_for(demo_dataset(), company="<b>شركة</b> & <script>alert(1)</script> " + "Very long name " * 12,
                        prepared_by="Zoë Müller"))
    assert "Financial Analysis Report" in t and "Zoë Müller" in t and "<script>" in t     # escaped, shown literally


def test_many_periods_table_fits():
    ds = demo_dataset()
    base = ds.periods["2025"]
    ds.periods = {str(2015 + i): dict(base, revenue=base["revenue"] + i * 1000) for i in range(9)}
    with pymupdf.open(stream=pdf_for(ds), filetype="pdf") as d:
        for page in d:
            assert all(w[2] <= page.rect.width for w in page.get_text("words"))


def test_deterministic_summary_uses_only_available_figures():
    ds = FinancialDataset(periods={"2025": {"net_income": -50, "revenue": 500}}, origin="confirmed")
    lines = deterministic_summary(build_report(ds, analyze(ds)))
    assert any("-50" in l for l in lines) and not any("current ratio" in l.lower() for l in lines)


def test_markdown_subset_and_escaping():
    flow = md_to_flowables("### Title\n- **bold** <b>x</b>\nplain & text")
    assert len(flow) == 3 and safe("é€") == "é?"
