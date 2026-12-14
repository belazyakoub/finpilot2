import pandas as pd
import streamlit as st

import config
from document_processing.csv_reader import read_csv
from document_processing.excel_reader import read_excel
from financial_engine.audit import CHECKLISTS, detect_anomalies
from ui import components as ui, state
from utils.error_handler import FinPilotError, log_exception, user_message
from utils.helpers import to_safe_csv
from document_processing import validate_upload

ss = st.session_state
ui.page_header("Audit Center", "Screen transactions for indicators worth investigating, and work through checklists.")
f = st.file_uploader("Transactions (date, description, amount, party, approved_by)", ["csv", "xlsx", "xls"], key="tx_upload")
if f is not None:
    data = f.getvalue()
    if ss.get("_tx_token") != (f.name, len(data)):
        try:
            ext = validate_upload(f.name, data, config.MAX_BYTES)
            grid = (read_csv(data, f.name) if ext == "csv" else read_excel(data, ext)).grids[0].rows
            header = [str(c).strip() for c in grid[0]]
            ss["transactions"] = pd.DataFrame(grid[1:], columns=header)
            ss["_tx_token"] = (f.name, len(data))
        except FinPilotError as exc:
            st.error(user_message(exc))
        except Exception as exc:
            log_exception(exc, "transactions upload")
            st.error("Could not read the file.")
if st.button("Try with sample transactions"):
    ss["transactions"] = pd.read_csv(config.ROOT / "data" / "samples" / "transactions.csv")
if ss.get("transactions") is not None:
    result = detect_anomalies(ss["transactions"])
    if "error" in result:
        st.error(result["error"])
    else:
        st.info(result["note"] + " Friday and Saturday are treated as the weekend.")
        if result["unreadable_rows"]:
            st.warning(f"{result['unreadable_rows']} rows have an unreadable date or amount and were not screened.")
        flags = pd.DataFrame(result["flags"])
        st.dataframe(flags, hide_index=True)
        if not flags.empty:
            st.download_button("Download findings", to_safe_csv(flags), "findings.csv", "text/csv")
area = st.selectbox("Audit checklist", list(CHECKLISTS))
for step in CHECKLISTS[area]:
    st.checkbox(step, key=area + step)
