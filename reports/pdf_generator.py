"""PDF generation with ReportLab: branded pages, wrapped tables, native charts, 'Page x of y'."""
from __future__ import annotations

import io
import re
from typing import Dict, List, Optional
from xml.sax.saxutils import escape

from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.charts.legends import Legend
from reportlab.graphics.charts.linecharts import HorizontalLineChart
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas
from reportlab.platypus import (BaseDocTemplate, Frame, KeepTogether, PageBreak, PageTemplate, Paragraph,
                                Spacer, Table, TableStyle)

from financial_engine.engine import CATEGORIES, kpis, statement_summary
from financial_engine.models import FIELD_LABELS, origin_label
from financial_engine.statements import horizontal_analysis, year_over_year
from utils.helpers import fmt_money, fmt_number, fmt_pct, format_by_unit
from .report_builder import LIMITATIONS, ReportContent, deterministic_summary, points_to_verify

BLUE, BLUE_DARK, BLUE_TINT = colors.HexColor("#376B91"), colors.HexColor("#1F4568"), colors.HexColor("#EAF2F8")
BAND = colors.HexColor("#142B45")
OLIVE, OLIVE_TINT = colors.HexColor("#71864A"), colors.HexColor("#EEF2E6")
NAVY, GREY, LINE = colors.HexColor("#142B45"), colors.HexColor("#697586"), colors.HexColor("#E5EAF0")
PAGE_W, PAGE_H = A4
MARGIN = 2.0 * cm
FRAME_W = PAGE_W - 2 * MARGIN

ST = {
    "title": ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=24, leading=28, textColor=NAVY),
    "sub": ParagraphStyle("sub", fontName="Helvetica", fontSize=11, leading=15, textColor=GREY),
    "h1": ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=14, leading=18, textColor=BLUE_DARK,
                         spaceBefore=14, spaceAfter=6, keepWithNext=1),
    "h2": ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=10.5, leading=14, textColor=NAVY,
                         spaceBefore=8, spaceAfter=3, keepWithNext=1),
    "body": ParagraphStyle("body", fontName="Helvetica", fontSize=9.5, leading=13.5, textColor=NAVY, spaceAfter=4),
    "bullet": ParagraphStyle("bullet", fontName="Helvetica", fontSize=9.5, leading=13.5, textColor=NAVY,
                             leftIndent=12, bulletIndent=2, spaceAfter=2),
    "small": ParagraphStyle("small", fontName="Helvetica", fontSize=8, leading=10.5, textColor=GREY),
    "intro": ParagraphStyle("intro", fontName="Helvetica", fontSize=8, leading=10.5, textColor=GREY, keepWithNext=1),
    "cell": ParagraphStyle("cell", fontName="Helvetica", fontSize=8, leading=10, textColor=NAVY),
    "cellb": ParagraphStyle("cellb", fontName="Helvetica-Bold", fontSize=8, leading=10, textColor=NAVY),
    "cellr": ParagraphStyle("cellr", fontName="Helvetica", fontSize=8, leading=10, textColor=NAVY, alignment=2),
    "head": ParagraphStyle("head", fontName="Helvetica-Bold", fontSize=8, leading=10, textColor=colors.white),
    "headr": ParagraphStyle("headr", fontName="Helvetica-Bold", fontSize=8, leading=10, textColor=colors.white, alignment=2),
    "ai": ParagraphStyle("ai", fontName="Helvetica", fontSize=9.5, leading=13.5, textColor=NAVY, spaceAfter=4),
}


def safe(text) -> str:
    """Escape for ReportLab and replace characters Helvetica cannot draw (it covers Latin-1)."""
    s = escape(str(text if text is not None else ""))
    return s.encode("latin-1", "replace").decode("latin-1")


def P(text, style="body") -> Paragraph:
    return Paragraph(safe(text), ST[style])


