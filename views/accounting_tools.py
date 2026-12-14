import pandas as pd
import plotly.express as px
import streamlit as st

from financial_engine.accounting_tools import calculate_depreciation, generate_journal_entry
from ui import components as ui
from ui.styles import OLIVE
from utils.helpers import to_safe_csv

ui.page_header("Accounting Tools", "Depreciation schedules and journal-entry validation.")
dep, journal = st.tabs(["Depreciation", "Journal entry"])
with dep:
    c1, c2, c3 = st.columns(3)
    cost = c1.number_input("Cost", 0.0, value=500000.0)
    salvage = c2.number_input("Salvage value", 0.0, value=0.0)
    life = c3.number_input("Useful life (years)", 1, 50, 5)
    method = st.selectbox("Method", ["straight_line", "declining_balance"])
    out = calculate_depreciation(cost, salvage, life, method)
    if "error" in out:
        st.error(out["error"])
    else:
        table = pd.DataFrame(out["schedule"])
        st.dataframe(table, hide_index=True)
        st.plotly_chart(px.line(table, x="year", y="book_value", color_discrete_sequence=[OLIVE], title="Book value"))
with journal:
    title = st.text_input("Description", "Equipment bought on credit", max_chars=200)
    lines = st.data_editor(pd.DataFrame({"account": ["Equipment", "Payables for fixed assets"],
                                         "debit": [500000.0, 0.0], "credit": [0.0, 500000.0]}), num_rows="dynamic")
    entry = generate_journal_entry(title, lines.fillna(0).to_dict("records"))
    if "error" in entry:
        st.error(entry["error"])
    else:
        st.success("The entry is balanced.")
        st.download_button("Download entry", to_safe_csv(lines), "entry.csv", "text/csv")
