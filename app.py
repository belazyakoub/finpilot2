"""FinPilot entry point: page configuration, theme and navigation."""
import streamlit as st

import config
from ui import components, state, styles
from utils.error_handler import configure_logging

st.set_page_config(page_title=f"{config.APP_NAME} - financial intelligence", page_icon=":material/monitoring:", layout="wide")
configure_logging()
styles.apply_theme()
components.brand()

PAGES = {
    "Main": [("dashboard", "Dashboard", "dashboard"), ("financial_analysis", "Financial Analysis", "monitoring"),
             ("ai_assistant", "AI Financial Assistant", "smart_toy"), ("financial_reports", "Financial Reports", "description"),
             ("documents", "Document Upload", "upload_file"), ("settings", "Settings", "settings")],
    "Tools": [("audit_center", "Audit Center", "fact_check"), ("accounting_tools", "Accounting Tools", "calculate")],
}
navigation = st.navigation({group: [st.Page(f"views/{f}.py", title=t, icon=f":material/{i}:", default=(f == "dashboard"))
                                    for f, t, i in items] for group, items in PAGES.items()})
ds = state.dataset()
st.sidebar.caption("Data: " + ("none loaded" if ds is None else ("DEMO (fictional)" if ds.is_demo else f"confirmed · {ds.source}")))
navigation.run()
