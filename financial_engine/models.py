"""Data model shared by document extraction, the calculation engine, the AI layer and reports.

Missing figures are ABSENT from a period's dict. They are never stored as 0.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Dict, List, Optional

# field -> display name
FIELD_LABELS: Dict[str, str] = {
    # balance sheet
    "cash": "Cash and equivalents",
    "receivables": "Trade receivables",
    "inventory": "Inventory",
    "current_assets": "Total current assets",
    "total_assets": "Total assets",
    "payables": "Trade payables",
    "current_liabilities": "Total current liabilities",
    "total_liabilities": "Total liabilities",
    "equity": "Total equity",
    "total_liabilities_and_equity": "Total liabilities and equity",
    "interest_bearing_debt": "Interest-bearing debt",
    # income statement
    "revenue": "Revenue",
    "cogs": "Cost of goods sold",
    "gross_profit": "Gross profit",
    "operating_expenses": "Operating expenses",
    "operating_income": "Operating income",
    "interest_expense": "Interest expense",
    "total_expenses": "Total expenses",
    "net_income": "Net income",
    # cash flow statement
    "operating_cash_flow": "Operating cash flow",
    "investing_cash_flow": "Investing cash flow",
    "financing_cash_flow": "Financing cash flow",
    "net_change_in_cash": "Net change in cash",
    "capex": "Capital expenditure",
}

BALANCE_FIELDS = ["cash", "receivables", "inventory", "current_assets", "total_assets", "payables",
                  "current_liabilities", "total_liabilities", "equity", "total_liabilities_and_equity",
                  "interest_bearing_debt"]
INCOME_FIELDS = ["revenue", "cogs", "gross_profit", "operating_expenses", "operating_income",
                 "interest_expense", "total_expenses", "net_income"]
CASHFLOW_FIELDS = ["operating_cash_flow", "investing_cash_flow", "financing_cash_flow",
                   "net_change_in_cash", "capex"]
ALL_FIELDS: List[str] = BALANCE_FIELDS + INCOME_FIELDS + CASHFLOW_FIELDS

# Costs are stored as positive magnitudes (a statement may print them in brackets).
COST_FIELDS = {"cogs", "operating_expenses", "interest_expense", "total_expenses", "capex"}

UNIT_LABELS = {"units": "units (as stated)", "thousands": "thousands", "millions": "millions",
               "unspecified": "not specified in document"}


@dataclass
class Metric:
    """One calculated indicator with everything needed to audit it."""
    key: str
    name: str
    category: str          # profitability | liquidity | solvency | efficiency | cash_flow
    unit: str              # percent | ratio | times | currency
    value: Optional[float]
    formula: str
    inputs: Dict[str, Optional[float]] = field(default_factory=dict)
    calculation: str = ""
    meaning: str = ""
    interpretation: str = ""
    status: str = "ok"     # ok | unavailable | undefined | not_meaningful
    notes: List[str] = field(default_factory=list)
    missing: List[str] = field(default_factory=list)
    period: str = ""

    @property
    def available(self) -> bool:
        return self.value is not None

    def to_dict(self) -> dict:
        return {
            "key": self.key, "name": self.name, "category": self.category, "unit": self.unit,
            "value": self.value, "formula": self.formula, "inputs": self.inputs,
            "calculation": self.calculation, "meaning": self.meaning,
            "interpretation": self.interpretation, "status": self.status,
            "notes": self.notes, "missing_inputs": self.missing, "period": self.period,
        }


@dataclass
class FinancialDataset:
    """A set of financial statements for one company, oldest period first."""
    periods: Dict[str, Dict[str, float]] = field(default_factory=dict)
    currency: Optional[str] = None
    unit: str = "unspecified"            # units | thousands | millions | unspecified
    source: str = "unknown"
    origin: str = "extracted"            # extracted | confirmed | demo
    company: str = ""
    warnings: List[str] = field(default_factory=list)
    provenance: Dict[str, str] = field(default_factory=dict)   # "period|field" -> where it was found
    edited: List[str] = field(default_factory=list)            # "period|field" changed by the user

    @property
    def labels(self) -> List[str]:
        return list(self.periods)

    def values(self, period: str) -> Dict[str, float]:
        return self.periods.get(period, {})

    def previous(self, period: str) -> Optional[Dict[str, float]]:
        labels = self.labels
        if period not in labels or labels.index(period) == 0:
            return None
        return self.periods[labels[labels.index(period) - 1]]

    def previous_label(self, period: str) -> Optional[str]:
        labels = self.labels
        if period not in labels or labels.index(period) == 0:
            return None
        return labels[labels.index(period) - 1]

    def has_data(self) -> bool:
        return any(self.periods.values())

    def fields_present(self) -> List[str]:
        present = {k for v in self.periods.values() for k in v}
        return [f for f in ALL_FIELDS if f in present]

    def missing_fields(self, period: str) -> List[str]:
        return [f for f in ALL_FIELDS if f not in self.periods.get(period, {})]

    @property
    def is_confirmed(self) -> bool:
        return self.origin in ("confirmed", "demo")

    @property
    def is_demo(self) -> bool:
        return self.origin == "demo"

    def copy(self) -> "FinancialDataset":
        return copy.deepcopy(self)

    def to_dict(self) -> dict:
        return {"periods": self.periods, "currency": self.currency, "unit": self.unit,
                "source": self.source, "origin": self.origin, "company": self.company,
                "warnings": self.warnings, "provenance": self.provenance, "edited": self.edited}

    @classmethod
    def from_dict(cls, data: dict) -> "FinancialDataset":
        return cls(periods={str(p): {k: float(v) for k, v in vals.items() if v is not None}
                            for p, vals in (data.get("periods") or {}).items()},
                   currency=data.get("currency"), unit=data.get("unit", "unspecified"),
                   source=data.get("source", "unknown"), origin=data.get("origin", "extracted"),
                   company=data.get("company", ""), warnings=list(data.get("warnings") or []),
                   provenance=dict(data.get("provenance") or {}), edited=list(data.get("edited") or []))


def origin_label(ds: FinancialDataset) -> str:
    return {"demo": "DEMONSTRATION DATA (fictional)",
            "confirmed": "User-confirmed figures",
            "extracted": "Extracted, NOT yet confirmed"}.get(ds.origin, ds.origin)
