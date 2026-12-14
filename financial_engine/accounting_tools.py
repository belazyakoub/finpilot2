"""Accounting helpers preserved from Stage 1: journal-entry validation and depreciation."""
from __future__ import annotations

from utils.data_validation import require_finite
from utils.error_handler import FinPilotError


def generate_journal_entry(description: str, lines: list) -> dict:
    try:
        debit = round(sum(require_finite(x.get("debit", 0) or 0, "Debit") for x in lines), 2)
        credit = round(sum(require_finite(x.get("credit", 0) or 0, "Credit") for x in lines), 2)
    except FinPilotError as exc:
        return {"error": exc.user_message}
    if debit != credit or debit <= 0:
        return {"error": f"Unbalanced entry: debit {debit:,.2f}, credit {credit:,.2f}."}
    return {"description": description, "lines": lines, "total": debit}


def calculate_depreciation(cost: float, salvage: float, life: float, method: str = "straight_line") -> dict:
    if method not in ("straight_line", "declining_balance"):
        return {"error": "Method must be straight_line or declining_balance."}
    if life < 1 or not 0 <= salvage <= cost:
        return {"error": "Need life >= 1 and 0 <= salvage <= cost."}
    book, rows = float(cost), []
    for year in range(1, int(life) + 1):
        straight = (book - salvage) / (life - year + 1)
        dep = straight
        if method == "declining_balance":  # double-declining balance, switching to straight line
            dep = min(max(book * 2 / life, straight), book - salvage)
        book -= dep
        rows.append({"year": year, "depreciation": round(dep, 2), "book_value": round(book, 2)})
    return {"method": method, "schedule": rows}
