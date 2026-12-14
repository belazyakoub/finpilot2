"""Rule-based risk indicators. These are screening rules with stated thresholds, not verdicts."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from utils.helpers import fmt_number, fmt_pct
from .common import get, pct_change
from .derived import derive
from .statements import balance_identity, consistency_issues

THRESHOLDS = {"current_ratio": 1.0, "debt_to_equity": 2.0, "interest_coverage": 1.5,
              "revenue_decline": 0.10, "profit_decline": 0.30, "inventory_gap": 0.20}


@dataclass
class RiskFlag:
    severity: str      # attention | watch | data_quality
    title: str
    evidence: str
    what_to_check: str
    period: str = ""

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def identify_risks(values: Dict[str, float], previous: Optional[Dict[str, float]] = None,
                   period: str = "", previous_label: str = "") -> List[RiskFlag]:
    v = derive(values)[0]
    flags: List[RiskFlag] = []
    g = lambda k: get(v, k)

    def add(sev, title, evidence, check):
        flags.append(RiskFlag(sev, title, evidence, check, period))

    ca, cl = g("current_assets"), g("current_liabilities")
    if ca is not None and cl not in (None, 0) and cl > 0 and ca / cl < THRESHOLDS["current_ratio"]:
        add("attention", "Short-term liquidity pressure",
            f"Current ratio is {ca / cl:.2f} (current assets {fmt_number(ca)} vs current liabilities {fmt_number(cl)}).",
            "Review due dates of payables and loans, expected collections, and available credit lines.")
    ni = g("net_income")
    if ni is not None and ni < 0:
        add("attention", "Net loss", f"Net income is {fmt_number(ni)}.",
            "Identify whether the loss is driven by margins, operating costs, interest or one-off items.")
    oi = g("operating_income")
    if oi is not None and oi < 0:
        add("attention", "Operating loss", f"Operating income is {fmt_number(oi)}.",
            "Compare gross margin and operating expenses with the prior period.")
    ocf = g("operating_cash_flow")
    if ocf is not None and ocf < 0:
        add("attention", "Negative operating cash flow", f"Operating cash flow is {fmt_number(ocf)}.",
            "Look at receivables, inventory and payables movements; confirm how the gap is financed.")
    elif ocf is not None and ni is not None and ni > 0 and ocf < 0.5 * ni:
        add("watch", "Profit not converting to cash",
            f"Operating cash flow ({fmt_number(ocf)}) is below half of net income ({fmt_number(ni)}).",
            "Check growth in receivables and inventory.")
    eq, tl = g("equity"), g("total_liabilities")
    if eq is not None and eq < 0:
        add("attention", "Negative equity", f"Total equity is {fmt_number(eq)}.",
            "Review accumulated losses and creditor support; check going-concern disclosures.")
    elif eq and tl is not None and tl / eq > THRESHOLDS["debt_to_equity"]:
        add("watch", "High leverage", f"Liabilities are {tl / eq:.2f} times equity "
            f"(screening threshold {THRESHOLDS['debt_to_equity']:.1f}).",
            "Look at debt maturity, interest cost and covenant terms.")
    ebit, interest = g("operating_income"), g("interest_expense")
    if ebit is not None and interest and interest > 0 and ebit / interest < THRESHOLDS["interest_coverage"]:
        add("watch", "Thin interest coverage", f"Operating income covers interest {ebit / interest:.2f} times.",
            "Review the interest burden against operating cash flow.")

    if previous is not None:
        p = derive(previous)[0]
        pg = lambda k: get(p, k)
        suffix = f" versus {previous_label}" if previous_label else " versus the previous period"
        rev_ch = pct_change(pg("revenue"), g("revenue"))
        if rev_ch is not None and rev_ch <= -THRESHOLDS["revenue_decline"]:
            add("watch", "Revenue decline", f"Revenue changed {fmt_pct(rev_ch)}{suffix}.",
                "Understand volume, price and customer effects.")
        ni_ch = pct_change(pg("net_income"), g("net_income"))
        if ni_ch is not None and pg("net_income") > 0 and ni_ch <= -THRESHOLDS["profit_decline"]:
            add("watch", "Sharp fall in profit", f"Net income changed {fmt_pct(ni_ch)}{suffix}.",
                "Break the movement down into margin, operating cost and financing effects.")
        for key, label in (("inventory", "Inventory"), ("receivables", "Receivables")):
            ch = pct_change(pg(key), g(key))
            if ch is not None and rev_ch is not None and ch - rev_ch >= THRESHOLDS["inventory_gap"] and ch > 0:
                add("watch", f"{label} growing faster than revenue",
                    f"{label} changed {fmt_pct(ch)} while revenue changed {fmt_pct(rev_ch)}{suffix}.",
                    "Check ageing, obsolescence or collection problems." if key == "receivables"
                    else "Check slow-moving stock and the possibility of write-downs.")
        gm_now = None if g("revenue") in (None, 0) or g("gross_profit") is None else g("gross_profit") / g("revenue")
        gm_prev = None if pg("revenue") in (None, 0) or pg("gross_profit") is None else pg("gross_profit") / pg("revenue")
        if gm_now is not None and gm_prev is not None and gm_now - gm_prev <= -0.05:
            add("watch", "Gross margin compression",
                f"Gross margin moved from {fmt_pct(gm_prev)} to {fmt_pct(gm_now)}.",
                "Review input costs, pricing and sales mix.")

    ident = balance_identity(values)
    if ident["status"] == "unbalanced":
        add("data_quality", "Balance sheet does not balance", ident["message"],
            "Verify the extracted figures against the source document before relying on any ratio.")
    for issue in consistency_issues(values):
        if "negative" not in issue.lower() or "equity" not in issue.lower():
            add("data_quality", "Inconsistent figures", issue, "Verify the figures against the source document.")
    return flags
