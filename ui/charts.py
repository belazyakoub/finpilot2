"""Plotly figures for the dashboard and analysis pages. Missing values are gaps, never zeros."""
from __future__ import annotations

from typing import Dict, List, Optional

import plotly.graph_objects as go

from financial_engine.derived import derive
from financial_engine.engine import Analysis
from ui import styles


def _series(analysis: Analysis, key: str) -> List[Optional[float]]:
    ds = analysis.dataset
    return [derive(ds.values(p))[0].get(key) for p in ds.labels]


def _has(vals) -> bool:
    return any(v is not None for v in vals)


def _bar(title: str, labels: List[str], series: Dict[str, List[Optional[float]]], colors=None, money=True):
    series = {k: v for k, v in series.items() if _has(v)}
    if not series:
        return None
    fig = go.Figure()
    for i, (name, vals) in enumerate(series.items()):
        fig.add_bar(name=name, x=labels, y=vals, marker_color=(colors or styles.palette())[i % 5],
                    hovertemplate="%{x}<br>%{y:,.0f}<extra>" + name + "</extra>")
    fig.update_layout(title=title, barmode="group", height=340)
    return fig


def revenue_trend(a: Analysis):
    labels = a.dataset.labels
    fig = _bar("Revenue", labels, {"Revenue": _series(a, "revenue")})
    return fig


def expense_trend(a: Analysis):
    labels = a.dataset.labels
    c = styles.palette()
    return _bar("Expenses", labels, {"Cost of goods sold": _series(a, "cogs"),
                                     "Operating expenses": _series(a, "operating_expenses"),
                                     "Total expenses": _series(a, "total_expenses")}, [c[0], c[1], c[2]])


def profitability_evolution(a: Analysis):
    labels = a.dataset.labels
    if len(labels) < 2:
        return None
    fig = go.Figure()
    for i, (name, key) in enumerate((("Gross margin", "gross_margin"), ("Operating margin", "operating_margin"),
                                     ("Net margin", "net_margin"))):
        vals = [None if a.value(p, key) is None else a.value(p, key) * 100 for p in labels]
        if _has(vals):
            fig.add_scatter(x=labels, y=vals, mode="lines+markers", name=name, line=dict(width=3, color=styles.palette()[i]),
                            hovertemplate="%{x}<br>%{y:.1f}%<extra>" + name + "</extra>")
    if not fig.data:
        return None
    fig.update_layout(title="Profitability evolution (% of revenue)", height=340, yaxis=dict(ticksuffix="%", tickformat=".0f"))
    return fig


def cash_flow_evolution(a: Analysis):
    labels = a.dataset.labels
    series = {"Operating": _series(a, "operating_cash_flow"), "Investing": _series(a, "investing_cash_flow"),
              "Financing": _series(a, "financing_cash_flow"), "Net change in cash": _series(a, "net_change_in_cash")}
    if not any(_has(v) for v in series.values()):                      # fall back to the cash balance movement
        series = {"Net change in cash": [a.value(p, "net_change_in_cash") for p in labels]}
    c = styles.palette()
    return _bar("Cash flow", labels, series, [c[0], c[1], c[3], c[2]])


def performance_comparison(a: Analysis):
    labels = a.dataset.labels
    return _bar("Performance comparison", labels, {"Revenue": _series(a, "revenue"),
                                                    "Gross profit": _series(a, "gross_profit"),
                                                    "Operating income": _series(a, "operating_income"),
                                                    "Net income": _series(a, "net_income")}, [styles.palette()[i] for i in (0, 3, 1, 2)])


def composition_donut(values: Dict[str, float]):
    vals = {k: v for k, v in values.items() if v is not None and v > 0}
    if len(vals) < 2:
        return None
    fig = go.Figure(go.Pie(labels=list(vals), values=list(vals.values()), hole=0.65, sort=False,
                           marker=dict(colors=styles.palette())))
    fig.update_layout(title="Funding mix", height=340)
    return fig
