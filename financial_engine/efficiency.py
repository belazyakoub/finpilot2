"""Efficiency (activity) ratios."""
from __future__ import annotations

from typing import Dict, List, Optional

from .common import average_balance, get, ratio_metric
from .models import Metric


def _turn(label: str):
    def f(v: float) -> str:
        days = 365 / v if v else None
        extra = f" (about {days:,.0f} days per turn on a 365-day year)" if days else ""
        return f"{label} {v:.2f} times in the period{extra}. Compare with prior periods and the sector."
    return f


def efficiency_metrics(values: Dict[str, float], previous: Optional[Dict[str, float]] = None,
                       basis: str = "closing", period: str = "") -> List[Metric]:
    revenue, cogs = get(values, "revenue"), get(values, "cogs")
    assets, a_desc, a_notes = average_balance(values, previous, "total_assets", basis)
    inv, i_desc, i_notes = average_balance(values, previous, "inventory", basis)
    rec, r_desc, r_notes = average_balance(values, previous, "receivables", basis)
    pay, p_desc, p_notes = average_balance(values, previous, "payables", basis)
    return [
        ratio_metric(key="asset_turnover", name="Asset Turnover", category="efficiency", unit="times",
                     formula=f"Revenue / {a_desc.capitalize()}", num_label="Revenue", num=revenue,
                     den_label=a_desc.capitalize(), den=assets, interpret=_turn("Assets turned over"),
                     notes=a_notes, period=period, meaning="Sales generated for each unit of assets."),
        ratio_metric(key="inventory_turnover", name="Inventory Turnover", category="efficiency", unit="times",
                     formula=f"Cost of goods sold / {i_desc.capitalize()}", num_label="Cost of goods sold",
                     num=cogs, den_label=i_desc.capitalize(), den=inv, interpret=_turn("Inventory turned over"),
                     notes=i_notes, period=period, meaning="How quickly inventory is sold and replaced."),
        ratio_metric(key="receivables_turnover", name="Receivables Turnover", category="efficiency",
                     unit="times", formula=f"Revenue / {r_desc.capitalize()}", num_label="Revenue", num=revenue,
                     den_label=r_desc.capitalize(), den=rec, interpret=_turn("Receivables were collected"),
                     notes=r_notes + ["Total revenue is used because credit sales are not reported separately."],
                     period=period, meaning="How quickly customers pay."),
        ratio_metric(key="payables_turnover", name="Payables Turnover", category="efficiency", unit="times",
                     formula=f"Cost of goods sold / {p_desc.capitalize()}", num_label="Cost of goods sold",
                     num=cogs, den_label=p_desc.capitalize(), den=pay, interpret=_turn("Payables were settled"),
                     notes=p_notes + ["Cost of goods sold is used because purchases are not reported separately."],
                     period=period, meaning="How quickly the business pays its suppliers."),
    ]
