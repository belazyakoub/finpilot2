import streamlit as st

import config
from financial_engine.models import FinancialDataset
from ui import components as ui, state
from utils.error_handler import log_exception

ss = st.session_state
ui.page_header("Settings", "AI configuration, calculation options and data handling.")
s = state.settings()
ai = config.ai_settings()

st.subheader("Calculation options")
choice = st.radio("Basis for ROA, ROE and turnover ratios",
                  ["closing", "average"], index=["closing", "average"].index(s["basis"]),
                  format_func=lambda b: {"closing": "Closing balances (default)",
                                         "average": "Average of opening and closing balances"}[b],
                  help="Average needs the previous period. Where it is missing, closing balances are used and the ratio says so.")
if choice != s["basis"]:
    s["basis"] = choice
    st.rerun()

st.subheader("AI assistant")
st.write("Provider: Google Gemini (OpenAI-compatible endpoint)")
st.write("Model:", f"`{ai['model']}`")
st.write("API key:", "configured" if ai["api_key"] else "**missing**")
st.caption("The key itself is never displayed or logged.")
with st.expander("How to configure the API key"):
    st.markdown(
        "**Streamlit Community Cloud:** open your app, then *Settings > Secrets* and add:\n"
        "```toml\nGEMINI_API_KEY = \"your-api-key\"\n```\n"
        "**Local use:** create `.streamlit/secrets.toml` with the same line (copy `secrets.toml.example`), "
        "or set the environment variable `GEMINI_API_KEY`.\n\n"
        "Optional: `FINPILOT_MODEL` selects the model. Never commit keys to Git.")

st.subheader("Data handling")
st.markdown(
    f"- **Storage mode:** {'private install: data is saved in `' + str(config.STORAGE) + '` (not encrypted)' if config.PERSISTENT else 'session only: nothing is written to disk by FinPilot'}\n"
    f"- **Original files:** {'kept on disk (not encrypted)' if config.KEEP_ORIGINALS else 'not kept'}\n"
    f"- **Upload limit:** {config.MAX_MB:g} MB · **OCR:** {'enabled' if config.OCR_ENABLED else 'disabled'}\n"
    "- **AI provider:** figures, document name and questions are sent to the provider when you use AI features; "
    "check the provider's data terms for your plan.\n"
    "- **Encryption / deletion:** FinPilot does not encrypt data at rest. *Delete my data* clears this session"
    + (" and the stored database rows and files." if config.PERSISTENT else "; session data also disappears when the session ends."))
if st.button("Delete my data"):
    try:
        state.delete_all_user_data()
        st.success("Your session data was deleted.")
        st.rerun()
    except Exception as exc:
        log_exception(exc, "delete data")
        st.error("Some data could not be deleted. Please contact the administrator.")

st.subheader("About")
st.caption(f"{config.APP_NAME} {config.VERSION}")
