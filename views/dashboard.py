import streamlit as st

from financial_engine.engine import kpis
from financial_engine.models import ALL_FIELDS, FIELD_LABELS
from ui import charts, components as ui, state

ui.page_header("Dashboard", "A quick view of the company's financial situation, built only from confirmed figures.")
ds, a = state.dataset(), state.analysis()
if "flash" in st.session_state:
    st.success(st.session_state.pop("flash"))

if ds is None:
    ui.hero("Start by adding your financial statements",
            "Upload a PDF, Excel or CSV file, check the extracted figures, and FinPilot will build your dashboard. "
            "Nothing is shown until figures have been confirmed by you.")
    c1, c2 = st.columns(2)
    if c1.button("Upload a document", type="primary"):
        st.switch_page("views/documents.py")
    if c2.button("Explore with demonstration data"):
        state.load_demo()
        st.rerun()
    st.caption("Demonstration data belongs to a fictional company and is always labelled as such.")
    st.stop()

period = st.selectbox("Period", ds.labels[::-1], index=0) if len(ds.labels) > 1 else ds.labels[0]
ui.status_bar(ds, period)
if ds.is_demo:
    st.warning("You are viewing DEMONSTRATION data of a fictional company.")

cards = kpis(a, period)
if cards:
    ui.kpi_cards(cards, ds.currency)
else:
    st.info("No headline indicators can be calculated from the confirmed figures for this period.")

shown = {c["key"] for c in cards}
expected = {"revenue": ["revenue"], "total_expenses": ["cogs", "operating_expenses"], "net_income": ["net_income"],
            "net_margin": ["net_income", "revenue"], "current_assets": ["current_assets"],
            "current_liabilities": ["current_liabilities"], "working_capital": ["current_assets", "current_liabilities"],
            "current_ratio": ["current_assets", "current_liabilities"], "debt_ratio": ["total_liabilities", "total_assets"],
            "operating_cash_flow": ["operating_cash_flow"]}
hidden = {k: [FIELD_LABELS[f] for f in v if f not in ds.values(period)] for k, v in expected.items() if k not in shown}
if hidden:
    with st.expander(f"{len(hidden)} indicator(s) not shown: missing figures"):
        for k, miss in hidden.items():
            st.write(f"- **{k.replace('_', ' ').title()}**: needs {', '.join(miss) or 'more data'}")

st.subheader("Trends and comparisons")
if len(ds.labels) < 2:
    st.caption("Trend charts need at least two periods; only single-period comparisons are shown.")
figs = [charts.revenue_trend(a), charts.expense_trend(a), charts.profitability_evolution(a),
        charts.cash_flow_evolution(a), charts.performance_comparison(a)]
figs = [f for f in figs if f is not None]
for left, right in zip(st.columns(2), figs[:2]):
    left.plotly_chart(right)
cols = st.columns(2)
for col, fig in zip(cols, figs[2:4]):
    col.plotly_chart(fig)
if len(figs) > 4:
    st.plotly_chart(figs[4])
if not figs:
    st.info("There are no figures to chart yet.")

flags = a.risks.get(period, [])
if flags:
    st.subheader("Points to look at")
    st.caption("Rule-based screening indicators, not conclusions. See Financial Analysis for the evidence.")
    for f in flags[:5]:
        st.markdown(f"- **{f.title}**: {f.evidence}")
