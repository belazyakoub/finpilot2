"""Balance sheet, income statement and cash flow analysis; vertical, horizontal and YoY analysis."""
from __future__ import annotations

from typing import Dict, List, Optional

from utils.helpers import fmt_number, fmt_pct, year_of
from .common import amount_metric, get, pct_change, ratio_metric
from .derived import derive
from .models import ALL_FIELDS, BALANCE_FIELDS, FIELD_LABELS, INCOME_FIELDS, Metric

BALANCE_TOLERANCE = 0.001   # 0.1% of total assets (or 1 currency unit, whichever is larger)


# ---------------------------------------------------------------- balance sheet
def balance_identity(values: Dict[str, float]) -> dict:
    """Check Assets = Liabilities + Equity (or = Total liabilities and equity)."""
    assets = get(values, "total_assets")
    tl, eq = get(values, "total_liabilities"), get(values, "equity")
    tle = get(values, "total_liabilities_and_equity")
    if assets is not None and tl is not None and eq is not None:
        rhs, how = tl + eq, "Total liabilities + Total equity"
    elif assets is not None and tle is not None:
        rhs, how = tle, "Total liabilities and equity"
    else:
        return {"status": "unavailable", "difference": None, "compared": "",
                "message": "Needs total assets plus either (total liabilities and total equity) "
                           "or total liabilities and equity."}
    diff = assets - rhs
    tolerance = max(1.0, BALANCE_TOLERANCE * abs(assets))
    ok = abs(diff) <= tolerance
    return {"status": "balanced" if ok else "unbalanced", "difference": diff, "tolerance": tolerance,
            "compared": f"Total assets vs {how}",
            "message": ("Total assets equal liabilities plus equity within tolerance." if ok else
                        f"Total assets differ from {how.lower()} by {fmt_number(diff, 2)}. "
                        "Check for a missing line, a wrong column or a typing error.")}


def consistency_issues(values: Dict[str, float]) -> List[str]:
    """Internal sub-total consistency of a balance sheet / income statement."""
    issues = []
    g = lambda k: get(values, k)
    ca, ta, cl, tl = g("current_assets"), g("total_assets"), g("current_liabilities"), g("total_liabilities")
    if ca is not None and ta is not None and ca > ta * (1 + BALANCE_TOLERANCE) + 1:
        issues.append("Current assets exceed total assets.")
    if cl is not None and tl is not None and cl > tl * (1 + BALANCE_TOLERANCE) + 1:
        issues.append("Current liabilities exceed total liabilities.")
    parts = [g(k) for k in ("cash", "receivables", "inventory")]
    if ca is not None and all(p is not None for p in parts) and sum(parts) > ca * (1 + BALANCE_TOLERANCE) + 1:
        issues.append("Cash + receivables + inventory exceed current assets.")
    for k in ("cash", "receivables", "inventory", "total_assets", "current_assets", "revenue"):
        if g(k) is not None and g(k) < 0:
            issues.append(f"{FIELD_LABELS[k]} is negative, which is unusual.")
    if g("equity") is not None and g("equity") < 0:
        issues.append("Total equity is negative (liabilities exceed assets).")
    rev, cogs, gp = g("revenue"), g("cogs"), g("gross_profit")
    if None not in (rev, cogs, gp) and abs((rev - cogs) - gp) > max(1.0, 0.001 * abs(rev)):
        issues.append("Reported gross profit differs from revenue minus cost of goods sold.")
    return issues


def vertical_analysis(values: Dict[str, float], statement: str) -> List[dict]:
    """Each line as a % of total assets (balance sheet) or of revenue (income statement)."""
    v, derived = derive(values)
    fields, base_key = ((BALANCE_FIELDS, "total_assets") if statement == "balance"
                        else (INCOME_FIELDS, "revenue"))
    base = get(v, base_key)
    rows = []
    for f in fields:
        amount = get(v, f)
        if amount is None:
            continue
        pct = None if not base else amount / base
        rows.append({"field": f, "label": FIELD_LABELS[f], "amount": amount,
                     "percent_of_base": pct, "base": FIELD_LABELS[base_key],
                     "derived": f in derived})
    return rows