def md_to_flowables(markdown: str, style: str = "ai") -> list:
    """Very small markdown subset (bullets, **bold**, headings) -> flowables."""
    out = []
    for raw in (markdown or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        bold = lambda s: re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", safe(s))
        if re.match(r"^#{1,4}\s", line):
            out.append(Paragraph(bold(re.sub(r"^#{1,4}\s*", "", line)), ST["h2"]))
        elif re.match(r"^[-*•]\s+", line):
            out.append(Paragraph(bold(re.sub(r"^[-*•]\s+", "", line)), ST["bullet"], bulletText="•"))
        else:
            out.append(Paragraph(bold(line), ST[style]))
    return out


def table(data: List[List], widths_cm: List[float], header: bool = True, zebra: bool = True) -> Table:
    widths = [w * cm for w in widths_cm]
    scale = FRAME_W / sum(widths)
    t = Table(data, colWidths=[w * scale for w in widths], repeatRows=1 if header else 0)
    style = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 5),
             ("RIGHTPADDING", (0, 0), (-1, -1), 5), ("TOPPADDING", (0, 0), (-1, -1), 4),
             ("BOTTOMPADDING", (0, 0), (-1, -1), 4), ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE)]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), BLUE_DARK))
    if zebra:
        for i in range(1 if header else 0, len(data)):
            if i % 2 == 0:
                style.append(("BACKGROUND", (0, i), (-1, i), BLUE_TINT))
    t.setStyle(TableStyle(style))
    return t


def C(text, style="cell") -> Paragraph:
    return Paragraph(safe(text), ST[style])


