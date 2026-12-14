"""Solvency and debt ratios."""
from __future__ import annotations

from typing import Dict, List, Optional

from .common import get, ratio_metric
from .derived import derive
from .models import Metric


def _debt_ratio(v: float) -> str:
    return (f"Liabilities finance {v:.1%} of total assets. Acceptable levels depend on the sector and on "
            "the maturity and cost of the debt.")


def _de(v: float) -> str:
    return (f"The business owes {v:.2f} units of liabilities for each unit of owners' funds. "
            "Total liabilities (not only borrowings) are used, so trade payables are included.")


def _equity(v: float) -> str:
    return f"Owners' funds finance {v:.1%} of total assets."


def _icr(v: float) -> str:
    if v < 1:
        return "Operating income did not cover interest expense in this period."
    return f"Operating income covered interest expense {v:.2f} times."


def solvency_metrics(values: Dict[str, float], previous: Optional[Dict[str, float]] = None,
                     basis: str = "closing", period: str = "") -> List[Metric]:
    v, derived = derive(values)
    tl, ta, eq = get(v, "total_liabilities"), get(v, "total_assets"), get(v, "equity")
    return [
        ratio_metric(key="debt_ratio", name="Debt Ratio", category="solvency", unit="ratio",
                     formula="Total liabilities / Total assets", num_label="Total liabilities", num=tl,
                     den_label="Total assets", den=ta, interpret=_debt_ratio, period=period,
                     meaning="Proportion of the assets financed by creditors."),
        ratio_metric(key="debt_to_equity", name="Debt-to-Equity Ratio", category="solvency", unit="ratio",
                     formula="Total liabilities / Total equity", num_label="Total liabilities", num=tl,
                     den_label="Total equity", den=eq, interpret=_de, period=period,
                     meaning="Creditors' claims relative to the owners' own funds."),
        ratio_metric(key="equity_ratio", name="Equity Ratio", category="solvency", unit="ratio",
                     formula="Total equity / Total assets", num_label="Total equity", num=eq,
                     den_label="Total assets", den=ta, interpret=_equity, period=period,
                     meaning="Proportion of the assets financed by the owners."),
        ratio_metric(key="interest_coverage", name="Interest Coverage Ratio", category="solvency",
                     unit="times", formula="Operating income (EBIT) / Interest expense",
                     num_label="Operating income (EBIT)", num=get(v, "operating_income"),
                     den_label="Interest expense", den=get(v, "interest_expense"), interpret=_icr, period=period,
                     notes=[derived["operating_income"]] if "operating_income" in derived else [],
                     meaning="How many times operating profit covers the interest due."),
    ]
