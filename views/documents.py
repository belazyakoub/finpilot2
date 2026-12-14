import json
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

import config
from document_processing import validate_dataset
from financial_engine.models import ALL_FIELDS, BALANCE_FIELDS, CASHFLOW_FIELDS, FIELD_LABELS, FinancialDataset, INCOME_FIELDS, UNIT_LABELS
from storage.ingest import ingest
from ui import components as ui, state
from utils.data_validation import clean_currency_code, clean_text
from utils.error_handler import FinPilotError, log_exception, user_message

ss = st.session_state
ui.page_header("Document Upload", "Upload a statement, check what was extracted, then confirm it for analysis.")

with st.expander("How your document is handled", expanded=False):
    st.markdown(
        "- The file is read **in the memory of the server** running this app" +
        (" and a copy of the original **is stored unencrypted on its disk** (private install mode)." if config.KEEP_ORIGINALS
         else "; this app does **not** write your upload to disk.") + "\n"
        "- Scanned PDFs are read with OCR, which briefly writes page images to the server's temporary folder and removes them afterwards.\n"
        "- Extracted figures stay in your browser session" + (" and in the server database (private install mode)." if config.PERSISTENT else ".") +
        " Use *Settings > Delete my data* to remove them.\n"
        "- If you use the AI assistant, the **extracted figures, the document name and your questions** are sent to the AI provider. The file itself is never sent.\n"
        "- FinPilot does **not** encrypt data at rest and makes no guarantee beyond what is stated above.")

repo, ws = state.repo(), state.workspace_id()
file = st.file_uploader(f"PDF, Excel (.xlsx, .xls), CSV or Word table (max {config.MAX_MB:g} MB)",
                        ["pdf", "xlsx", "xls", "csv", "docx"], key="uploader")
if file is not None:
    data = file.getvalue()
    token = (file.name, len(data))
    if ss.get("_last_upload") != token:
        try:
            with st.spinner("Reading and extracting the document..."):
                outcome = ingest(repo, ws, file.name, data, config.MAX_BYTES, allow_ocr=config.OCR_ENABLED,
                                 store_dir=config.STORAGE if config.KEEP_ORIGINALS else None)
            ss["_last_upload"] = token
            ss["selected_doc"] = outcome.doc_id
            for key in ("editor_version",):
                ss[key] = ss.get(key, 0) + 1
        except FinPilotError as exc:
            ss["_last_upload"] = token
            st.error(user_message(exc))
        except Exception as exc:
            log_exception(exc, "upload")
            st.error("The file could not be processed. Please try another file.")

docs = repo.list("documents", ws)
if not docs:
    st.info("No document yet. You can also download the sample CSV below to see the expected layout.")
    sample = (config.ROOT / "data" / "samples" / "statements.csv")
    if sample.exists():
        st.download_button("Download sample statements.csv", sample.read_bytes(), "statements.csv", "text/csv")
    st.stop()

st.subheader("Your documents")
st.dataframe(pd.DataFrame(docs)[["filename", "filetype", "size", "status", "created"]], hide_index=True)
ids = [d["id"] for d in docs]
selected = ss.get("selected_doc") if ss.get("selected_doc") in ids else ids[0]
doc_id = st.selectbox("Inspect", ids, index=ids.index(selected), format_func=lambda i: next(d["filename"] for d in docs if d["id"] == i))
doc = next(d for d in docs if d["id"] == doc_id)
job = next((j for j in repo.list("extraction_jobs", ws) if j["document_id"] == doc_id), None)
st.caption(f"SHA-256: {doc['sha256']}" + (f" · read with: {job['method']}" if job and job.get("method") else ""))

if config.KEEP_ORIGINALS and doc.get("location") and Path(doc["location"]).exists():
    st.download_button("Download original", Path(doc["location"]).read_bytes(), doc["filename"])

