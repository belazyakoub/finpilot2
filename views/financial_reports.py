import streamlit as st

from ai_engine.analysis import report_commentary
from reports.pdf_generator import generate_pdf
from reports.report_builder import build_report
from ui import components as ui, state
from utils.data_validation import clean_text
from utils.error_handler import FinPilotError, log_exception, user_message

ss = st.session_state
ui.page_header("Financial Reports", "Generate a professional PDF report from your confirmed figures.")
ds, a = state.dataset(), state.analysis()
if ds is None:
    st.info("No confirmed figures yet. Upload and confirm a document first (or load the demonstration data).")
    if st.button("Go to Document Upload", type="primary"):
        st.switch_page("views/documents.py")
    st.stop()

ui.status_bar(ds)
assistant = state.assistant()
with st.form("report_form"):
    c1, c2 = st.columns(2)
    company = c1.text_input("Company name", value=ds.company, max_chars=120)
    prepared = c2.text_input("Prepared by (optional)", max_chars=120)
    use_ai = st.checkbox("Include AI-generated summary, observations and recommendations",
                         value=assistant.configured, disabled=not assistant.configured,
                         help="Sends the figures and calculation results to the AI provider. Numbers in the report always come from the calculation engine.")
    if not assistant.configured:
        st.caption("AI sections are unavailable because no API key is configured. The report will contain calculated content only.")
    go = st.form_submit_button("Generate PDF report", type="primary")

if go:
    try:
        ai, ai_warn = {}, []
        if use_ai:
            with st.spinner("Writing AI commentary..."):
                try:
                    ai, ai_warn = report_commentary(assistant, state.ai_context())
                except FinPilotError as exc:
                    st.warning(user_message(exc) + " The report was generated without AI sections.")
        with st.spinner("Building the PDF..."):
            content = build_report(ds, a, clean_text(company, 120), clean_text(prepared, 120), ai, ai_warn)
            pdf = generate_pdf(content)
        name = "FinPilot_report_" + "".join(c if c.isalnum() else "_" for c in (content.company or "company"))[:40] + ".pdf"
        ss.setdefault("reports_made", []).insert(0, {"name": name, "bytes": pdf, "ai": bool(ai), "company": content.company})
        state.repo().add("reports", state.workspace_id(), title=name, body="")
        st.success("Report ready.")
    except Exception as exc:
        log_exception(exc, "report generation")
        st.error("The report could not be generated. Please check the figures and try again.")

made = ss.get("reports_made", [])
if made:
    st.subheader("Reports generated in this session")
    for i, r in enumerate(made):
        c1, c2 = st.columns([4, 1])
        c1.write(f"**{r['company']}** · {'with AI sections' if r['ai'] else 'calculated content only'} · {len(r['bytes']) / 1024:.0f} KB")
        c2.download_button("Download", r["bytes"], r["name"], "application/pdf", key=f"dl_{i}")
    st.caption("Reports are kept in memory for this browser session only.")