class NumberedCanvas(canvas.Canvas):
    """Two-pass canvas so every page can show 'Page x of y'."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._saved: List[dict] = []

    def showPage(self):
        self._saved.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._saved)
        for state in self._saved:
            self.__dict__.update(state)
            self._decorate(total)
            super().showPage()
        super().save()

    def _decorate(self, total: int):
        self.setStrokeColor(LINE)
        self.line(MARGIN, 1.5 * cm, PAGE_W - MARGIN, 1.5 * cm)
        self.setFont("Helvetica", 7.5)
        self.setFillColor(GREY)
        self.drawString(MARGIN, 1.0 * cm, "FinPilot - financial analysis report. Generated with AI assistance; verify before relying on it.")
        self.drawRightString(PAGE_W - MARGIN, 1.0 * cm, f"Page {self._pageNumber} of {total}")
        self.setFillColor(BAND)
        self.rect(0, PAGE_H - 0.9 * cm, PAGE_W, 0.9 * cm, stroke=0, fill=1)
        self.setFillColor(colors.white)
        self.setFont("Helvetica-Bold", 9)
        self.drawString(MARGIN, PAGE_H - 0.6 * cm, "FinPilot")
        self.setFont("Helvetica", 8)
        self.drawRightString(PAGE_W - MARGIN, PAGE_H - 0.6 * cm, "Financial Analysis Report")


# ------------------------------------------------------------------ charts
def _bar_chart(title: str, cats: List[str], series: Dict[str, List[float]], palette) -> Optional[Drawing]:
    if not series or not cats:
        return None
    d = Drawing(FRAME_W, 190)
    d.add(String(0, 176, title, fontName="Helvetica-Bold", fontSize=9, fillColor=NAVY))
    ch = VerticalBarChart()
    ch.x, ch.y, ch.width, ch.height = 50, 40, FRAME_W - 70, 120
    ch.data = list(series.values())
    ch.categoryAxis.categoryNames = cats
    ch.categoryAxis.labels.fontName = ch.valueAxis.labels.fontName = "Helvetica"
    ch.categoryAxis.labels.fontSize = ch.valueAxis.labels.fontSize = 7.5
    ch.valueAxis.labelTextFormat = lambda v: f"{v:,.0f}"
    ch.valueAxis.strokeColor = ch.categoryAxis.strokeColor = LINE
    ch.groupSpacing, ch.barSpacing = 12, 2
    for i, col in enumerate(palette[: len(series)]):
        ch.bars[i].fillColor, ch.bars[i].strokeColor = col, None
    d.add(ch)
    leg = Legend()
    leg.x, leg.y, leg.fontName, leg.fontSize = 60, 18, "Helvetica", 7.5
    leg.alignment, leg.columnMaximum = "right", 1
    leg.colorNamePairs = [(palette[i], n) for i, n in enumerate(series)]
    leg.deltax, leg.dxTextSpace = 90, 4
    d.add(leg)
    return d


def _line_chart(title: str, cats: List[str], series: Dict[str, List[float]], palette) -> Optional[Drawing]:
    if len(cats) < 2 or not series:
        return None
    d = Drawing(FRAME_W, 190)
    d.add(String(0, 176, title, fontName="Helvetica-Bold", fontSize=9, fillColor=NAVY))
    ch = HorizontalLineChart()
    ch.x, ch.y, ch.width, ch.height = 50, 40, FRAME_W - 70, 120
    ch.data = list(series.values())
    ch.categoryAxis.categoryNames = cats
    ch.categoryAxis.labels.fontName = ch.valueAxis.labels.fontName = "Helvetica"
    ch.categoryAxis.labels.fontSize = ch.valueAxis.labels.fontSize = 7.5
    ch.valueAxis.labelTextFormat = lambda v: f"{v:.0f}%"
    ch.valueAxis.strokeColor = ch.categoryAxis.strokeColor = LINE
    for i, col in enumerate(palette[: len(series)]):
        ch.lines[i].strokeColor, ch.lines[i].strokeWidth = col, 2
    d.add(ch)
    leg = Legend()
    leg.x, leg.y, leg.fontName, leg.fontSize = 60, 18, "Helvetica", 7.5
    leg.alignment, leg.columnMaximum, leg.deltax, leg.dxTextSpace = "right", 1, 90, 4
    leg.colorNamePairs = [(palette[i], n) for i, n in enumerate(series)]
    d.add(leg)
    return d


def _complete(values: List[Optional[float]]) -> bool:
    return all(v is not None for v in values)


# ------------------------------------------------------------------ sections
def _cover(c: ReportContent) -> list:
    ds = c.dataset
    items = [Spacer(1, 1.2 * cm), P("Financial Analysis Report", "title"), Spacer(1, 4),
             P(c.company, "sub"), Spacer(1, 14)]
    rows = [[C("Company", "cellb"), C(c.company)], [C("Reporting period", "cellb"), C(c.period_text)],
            [C("Source document", "cellb"), C(ds.source)],
            [C("Currency / unit", "cellb"), C(f"{ds.currency or 'not specified'} / {ds.unit}")],
            [C("Data status", "cellb"), C(origin_label(ds))],
            [C("Ratio basis", "cellb"), C("Average of opening and closing balances" if c.analysis.basis == "average"
                                            else "Closing balances")],
            [C("Prepared by", "cellb"), C(c.prepared_by or "-")], [C("Generated", "cellb"), C(c.generated_at)]]
    items.append(table(rows, [4, 13], header=False, zebra=False))
    if ds.is_demo:
        items += [Spacer(1, 8), P("DEMONSTRATION DATA: the figures in this report belong to a fictional company "
                                  "and must not be used for any real decision.", "h2")]
    items += [Spacer(1, 10), P("Legend: figures are 'Extracted' from the document and 'User-confirmed'; indicators are "
                               "'Calculated' by FinPilot's deterministic engine; text marked 'AI-generated' is an "
                               "interpretation, not a calculation.", "small")]
    return items


def _executive(c: ReportContent) -> list:
    items = [P("1. Executive summary", "h1")]
    items.append(P("Calculated facts", "h2"))
    items += [Paragraph(safe(line), ST["bullet"], bulletText="•") for line in deterministic_summary(c)]
    if c.ai.get("summary"):
        items += [P("AI-generated interpretation", "h2")] + md_to_flowables(c.ai["summary"])
    return items


def _performance(c: ReportContent) -> list:
    a, ds = c.analysis, c.dataset
    items = [P("2. Financial performance overview", "h1")]
    cards = kpis(a, c.latest)
    if cards:
        rows = [[C("Indicator", "head"), C(f"{c.latest}", "headr"), C("Previous", "headr"), C("Basis", "head")]]
        for k in cards:
            rows.append([C(k["label"], "cellb"), C(format_by_unit(k["value"], k["unit"], ds.currency), "cellr"),
                         C(format_by_unit(k["previous"], k["unit"], ds.currency) if k["previous"] is not None else "n/a", "cellr"),
                         C(k["formula"] + (f" ({k['note']})" if k["note"] else ""))])
        items.append(table(rows, [4.2, 3, 3, 6.8]))
    else:
        items.append(P("No headline indicators could be calculated from the confirmed figures."))
    labels = ds.labels
    series = {}
    for name, key in (("Revenue", "revenue"), ("Total expenses", "total_expenses"), ("Net income", "net_income")):
        vals = [ds.values(p).get(key) for p in labels]
        if key == "total_expenses" and not _complete(vals):
            from financial_engine.derived import derive
            vals = [derive(ds.values(p))[0].get(key) for p in labels]
        if _complete(vals):
            series[name] = vals
    chart = _bar_chart("Revenue, expenses and net income", labels, series, [BLUE, OLIVE, NAVY])
    if chart:
        items += [Spacer(1, 8), KeepTogether([chart])]
    margins = {}
    for name, key in (("Gross margin", "gross_margin"), ("Operating margin", "operating_margin"), ("Net margin", "net_margin")):
        vals = [a.value(p, key) for p in labels]
        if _complete(vals):
            margins[name] = [v * 100 for v in vals]
    chart = _line_chart("Profitability evolution (% of revenue)", labels, margins, [BLUE, OLIVE, NAVY])
    if chart:
        items += [Spacer(1, 6), KeepTogether([chart])]
    return items


def _ratios(c: ReportContent) -> list:
    a, ds, p = c.analysis, c.dataset, c.latest
    items = [P(f"3. Financial ratios and formulas (period {p})", "h1"),
             P("Every indicator shows its formula, the input figures, the calculation and the result. "
               "Indicators whose inputs are missing are listed as not calculated; missing figures are never treated as zero.", "intro")]
    for cat, title in CATEGORIES:
        metrics = a.by_category(p, cat)
        if not metrics:
            continue
        rows = [[C("Indicator", "head"), C("Formula and calculation", "head"), C("Result", "headr"), C("Meaning", "head")]]
        for m in metrics:
            calc = f"<b>{safe(m.formula)}</b><br/>{safe(m.calculation)}" + (
                "<br/><i>" + safe(" ".join(m.notes)) + "</i>" if m.notes else "")
            result = format_by_unit(m.value, m.unit, ds.currency) if m.available else "n/a"
            rows.append([C(m.name, "cellb"), Paragraph(calc, ST["cell"]), C(result, "cellb"), C(m.meaning)])
        items += [P(title, "h2"), table(rows, [3.3, 7.0, 2.2, 4.5])]
    return items


def _balance(c: ReportContent) -> list:
    ds, p = c.dataset, c.latest
    s = statement_summary(ds, p)["balance_sheet"]
    items = [P("4. Balance sheet analysis", "h1")]
    ident = s["identity"]
    items.append(P(f"Balance check: {ident['message']}"))
    rows = [[C("Line", "head"), C("Amount", "headr"), C("% of total assets", "headr")]]
    for r in s["composition"]:
        rows.append([C(r["label"]), C(fmt_number(r["amount"]), "cellr"), C(fmt_pct(r["percent_of_base"]), "cellr")])
    items.append(table(rows, [8, 4.5, 4.5]) if len(rows) > 1 else P("No balance sheet figures were available."))
    for issue in s["issues"]:
        items.append(P("Note: " + issue, "small"))
    return items


def _income(c: ReportContent) -> list:
    ds = c.dataset
    items = [P("5. Income statement analysis", "h1")]
    rows = [[C("Line", "head")] + [C(p, "headr") for p in ds.labels] + [C("Change (latest vs first)", "headr")]]
    for r in horizontal_analysis(ds.periods, ["revenue", "cogs", "gross_profit", "operating_expenses",
                                              "operating_income", "interest_expense", "net_income"]):
        last = ds.labels[-1]
        change = r["vs_base_pct"].get(last) if len(ds.labels) > 1 else None
        rows.append([C(r["label"])] + [C(fmt_number(r["values"][p]), "cellr") for p in ds.labels] +
                    [C(fmt_pct(change), "cellr")])
    items.append(table(rows, [5] + [3] * len(ds.labels) + [3]) if len(rows) > 1 else P("No income statement figures were available."))
    items.append(P("Derived lines (gross profit, operating income) are calculated when not reported; "
                   "percentage changes use the absolute value of the base.", "small"))
    return items


def _cashflow(c: ReportContent) -> list:
    a, ds = c.analysis, c.dataset
    items = [P("6. Cash flow analysis", "h1")]
    rows = [[C("Indicator", "head")] + [C(p, "headr") for p in ds.labels]]
    for key in ("operating_cash_flow", "free_cash_flow", "net_change_in_cash", "cash_conversion"):
        ms = [a.metric(p, key) for p in ds.labels]
        if any(m and m.available for m in ms):
            rows.append([C(ms[0].name, "cellb")] + [C(format_by_unit(m.value, m.unit, ds.currency) if m and m.available else "n/a", "cellr") for m in ms])
    if len(rows) == 1:
        return items + [P("No cash flow figures were provided, and the cash balance could not be compared across periods.")]
    items.append(table(rows, [5] + [3.5] * len(ds.labels)))
    for p in ds.labels:
        for issue in statement_summary(ds, p)["cash_flow"]["issues"]:
            items.append(P(f"{p}: {issue}", "small"))
    vals = [a.value(p, "operating_cash_flow") for p in ds.labels]
    chart = _bar_chart("Operating cash flow", ds.labels, {"Operating cash flow": vals}, [BLUE]) if _complete(vals) else None
    if chart:
        items += [Spacer(1, 6), KeepTogether([chart])]
    return items


def _risks(c: ReportContent) -> list:
    items = [P("7. Identified financial risks", "h1"),
             P("Rule-based screening indicators with stated thresholds. They point to areas to investigate; "
               "they are not conclusions.", "intro")]
    flags = c.analysis.risks.get(c.latest, [])
    if not flags:
        return items + [P("No screening rule was triggered for the latest period with the data available.")]
    rows = [[C("Indicator", "head"), C("Evidence", "head"), C("What to check", "head")]]
    for f in flags:
        tag = {"attention": "Attention", "watch": "Watch", "data_quality": "Data quality"}[f.severity]
        rows.append([Paragraph(f"<b>{safe(f.title)}</b><br/>{tag}", ST["cell"]), C(f.evidence), C(f.what_to_check)])
    return items + [table(rows, [4, 6.5, 6.5])]


def _ai(c: ReportContent) -> list:
    items = [P("8. AI-generated observations", "h1")]
    if not c.ai.get("observations"):
        return items + [P("AI observations were not requested for this report.")]
    items.append(P("AI-generated interpretation of the calculated figures. It does not change any number.", "intro"))
    items += md_to_flowables(c.ai["observations"])
    for w in c.ai_warnings:
        items.append(P("Verification notice: " + w, "small"))
    return items


def _recommendations(c: ReportContent) -> list:
    items = [P("9. Recommendations", "h1")]
    if c.ai.get("recommendations"):
        items.append(P("AI-generated, based on the evidence above; each should be validated by a qualified professional.", "intro"))
        items += md_to_flowables(c.ai["recommendations"])
    verify = points_to_verify(c)
    items.append(P("Points to verify (from the screening rules)", "h2"))
    items += [Paragraph(safe(v), ST["bullet"], bulletText="•") for v in verify] or [P("None triggered.")]
    return items


def _limitations(c: ReportContent) -> list:
    items = [P("10. Limitations and assumptions", "h1")]
    items += [Paragraph(safe(t), ST["bullet"], bulletText="•") for t in LIMITATIONS]
    if c.dataset.warnings:
        items.append(P("Extraction notes for this document", "h2"))
        items += [Paragraph(safe(w), ST["bullet"], bulletText="•") for w in c.dataset.warnings]
    if c.dataset.edited:
        items.append(P(f"{len(c.dataset.edited)} figure(s) were edited by the user after extraction.", "small"))
    return items


def generate_pdf(content: ReportContent) -> bytes:
    """Build the report. Raises only on programming errors; callers show a generic message."""
    buffer = io.BytesIO()
    doc = BaseDocTemplate(buffer, pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=1.8 * cm,
                          bottomMargin=2.0 * cm, title=f"FinPilot report - {content.company}", author="FinPilot")
    doc.addPageTemplates([PageTemplate(id="main", frames=[Frame(MARGIN, 2.0 * cm, FRAME_W, PAGE_H - 3.8 * cm, id="f")])])
    story = _cover(content) + [PageBreak()]
    for build in (_executive, _performance, _ratios, _balance, _income, _cashflow, _risks, _ai, _recommendations, _limitations):
        story += build(content)
    doc.build(story, canvasmaker=NumberedCanvas)
    return buffer.getvalue()