def analyze_balance_sheet(values: Dict[str, float]) -> dict:
    ca, cl = get(values, "current_assets"), get(values, "current_liabilities")
    return {"identity": balance_identity(values), "issues": consistency_issues(values),
            "working_capital": None if ca is None or cl is None else ca - cl,
            "composition": vertical_analysis(values, "balance")}


def analyze_income_statement(values: Dict[str, float]) -> dict:
    v, derived = derive(values)
    return {"gross_profit": get(v, "gross_profit"), "operating_income": get(v, "operating_income"),
            "net_income": get(v, "net_income"), "derived": derived,
            "structure": vertical_analysis(values, "income"),
            "issues": [i for i in consistency_issues(values) if "gross profit" in i.lower() or "revenue" in i.lower()]}


# ---------------------------------------------------------------- cash flow
def analyze_cash_flow(values: Dict[str, float], previous: Optional[Dict[str, float]] = None) -> dict:
    ocf, icf, fcf_fin = (get(values, k) for k in ("operating_cash_flow", "investing_cash_flow", "financing_cash_flow"))
    net, capex = get(values, "net_change_in_cash"), get(values, "capex")
    out = {"operating": ocf, "investing": icf, "financing": fcf_fin, "net_change_reported": net,
           "free_cash_flow": None if ocf is None or capex is None else ocf - capex, "issues": []}
    if None not in (ocf, icf, fcf_fin):
        total = ocf + icf + fcf_fin
        out["sum_of_activities"] = total
        if net is not None and abs(total - net) > max(1.0, 0.001 * max(abs(total), abs(net))):
            out["issues"].append("Operating + investing + financing cash flows do not equal the reported net "
                                 "change in cash (exchange differences or a missing line may explain this).")
    closing, opening = get(values, "cash"), get(previous or {}, "cash")
    if closing is not None and opening is not None:
        out["change_in_cash_balance"] = closing - opening
        compare = net if net is not None else out.get("sum_of_activities")
        if compare is not None and abs((closing - opening) - compare) > max(1.0, 0.001 * abs(closing)):
            out["issues"].append("The change in the cash balance differs from the cash flow statement total.")
    return out


def cash_flow_metrics(values: Dict[str, float], previous: Optional[Dict[str, float]] = None,
                      basis: str = "closing", period: str = "") -> List[Metric]:
    ocf, capex, ni = get(values, "operating_cash_flow"), get(values, "capex"), get(values, "net_income")
    net = get(values, "net_change_in_cash")
    net_note: List[str] = []
    if net is None:
        closing, opening = get(values, "cash"), get(previous or {}, "cash")
        if closing is not None and opening is not None:
            net, net_note = closing - opening, ["Derived from the change in the cash balance, not from a cash flow statement."]

    def interp_ocf(v): return ("Operations absorbed cash in this period." if v < 0 else
                               "Operations generated cash in this period.")

    return [
        amount_metric(key="operating_cash_flow", name="Operating Cash Flow", category="cash_flow",
                      formula="Reported net cash from operating activities", parts={"Operating cash flow": ocf},
                      compute=lambda p: p["Operating cash flow"],
                      calc_text=lambda p, r: f"Reported value = {fmt_number(r, 2)}", interpret=interp_ocf,
                      period=period, meaning="Cash produced or used by day-to-day operations."),
        amount_metric(key="free_cash_flow", name="Free Cash Flow", category="cash_flow",
                      formula="Operating cash flow - Capital expenditure",
                      parts={"Operating cash flow": ocf, "Capital expenditure": capex},
                      compute=lambda p: p["Operating cash flow"] - p["Capital expenditure"],
                      calc_text=lambda p, r: f"{fmt_number(p['Operating cash flow'], 2)} - "
                                             f"{fmt_number(p['Capital expenditure'], 2)} = {fmt_number(r, 2)}",
                      interpret=lambda v: ("Cash left after investing in fixed assets." if v >= 0 else
                                           "Operations did not fund capital spending in this period."),
                      period=period, meaning="Cash available after maintaining or expanding fixed assets."),
        amount_metric(key="net_change_in_cash", name="Net Change in Cash", category="cash_flow",
                      formula="Reported net change in cash (or closing cash - opening cash)",
                      parts={"Net change in cash": net}, compute=lambda p: p["Net change in cash"],
                      calc_text=lambda p, r: f"= {fmt_number(r, 2)}", notes=net_note,
                      interpret=lambda v: "Cash increased." if v > 0 else ("Cash decreased." if v < 0 else "Cash unchanged."),
                      period=period, meaning="How much the cash balance moved during the period."),
        ratio_metric(key="cash_conversion", name="Cash Conversion (OCF / Net income)", category="cash_flow",
                     unit="ratio", formula="Operating cash flow / Net income", num_label="Operating cash flow",
                     num=ocf, den_label="Net income", den=ni, period=period,
                     interpret=lambda v: ("Operating cash flow was below reported profit; check receivables, "
                                          "inventory and other working-capital movements." if v < 1 else
                                          "Operating cash flow was at least equal to reported profit."),
                     meaning="How much of reported profit turned into operating cash."),
    ]


