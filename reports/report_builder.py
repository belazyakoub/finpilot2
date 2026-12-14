"""Assemble report content from engine output. AI text is optional and always labelled."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional

from financial_engine.engine import Analysis, kpis, statement_summary
from financial_engine.models import FinancialDataset
from financial_engine.statements import horizontal_analysis, year_over_year
from utils.helpers import fmt_money, fmt_pct

LIMITATIONS = [
    "Figures come from the uploaded document and were confirmed by the user; FinPilot has not audited them.",
    "All ratios are calculated by deterministic formulas shown in this report; AI text never alters a number.",
    "Ratios depend on accounting policies, the sector and the period; no single ratio establishes that a "
    "company is financially healthy or unhealthy.",
    "Averages use opening and closing balances only when stated; otherwise closing balances are used.",
    "Receivables turnover uses total revenue (credit sales are not reported); payables turnover uses cost of "
    "goods sold (purchases are not reported).",
    "Risk indicators are screening rules with fixed thresholds, not conclusions.",
]


@dataclass
class ReportContent:
    company: str
    dataset: FinancialDataset
    analysis: Analysis
    prepared_by: str = ""
    ai: Dict[str, str] = field(default_factory=dict)         # summary / observations / recommendations
    ai_warnings: List[str] = field(default_factory=list)
    generated_at: str = field(default_factory=lambda: datetime.now().strftime("%d %B %Y, %H:%M"))

    @property
    def period_text(self) -> str:
        labels = self.dataset.labels
        return labels[0] if len(labels) == 1 else f"{labels[0]} to {labels[-1]}"

    @property
    def latest(self) -> str:
        return self.analysis.latest

    @property
    def has_ai(self) -> bool:
        return any(self.ai.values())


def build_report(dataset: FinancialDataset, analysis: Analysis, company: str = "", prepared_by: str = "",
                 ai: Optional[Dict[str, str]] = None, ai_warnings: Optional[List[str]] = None) -> ReportContent:
    return ReportContent(company=company or dataset.company or "Company (name not provided)", dataset=dataset,
                         analysis=analysis, prepared_by=prepared_by, ai=ai or {}, ai_warnings=ai_warnings or [])


def deterministic_summary(c: ReportContent) -> List[str]:
    """Plain facts from the engine. No interpretation beyond stating the numbers."""
    a, ds, p = c.analysis, c.dataset, c.latest
    cur = ds.currency
    lines = []
    ni = ds.values(p).get("net_income")
    rev = ds.values(p).get("revenue")
    if rev is not None:
        lines.append(f"Revenue for {p} was {fmt_money(rev, cur)}.")
    if ni is not None:
        margin = a.value(p, "net_margin")
        lines.append(f"Net income was {fmt_money(ni, cur)}" + (f", a net margin of {fmt_pct(margin)}." if margin is not None else "."))
    cr, wc = a.value(p, "current_ratio"), a.value(p, "working_capital")
    if cr is not None:
        lines.append(f"The current ratio was {cr:.2f}" + (f" and working capital {fmt_money(wc, cur)}." if wc is not None else "."))
    de = a.value(p, "debt_to_equity")
    if de is not None:
        lines.append(f"Total liabilities were {de:.2f} times total equity.")
    prev = ds.previous_label(p)
    if prev:
        changed = [r for r in year_over_year(ds.values(prev), ds.values(p)) if r["unusual"]]
        if changed:
            lines.append(f"Compared with {prev}, these lines moved by 30% or more: "
                         + ", ".join(f"{r['label']} ({fmt_pct(r['change_pct'])})" for r in changed[:6]) + ".")
    return lines or ["Not enough confirmed figures were available for a numerical summary."]


def points_to_verify(c: ReportContent) -> List[str]:
    return [f"{r.title}: {r.what_to_check}" for r in c.analysis.risks.get(c.latest, [])]
