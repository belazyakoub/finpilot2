"""Liquidity ratios and working capital."""
from __future__ import annotations

from typing import Dict, List, Optional

from utils.helpers import fmt_number
from .common import amount_metric, get, ratio_metric
from .models import Metric


def _current(v: float) -> str:
    if v < 1:
        return ("Current liabilities exceed current assets: short-term assets would not fully cover "
                "short-term obligations at the reporting date. Review the timing of receipts and payments "
                "before drawing conclusions.")
    return ("Current assets exceed current liabilities. A very high ratio can also mean idle cash or "
            "slow-moving inventory, so look at the composition of current assets.")


def _quick(v: float) -> str:
    if v < 1:
        return "Liquid assets (excluding inventory) are below current liabilities."
    return "Liquid assets (excluding inventory) cover current liabilities."


def _cash(v: float) -> str:
    return (f"Cash alone covers {v:.2f} times current liabilities. Holding very little or a lot of cash "
            "can both be appropriate depending on the business model.")


def _wc(v: float) -> str:
    return ("Negative working capital: short-term obligations exceed short-term assets." if v < 0
            else "Positive working capital: short-term assets exceed short-term obligations.")


def liquidity_metrics(values: Dict[str, float], previous: Optional[Dict[str, float]] = None,
                      basis: str = "closing", period: str = "") -> List[Metric]:
    ca, cl = get(values, "current_assets"), get(values, "current_liabilities")
    inv, cash = get(values, "inventory"), get(values, "cash")
    quick_num = None if ca is None or inv is None else ca - inv

    quick = ratio_metric(
        key="quick_ratio", name="Quick Ratio", category="liquidity", unit="ratio",
        formula="(Current assets - Inventory) / Current liabilities", num_label="Current assets - Inventory",
        num=quick_num, den_label="Current liabilities", den=cl, interpret=_quick, period=period,
        inputs={"Current assets": ca, "Inventory": inv, "Current liabilities": cl},
        notes=["Prepaid expenses are not deducted because they are not reported separately."],
        meaning="Ability to meet short-term obligations without relying on selling inventory.")
    quick.missing = [n for n, x in (("Current assets", ca), ("Inventory", inv), ("Current liabilities", cl)) if x is None]
    if quick.missing:
        quick.status, quick.calculation = "unavailable", "Not calculated: missing " + ", ".join(quick.missing) + "."

    return [
        ratio_metric(key="current_ratio", name="Current Ratio", category="liquidity", unit="ratio",
                     formula="Current assets / Current liabilities", num_label="Current assets", num=ca,
                     den_label="Current liabilities", den=cl, interpret=_current, period=period,
                     meaning="Ability to cover obligations due within a year with assets expected to be "
                             "converted to cash within a year."),
        quick,
        ratio_metric(key="cash_ratio", name="Cash Ratio", category="liquidity", unit="ratio",
                     formula="Cash and equivalents / Current liabilities", num_label="Cash and equivalents",
                     num=cash, den_label="Current liabilities", den=cl, interpret=_cash, period=period,
                     meaning="Ability to pay current liabilities from cash on hand alone."),
        amount_metric(key="working_capital", name="Working Capital", category="liquidity",
                      formula="Current assets - Current liabilities",
                      parts={"Current assets": ca, "Current liabilities": cl},
                      compute=lambda p: p["Current assets"] - p["Current liabilities"],
                      calc_text=lambda p, r: f"{fmt_number(p['Current assets'], 2)} - "
                                             f"{fmt_number(p['Current liabilities'], 2)} = {fmt_number(r, 2)}",
                      interpret=_wc, period=period,
                      meaning="Short-term assets left after short-term obligations are settled."),
    ]