if doc["status"] != "extracted":
    st.error("Extraction failed: " + (job["error"] if job else "unknown error"))
    st.caption("Tip: a CSV or Excel file with line items as rows and years as columns is the most reliable format.")
    st.stop()

row = next(r for r in repo.list("financial_statements", ws) if r["document_id"] == doc_id)
payload = json.loads(row["data"])
extracted = FinancialDataset.from_dict(payload["dataset"])

st.subheader("Verify the extracted figures")
ui.status_bar(extracted)
for w in extracted.warnings:
    st.warning(w)
if payload.get("unmatched"):
    with st.expander(f"{len(payload['unmatched'])} line(s) with numbers were not recognised and were skipped"):
        st.write("They were not guessed. If one matters, type its value in the matching row of the table below.")
        st.write(payload["unmatched"])

c1, c2, c3 = st.columns([2, 1, 1])
company = c1.text_input("Company name", value=extracted.company, max_chars=120, key=f"co_{doc_id}")
currency = c2.text_input("Currency", value=extracted.currency or "", max_chars=5, key=f"cur_{doc_id}",
                         help="For example DZD, EUR, USD. Used for labels only.")
unit_keys = list(UNIT_LABELS)
unit = c3.selectbox("Amounts are in", unit_keys, index=unit_keys.index(extracted.unit if extracted.unit in unit_keys else "unspecified"),
                    format_func=UNIT_LABELS.get, key=f"unit_{doc_id}")

with st.expander("Rename periods"):
    labels = [clean_text(st.text_input(f"Period '{p}'", value=p, max_chars=30, key=f"lab_{doc_id}_{p}"), 30) or p
              for p in extracted.labels]
if len(set(labels)) != len(labels):
    st.error("Period names must be different.")
    st.stop()

table = pd.DataFrame({new: [extracted.periods[old].get(f, np.nan) for f in ALL_FIELDS]
                      for old, new in zip(extracted.labels, labels)},
                     index=[FIELD_LABELS[f] for f in ALL_FIELDS])
st.caption("Blank = not found in the document (it is NOT treated as zero). You may correct a value or fill a blank. "
           "Costs are entered as positive amounts.")
edited = st.data_editor(table, key=f"editor_{doc_id}_{ss.get('editor_version', 0)}", height=640)

draft = extracted.copy()
draft.company, draft.currency, draft.unit = clean_text(company, 120), clean_currency_code(currency) or None, unit
rev = {FIELD_LABELS[f]: f for f in ALL_FIELDS}
new_periods, changed = {}, []
for old, new in zip(extracted.labels, labels):
    vals = {}
    for label, v in edited[new].items():
        if pd.notna(v) and np.isfinite(float(v)):
            vals[rev[label]] = float(v)
            if extracted.periods[old].get(rev[label]) != float(v):
                changed.append(f"{new}|{rev[label]}")
        elif rev[label] in extracted.periods[old]:
            changed.append(f"{new}|{rev[label]}")
    new_periods[new] = vals
draft.periods, draft.edited = new_periods, changed

issues = validate_dataset(draft)
for i in issues:
    {"error": st.error, "warning": st.warning, "info": st.info}[i.level](f"{i.period + ': ' if i.period else ''}{i.message}")
with st.expander("Where each figure was found"):
    st.dataframe(pd.DataFrame([{"Period": k.split("|")[0], "Line": FIELD_LABELS.get(k.split("|")[1]), "Found at": v}
                               for k, v in extracted.provenance.items()]), hide_index=True)

blocking = any(i.level == "error" for i in issues)
ok = st.checkbox("I compared these figures with the source document and they are correct.", key=f"ok_{doc_id}")
if st.button("Confirm figures for analysis", type="primary", disabled=blocking or not ok):
    draft.origin = "confirmed"
    state.set_dataset(draft)
    repo.add("analysis_runs", ws, kind=f"confirmed:{doc['filename']}")
    ss["flash"] = f"Figures confirmed ({len(changed)} edited by you). The analysis now uses them."
    st.switch_page("views/dashboard.py")
