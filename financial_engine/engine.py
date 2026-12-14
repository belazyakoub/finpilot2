"""Orchestration: run every calculation for a confirmed dataset. Fully deterministic, no AI."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .common import get
from .derived import derive
from .efficiency import efficiency_metrics
from .liquidity import liquidity_metrics
from .models import FinancialDataset, Metric
from .profitability import profitability_metrics
from .risks import RiskFlag, identify_risks
from .solvency import solvency_metrics
from .statements import (analyze_balance_sheet, analyze_cash_flow, analyze_income_statement,
                         balance_identity, cash_flow_metrics)

CATEGORIES = [("profitability", "Profitability"), ("liquidity", "Liquidity"), ("solvency", "Solvency and debt"),
              ("efficiency", "Efficiency"), ("cash_flow", "Cash flow")]
_BUILDERS = [profitability_metrics, liquidity_metrics, solvency_metrics, efficiency_metrics, cash_flow_metrics]


@dataclass
class Analysis:
    dataset: FinancialDataset
    basis: str
    metrics: Dict[str, List[Metric]] = field(default_factory=dict)   # period -> metrics
    risks: Dict[str, List[RiskFlag]] = field(default_factory=dict)   # period -> flags

    @property
    def latest(self) -> Optional[str]:
        return self.dataset.labels[-1] if self.dataset.labels else None

    def metric(self, period: str, key: str) -> Optional[Metric]:
        return next((m for m in self.metrics.get(period, []) if m.key == key), None)

    def value(self, period: str, key: str) -> Optional[float]:
        m = self.metric(period, key)
        return m.value if m else None

    def by_category(self, period: str, category: str) -> List[Metric]:
        return [m for m in self.metrics.get(period, []) if m.category == category]

    def series(self, key: str) -> Dict[str, Optional[float]]:
        return {p: self.value(p, key) for p in self.dataset.labels}


def analyze(dataset: FinancialDataset, basis: str = "closing") -> Analysis:
    """Calculate all indicators for every period. `basis` is 'closing' or 'average'."""
    result = Analysis(dataset=dataset, basis=basis)
    for label in dataset.labels:
        values, previous = dataset.values(label), dataset.previous(label)
        metrics: List[Metric] = []
        for build in _BUILDERS:
            metrics.extend(build(values, previous, basis, label))
        result.metrics[label] = metrics
        result.risks[label] = identify_risks(values, previous, label, dataset.previous_label(label) or "")
    return result


# ---------------------------------------------------------------- dashboard KPIs
def kpis(analysis: Analysis, period: Optional[str] = None) -> List[dict]:
    """The dashboard indicators. An indicator is returned only when its inputs exist."""
    ds = analysis.dataset
    period = period or analysis.latest
    if period is None:
        return []
    values, derived = derive(ds.values(period))
    previous = ds.previous(period)
    prev_values = derive(previous)[0] if previous else {}
    out: List[dict] = []

    def money(key, label, formula, note=""):
        v = get(values, key)
        if v is not None:
            out.append({"key": key, "label": label, "value": v, "unit": "currency", "formula": formula,
                        "previous": get(prev_values, key), "note": derived.get(key, note)})

    def metric(key, label, unit):
        m = analysis.metric(period, key)
        if m and m.available:
            prev = analysis.value(ds.previous_label(period), key) if ds.previous_label(period) else None
            out.append({"key": key, "label": label, "value": m.value, "unit": unit, "formula": m.formula,
                        "previous": prev, "note": "; ".join(m.notes)})

    money("revenue", "Total Revenue", "Reported revenue")
    money("total_expenses", "Total Expenses", "Reported total expenses")
    money("net_income", "Net Profit", "Reported net income")
    metric("net_margin", "Profit Margin", "percent")
    money("current_assets", "Current Assets", "Reported")
    money("current_liabilities", "Current Liabilities", "Reported")
    metric("working_capital", "Working Capital", "currency")
    metric("current_ratio", "Current Ratio", "ratio")
    metric("debt_ratio", "Debt Ratio", "ratio")
    for key, label in (("operating_cash_flow", "Cash Flow (operating)"), ("net_change_in_cash", "Net Change in Cash")):
        m = analysis.metric(period, key)
        if m and m.available:
            prev_label = ds.previous_label(period)
            out.append({"key": key, "label": label, "value": m.value, "unit": "currency", "formula": m.formula,
                        "previous": analysis.value(prev_label, key) if prev_label else None,
                        "note": "; ".join(m.notes)})
            if key == "operating_cash_flow":
                break
    return out


def statement_summary(dataset: FinancialDataset, period: str) -> dict:
    values, previous = dataset.values(period), dataset.previous(period)
    return {"period": period, "balance_sheet": analyze_balance_sheet(values),
            "income_statement": analyze_income_statement(values),
            "cash_flow": analyze_cash_flow(values, previous),
            "balance_identity": balance_identity(values)}
