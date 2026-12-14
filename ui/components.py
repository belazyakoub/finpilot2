"""Reusable HTML components. All dynamic text is escaped."""
from __future__ import annotations

from html import escape
from typing import Iterable, List, Optional

import streamlit as st

from financial_engine.models import FinancialDataset, origin_label
from utils.helpers import fmt_pct, format_by_unit

ICONS = {
    "wallet": '<rect x="3" y="6" width="18" height="14" rx="2"/><path d="M3 10h18M16 15h2M6 6l10-3v3"/>',
    "trend": '<path d="m22 7-8.5 8.5-5-5L2 17"/><path d="M16 7h6v6"/>',
    "scale": '<path d="M12 3v18M7 21h10M3 7h18M6 7l-3 7h6zM18 7l-3 7h6z"/>',
    "chart": '<path d="M3 3v18h18"/><path d="m19 9-5 5-4-4-3 3"/>',
    "percent": '<path d="M19 5 5 19"/><circle cx="6.5" cy="6.5" r="2.5"/><circle cx="17.5" cy="17.5" r="2.5"/>',
    "shield": '<path d="M20 13c0 5-3.5 7.5-8 9-4.5-1.5-8-4-8-9V5l8-3 8 3z"/><path d="m9 12 2 2 4-4"/>',
    "cash": '<rect x="2" y="6" width="20" height="12" rx="2"/><circle cx="12" cy="12" r="2.5"/>',
    "upload": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m17 8-5-5-5 5M12 3v12"/>',
    "logo": '<path d="M4 17 10 11l4 4 6-8"/><path d="M15 7h5v5"/>',
}
KPI_ICONS = {"revenue": "trend", "total_expenses": "wallet", "net_income": "chart", "net_margin": "percent",
             "current_assets": "wallet", "current_liabilities": "scale", "working_capital": "scale",
             "current_ratio": "shield", "debt_ratio": "scale", "operating_cash_flow": "cash",
             "net_change_in_cash": "cash"}


def svg(name: str, color: str = "currentColor", size: int = 20) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="{size}" height="{size}" fill="none" '
            f'stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
            f'{ICONS[name]}</svg>')


def brand() -> None:
    """Logo at the top of the sidebar (above the navigation)."""
    import config
    st.logo(str(config.ROOT / "assets" / "logo.svg"), size="large")


def page_header(title: str, subtitle: str = "") -> None:
    st.title(title)
    if subtitle:
        st.markdown(f'<p class="fp-sub">{escape(subtitle)}</p>', unsafe_allow_html=True)


def badge(text: str, kind: str) -> str:
    return f'<span class="fp-badge fp-b-{kind}">{escape(text)}</span>'


def status_bar(ds: Optional[FinancialDataset], period: str = "") -> None:
    if ds is None:
        return
    kind = {"demo": "demo", "confirmed": "confirmed", "extracted": "extracted"}[ds.origin]
    parts = [badge(origin_label(ds), kind), badge("Calculated indicators", "calculated"),
             f"<span>Source: {escape(ds.source)}</span>",
             f"<span>· Currency: {escape(ds.currency or 'not specified')} · Unit: {escape(ds.unit)}</span>"]
    if period:
        parts.append(f"<span>· Period: {escape(period)}</span>")
    st.markdown(f'<div class="fp-statusbar">{"".join(parts)}</div>', unsafe_allow_html=True)


def kpi_cards(cards: List[dict], currency: Optional[str]) -> None:
    html = []
    for i, k in enumerate(cards):
        value = format_by_unit(k["value"], k["unit"], currency)
        number, _, suffix = value.rpartition(" ")
        value_html = (f'{escape(number)} <span class="fp-unit">{escape(suffix)}</span>'
                      if number and suffix.isalpha() else escape(value))
        delta = ""
        prev = k.get("previous")
        if prev is not None:
            if k["unit"] == "currency" and prev != 0:
                ch = (k["value"] - prev) / abs(prev)
                delta = f"{'▲' if ch >= 0 else '▼'} {fmt_pct(abs(ch))} vs previous period"
            else:
                delta = f"Previous: {format_by_unit(prev, k['unit'], currency)}"
        olive = " olive" if i % 2 else ""
        html.append(f'<div class="fp-card{olive}" title="{escape(k["formula"])}"><span class="fp-icon">'
                    f'{svg(KPI_ICONS.get(k["key"], "chart"))}</span><div class="fp-label">{escape(k["label"])}</div>'
                    f'<div class="fp-value">{value_html}</div><div class="fp-delta">{escape(delta)}</div></div>')
    st.markdown(f'<div class="fp-grid">{"".join(html)}</div>', unsafe_allow_html=True)


def hero(title: str, text: str) -> None:
    st.markdown(f'<div class="fp-hero"><h2>{escape(title)}</h2><div class="fp-sub" style="margin:0">{escape(text)}</div></div>',
                unsafe_allow_html=True)


def ai_block(text: str, sources: Iterable[str] = (), warnings: Iterable[str] = ()) -> None:
    """AI-generated text is always visibly labelled and separated from calculated figures."""
    with st.container(border=True):
        st.markdown(badge("AI-generated interpretation", "ai"), unsafe_allow_html=True)
        st.markdown(text)
        sources = list(sources)
        if sources:
            st.caption("Evidence used: " + " · ".join(sources))
    for w in warnings:
        st.warning(w)
