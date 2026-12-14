"""Transaction screening and audit checklists preserved from Stage 1.

Results are indicators for investigation, never evidence of fraud.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

# Friday (4) and Saturday (5) are the weekend in Algeria; change for other jurisdictions.
DEFAULT_WEEKEND = (4, 5)

CHECKLISTS = {
    "cash": ["Reconcile bank to ledger", "Obtain bank confirmations", "Test cut-off", "Review segregation of duties"],
    "receivables": ["Send confirmations", "Review ageing", "Test later receipts", "Assess expected credit losses (IFRS 9)"],
    "inventory": ["Attend the count", "Test cost against net realisable value (IAS 2)", "Test cut-off"],
    "payables": ["Reconcile supplier statements", "Search for unrecorded liabilities", "Test three-way match"],
    "revenue": ["Apply IFRS 15 five steps", "Test cut-off", "Review credit notes after year end"],
    "fixed_assets": ["Verify existence", "Vouch additions", "Recalculate depreciation", "Assess impairment (IAS 36)"],
}


def generate_audit_checklist(area: str) -> dict:
    return {"area": area, "steps": CHECKLISTS.get(area, [])}


def detect_anomalies(df: pd.DataFrame, weekend=DEFAULT_WEEKEND) -> dict:
    """Columns: date, description, amount, party; optional approved_by."""
    df = df.rename(columns=lambda c: str(c).strip().lower()).copy()
    missing = {"date", "description", "amount", "party"} - set(df.columns)
    if missing:
        return {"error": f"Missing columns: {sorted(missing)}"}
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
    flags = []

    def flag(i, kind, procedure):
        r = df.loc[i]
        flags.append({"row": int(df.index.get_loc(i)) + 2, "party": str(r["party"]),
                      "amount": None if pd.isna(r["amount"]) else float(r["amount"]),
                      "indicator": kind, "suggested_procedure": procedure})

    valid = df.dropna(subset=["date", "amount"])
    for _, g in valid.sort_values("date").groupby(["party", "amount"]):
        for i in g.index[g["date"].diff().dt.days <= 7]:
            flag(i, "Possible duplicate", "Match to invoice, order and receipt")
    amounts = valid["amount"]
    med = amounts.median() if len(amounts) else 0
    mad = np.median(np.abs(amounts - med)) if len(amounts) else 0
    for i, r in valid.iterrows():
        if mad and 0.6745 * abs(r["amount"] - med) / mad > 3.5:
            flag(i, "Unusual amount", "Inspect support and authorisation")
        if r["date"].weekday() in weekend:
            flag(i, "Weekend posting (Fri/Sat)", "Confirm who posted it and why")
        if "approved_by" in df and pd.isna(r.get("approved_by")):
            flag(i, "No approver (control weakness)", "Test the approval control")
    unreadable = int(df[["date", "amount"]].isna().any(axis=1).sum())
    return {"transactions": len(df), "unreadable_rows": unreadable, "flags": flags,
            "note": "Anomalies need investigation; they do not establish fraud."}
