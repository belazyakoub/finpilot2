import pandas as pd
import streamlit as st

from financial_engine.engine import CATEGORIES, statement_summary
from financial_engine.models import FIELD_LABELS
from financial_engine.statements import check_period_compatibility, horizontal_analysis, year_over_year
from ui import charts, components as ui, state
from utils.helpers import fmt_number, fmt_pct, format_by_unit, to_safe_csv

ui.page_header("Financial Analysis", "Every indicator shows its formula, inputs, calculation, result and meaning.")
ds, a = state.dataset(), state.analysis()
if ds is None:
    st.info("No confirmed figures yet. Upload and confirm a document, or load the demonstration data.")
    c1, c2 = st.columns(2)
    if c1.button("Go to Document Upload", type="primary"):
        st.switch_page("views/documents.py")
    if c2.button("Load demonstration data"):
        state.load_demo()
        st.rerun()
    st.stop()

ui.status_bar(ds)
if ds.is_demo:
    st.warning("DEMONSTRATION data of a fictional company.")
period = st.selectbox("Period", ds.labels[::-1])
basis = state.settings()["basis"]
st.caption(f"Ratios use {'the average of opening and closing balances' if basis == 'average' else 'closing balances'} "
           "(change in Settings). Missing inputs make an indicator 'not calculated'; they are never treated as zero.")

tab_ratios, tab_stmt, tab_compare, tab_trend, tab_risk = st.tabs(
    ["Ratios", "Statements", "Compare periods", "Trends", "Risk indicators"])

with tab_ratios:
    for cat, title in CATEGORIES:
        metrics = a.by_category(period, cat)
        if not metrics:
            continue
        st.subheader(title)
        summary = pd.DataFrame({"Indicator": [m.name for m in metrics],
                                **{p: [format_by_unit(a.value(p, m.key), m.unit, ds.currency) if a.value(p, m.key) is not None else "n/a"
                                       for m in metrics] for p in ds.labels}})
        st.dataframe(summary, hide_index=True)
        for m in metrics:
            with st.expander(f"{m.name}: {format_by_unit(m.value, m.unit, ds.currency) if m.available else 'not calculated'}"):
                st.markdown(ui.badge("Calculated", "calculated"), unsafe_allow_html=True)
                st.markdown(f"**Formula** — {m.formula}")
                st.markdown("**Inputs** — " + "; ".join(f"{k}: {fmt_number(v, 2)}" for k, v in m.inputs.items()))
                st.markdown(f"**Calculation** — {m.calculation}")
                st.markdown(f"**What it measures** — {m.meaning}")
                if m.interpretation:
                    st.markdown(f"**Reading** — {m.interpretation}")
                for n in m.notes:
                    st.caption("Note: " + n)

with tab_stmt:
    s = statement_summary(ds, period)
    bs, inc, cf = s["balance_sheet"], s["income_statement"], s["cash_flow"]
    st.subheader("Balance sheet")
    ident = bs["identity"]
    {"balanced": st.success, "unbalanced": st.error, "unavailable": st.info}[ident["status"]](ident["message"])
    for issue in bs["issues"]:
        st.warning(issue)
    if bs["composition"]:
        st.dataframe(pd.DataFrame([{"Line": r["label"], "Amount": fmt_number(r["amount"]), "% of total assets": fmt_pct(r["percent_of_base"])}
                                   for r in bs["composition"]]), hide_index=True)
    fig = charts.composition_donut({"Liabilities": ds.values(period).get("total_liabilities"), "Equity": ds.values(period).get("equity")})
    if fig:
        st.plotly_chart(fig)
    st.subheader("Income statement")
    if inc["structure"]:
        st.dataframe(pd.DataFrame([{"Line": r["label"] + (" (derived)" if r["derived"] else ""), "Amount": fmt_number(r["amount"]),
                                    "% of revenue": fmt_pct(r["percent_of_base"])} for r in inc["structure"]]), hide_index=True)
    else:
        st.info("No income statement figures for this period.")
    for note in inc["derived"].values():
        st.caption(note)
    st.subheader("Cash flow")
    if any(cf[k] is not None for k in ("operating", "investing", "financing", "net_change_reported", "change_in_cash_balance")) or "change_in_cash_balance" in cf:
        st.dataframe(pd.DataFrame([{"Item": k, "Amount": fmt_number(v)} for k, v in (
            ("Operating activities", cf["operating"]), ("Investing activities", cf["investing"]),
            ("Financing activities", cf["financing"]), ("Net change in cash (reported)", cf["net_change_reported"]),
            ("Free cash flow", cf["free_cash_flow"]), ("Change in cash balance", cf.get("change_in_cash_balance")))]),
            hide_index=True)
        for issue in cf["issues"]:
            st.warning(issue)
    else:
        st.info("No cash flow statement figures were provided.")

with tab_compare:
    if len(ds.labels) < 2:
        st.info("At least two periods are needed to compare.")
    else:
        c1, c2 = st.columns(2)
        old = c1.selectbox("From", ds.labels, index=len(ds.labels) - 2)
        new = c2.selectbox("To", ds.labels, index=len(ds.labels) - 1)
        for w in check_period_compatibility(old, new):
            st.warning(w)
        rows = year_over_year(ds.values(old), ds.values(new))
        frame = pd.DataFrame([{"Line": r["label"], old: r["old"], new: r["new"], "Change": r["change"],
                               "Change %": None if r["change_pct"] is None else round(r["change_pct"] * 100, 1),
                               "Unusual (>=30%)": "yes" if r["unusual"] else "", "Note": r["notes"]} for r in rows])
        st.dataframe(frame, hide_index=True)
        st.download_button("Download comparison (CSV)", to_safe_csv(frame), "comparison.csv", "text/csv")

with tab_trend:
    if len(ds.labels) < 2:
        st.info("At least two periods are needed for horizontal analysis.")
    else:
        st.caption(f"Each line compared with the first period ({ds.labels[0]}) and with the previous period.")
        rows = []
        for r in horizontal_analysis(ds.periods):
            row = {"Line": r["label"]}
            for p in ds.labels:
                row[p] = r["values"][p]
            for p in ds.labels[1:]:
                row[f"{p} vs {ds.labels[0]}"] = None if r["vs_base_pct"][p] is None else round(r["vs_base_pct"][p] * 100, 1)
            rows.append(row)
        st.dataframe(pd.DataFrame(rows), hide_index=True)
        st.caption("Percentages are in %. 'None' means the change cannot be calculated (missing figure or zero base).")

with tab_risk:
    flags = a.risks.get(period, [])
    st.caption("Screening rules with stated thresholds. They indicate where to investigate; they are not verdicts.")
    if not flags:
        st.success("No screening rule was triggered for this period with the data available.")
    for f in flags:
        label = {"attention": "Attention", "watch": "Watch", "data_quality": "Data quality"}[f.severity]
        with st.container(border=True):
            st.markdown(f"**{f.title}** · {label}")
            st.write(f.evidence)
            st.caption("What to check: " + f.what_to_check)