# ---------------------------------------------------------------- period comparison
def check_period_compatibility(old_label: str, new_label: str) -> List[str]:
    warnings = []
    if old_label == new_label:
        warnings.append("The two periods are the same.")
        return warnings
    y0, y1 = year_of(old_label), year_of(new_label)
    if y0 is not None and y1 is not None:
        if y1 < y0:
            warnings.append("The 'to' period is earlier than the 'from' period.")
        elif y1 - y0 != 1:
            warnings.append(f"The periods are {y1 - y0} years apart, not consecutive.")
    else:
        warnings.append("Period labels do not contain a year, so their order and length cannot be verified.")
    return warnings


def year_over_year(old: Dict[str, float], new: Dict[str, float], threshold: float = 0.30) -> List[dict]:
    """Change for every field reported in either period. Missing values stay missing."""
    rows = []
    old, new = derive(old)[0], derive(new)[0]
    for f in ALL_FIELDS:
        if f not in old and f not in new:
            continue
        o, n = get(old, f), get(new, f)
        change = None if o is None or n is None else n - o
        pct = pct_change(o, n)
        notes = []
        if o is None or n is None:
            notes.append("Not reported in one of the periods.")
        elif o == 0:
            notes.append("Percentage change undefined (base is zero).")
        elif o < 0:
            notes.append("Base is negative; percentage uses its absolute value.")
        rows.append({"field": f, "label": FIELD_LABELS[f], "old": o, "new": n, "change": change,
                     "change_pct": pct, "unusual": pct is not None and abs(pct) >= threshold,
                     "notes": " ".join(notes)})
    return rows


def horizontal_analysis(periods: Dict[str, Dict[str, float]], fields: Optional[List[str]] = None) -> List[dict]:
    """Trend of each line against the first (base) period, plus period-on-period change."""
    labels = list(periods)
    derived_periods = {p: derive(v)[0] for p, v in periods.items()}
    rows = []
    for f in fields or ALL_FIELDS:
        series = {p: get(derived_periods[p], f) for p in labels}
        if all(v is None for v in series.values()):
            continue
        base = series[labels[0]]
        row = {"field": f, "label": FIELD_LABELS[f], "values": series,
               "vs_base_pct": {p: pct_change(base, series[p]) for p in labels[1:]},
               "vs_previous_pct": {p: pct_change(series[labels[i]], series[p])
                                   for i, p in enumerate(labels[1:])}}
        rows.append(row)
    return rows
