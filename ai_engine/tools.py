"""Tools the language model may call. Every number returned comes from the deterministic engine."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import pandas as pd

from financial_engine import analyze
from financial_engine.accounting_tools import calculate_depreciation, generate_journal_entry
from financial_engine.audit import CHECKLISTS, detect_anomalies, generate_audit_checklist
from financial_engine.engine import Analysis, statement_summary
from financial_engine.models import FinancialDataset, origin_label
from financial_engine.statements import check_period_compatibility, year_over_year


@dataclass
class AIContext:
    dataset: Optional[FinancialDataset] = None
    basis: str = "closing"
    transactions: Optional[pd.DataFrame] = None
    _analysis: Optional[Analysis] = field(default=None, repr=False)

    @property
    def ready(self) -> bool:
        return self.dataset is not None and self.dataset.is_confirmed and self.dataset.has_data()

    @property
    def analysis(self) -> Optional[Analysis]:
        if not self.ready:
            return None
        if self._analysis is None:
            self._analysis = analyze(self.dataset, self.basis)
        return self._analysis


S, N = {"type": "string"}, {"type": "number"}
LINES = {"type": "array", "items": {"type": "object", "properties": {"account": S, "debit": N, "credit": N}}}


def _schema(name, description, props=None, required=None):
    return {"type": "function", "function": {"name": name, "description": description, "parameters": {
        "type": "object", "properties": props or {}, "required": required if required is not None else list(props or {})}}}


SCHEMAS = [
    _schema("get_data_overview", "Periods, source document, currency, unit and which figures are available or missing."),
    _schema("calculate_financial_ratios", "All indicators for one period with formula, inputs, calculation and "
            "result. Optional category: profitability, liquidity, solvency, efficiency, cash_flow.",
            {"period": S, "category": S}, ["period"]),
    _schema("analyze_balance_sheet", "Balance sheet equation check, working capital, composition (% of assets).", {"period": S}),
    _schema("analyze_income_statement", "Gross/operating/net profit and cost structure (% of revenue).", {"period": S}),
    _schema("analyze_cash_flow", "Operating, investing, financing cash flows and consistency checks.", {"period": S}),
    _schema("compare_financial_periods", "Line-by-line change between two periods.", {"old": S, "new": S}),
    _schema("get_risk_indicators", "Rule-based risk indicators for a period, with evidence.", {"period": S}),
    _schema("generate_journal_entry", "Validate that a journal entry balances.", {"description": S, "lines": LINES}),
    _schema("calculate_depreciation", "method: straight_line or declining_balance.",
            {"cost": N, "salvage": N, "life": N, "method": S}),
    _schema("detect_anomalies", "Screen the uploaded audit transactions."),
    _schema("generate_audit_checklist", "area: " + ", ".join(CHECKLISTS), {"area": S}),
]
TOOL_NAMES = {s["function"]["name"] for s in SCHEMAS}
_FINANCIAL = {"get_data_overview", "calculate_financial_ratios", "analyze_balance_sheet",
              "analyze_income_statement", "analyze_cash_flow", "compare_financial_periods", "get_risk_indicators"}


def _source(ctx: AIContext, period: str = "") -> str:
    ds = ctx.dataset
    return f"{ds.source}" + (f", period {period}" if period else "") + f" ({origin_label(ds)})"


def run_tool(name: str, args: Dict[str, Any], ctx: AIContext) -> Dict[str, Any]:
    if name not in TOOL_NAMES:
        return {"error": "Unknown tool."}
    if name in _FINANCIAL and not ctx.ready:
        return {"error": "No confirmed financial data is available. Ask the user to upload a document and "
                         "confirm the extracted figures first."}
    ds = ctx.dataset

    def period_ok(p):
        return p if p in (ds.labels if ds else []) else None

    if name == "get_data_overview":
        return {"source": _source(ctx), "periods": ds.labels, "currency": ds.currency, "unit": ds.unit,
                "data_status": origin_label(ds), "figures_present": ds.fields_present(),
                "missing_by_period": {p: ds.missing_fields(p) for p in ds.labels},
                "extraction_warnings": ds.warnings, "ratio_basis": ctx.basis}
    if name in ("calculate_financial_ratios", "analyze_balance_sheet", "analyze_income_statement",
                "analyze_cash_flow", "get_risk_indicators"):
        p = period_ok(args.get("period"))
        if p is None:
            return {"error": f"Unknown period. Available periods: {ds.labels}"}
        if name == "calculate_financial_ratios":
            metrics = ctx.analysis.metrics[p]
            cat = args.get("category")
            if cat:
                metrics = [m for m in metrics if m.category == cat]
            return {"source": _source(ctx, p), "currency": ds.currency, "unit": ds.unit, "basis": ctx.basis,
                    "metrics": [m.to_dict() for m in metrics]}
        if name == "get_risk_indicators":
            return {"source": _source(ctx, p), "note": "Screening rules with stated thresholds; not verdicts.",
                    "indicators": [r.to_dict() for r in ctx.analysis.risks[p]]}
        summary = statement_summary(ds, p)
        key = {"analyze_balance_sheet": "balance_sheet", "analyze_income_statement": "income_statement",
               "analyze_cash_flow": "cash_flow"}[name]
        return {"source": _source(ctx, p), "currency": ds.currency, "unit": ds.unit, key: summary[key]}
    if name == "compare_financial_periods":
        old, new = period_ok(args.get("old")), period_ok(args.get("new"))
        if old is None or new is None:
            return {"error": f"Unknown period. Available periods: {ds.labels}"}
        return {"source": _source(ctx), "from": old, "to": new, "currency": ds.currency, "unit": ds.unit,
                "compatibility_warnings": check_period_compatibility(old, new),
                "changes": year_over_year(ds.values(old), ds.values(new))}
    if name == "generate_journal_entry":
        return generate_journal_entry(str(args.get("description", ""))[:200], args.get("lines") or [])
    if name == "calculate_depreciation":
        try:
            return calculate_depreciation(float(args["cost"]), float(args["salvage"]), float(args["life"]),
                                          str(args.get("method", "straight_line")))
        except (KeyError, TypeError, ValueError):
            return {"error": "cost, salvage and life must be numbers."}
    if name == "detect_anomalies":
        if ctx.transactions is None:
            return {"error": "Upload transactions in the Audit Center first."}
        return detect_anomalies(ctx.transactions)
    return generate_audit_checklist(str(args.get("area", "")))
