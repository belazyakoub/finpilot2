"""Profitability ratios."""
from __future__ import annotations

from typing import Dict, List, Optional

from .common import average_balance, get, ratio_metric
from .derived import derive
from .models import Metric


def _gross(v: float) -> str:
    return (f"{v:.1%} of revenue remains after direct costs. Compare with prior periods and with "
            "businesses in the same sector; acceptable levels vary widely by industry.")


def _operating(v: float) -> str:
    if v < 0:
        return "Operating costs exceeded gross profit in this period (an operating loss)."
    return f"{v:.1%} of revenue remains after operating costs, before interest and tax."


def _net(v: float) -> str:
    if v < 0:
        return "The period ended with a net loss."
    return f"{v:.1%} of revenue is kept as profit after all costs, interest and tax."


def _roa(v: float) -> str:
    return (f"Each unit of assets generated {v:.1%} net profit. Asset-heavy and asset-light businesses "
            "differ greatly, so compare with similar companies.")


def _roe(v: float) -> str:
    return (f"Owners' funds generated a {v:.1%} return. A high ROE can also result from high borrowing, "
            "so read it together with the solvency ratios.")


def profitability_metrics(values: Dict[str, float], previous: Optional[Dict[str, float]] = None,
                          basis: str = "closing", period: str = "") -> List[Metric]:
    v, derived = derive(values)
    notes_gp = [derived["gross_profit"]] if "gross_profit" in derived else []
    notes_op = [derived["operating_income"]] if "operating_income" in derived else []
    revenue = get(v, "revenue")
    assets, a_desc, a_notes = average_balance(values, previous, "total_assets", basis)
    equity, e_desc, e_notes = average_balance(values, previous, "equity", basis)
    net = get(v, "net_income")

    return [
        ratio_metric(key="gross_margin", name="Gross Profit Margin", category="profitability", unit="percent",
                     formula="Gross profit / Revenue", num_label="Gross profit", num=get(v, "gross_profit"),
                     den_label="Revenue", den=revenue, interpret=_gross, notes=notes_gp, period=period,
                     meaning="Share of sales left after the direct cost of the goods or services sold."),
        ratio_metric(key="operating_margin", name="Operating Profit Margin", category="profitability",
                     unit="percent", formula="Operating income / Revenue", num_label="Operating income",
                     num=get(v, "operating_income"), den_label="Revenue", den=revenue, interpret=_operating,
                     notes=notes_op, period=period,
                     meaning="Share of sales left after operating costs, before interest and tax."),
        ratio_metric(key="net_margin", name="Net Profit Margin", category="profitability", unit="percent",
                     formula="Net income / Revenue", num_label="Net income", num=net, den_label="Revenue",
                     den=revenue, interpret=_net, period=period,
                     meaning="Share of sales that ends up as profit for the owners."),
        ratio_metric(key="roa", name="Return on Assets (ROA)", category="profitability", unit="percent",
                     formula=f"Net income / {a_desc.capitalize()}", num_label="Net income", num=net,
                     den_label=a_desc.capitalize(), den=assets, interpret=_roa, notes=a_notes, period=period,
                     meaning="Profit generated for each unit of assets the business uses."),
        ratio_metric(key="roe", name="Return on Equity (ROE)", category="profitability", unit="percent",
                     formula=f"Net income / {e_desc.capitalize()}", num_label="Net income", num=net,
                     den_label=e_desc.capitalize(), den=equity, interpret=_roe, notes=e_notes, period=period,
                     meaning="Profit generated for each unit of owners' funds."),
    ]
