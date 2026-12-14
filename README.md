# FinPilot 2.0

AI-assisted financial analysis for Streamlit. **Calculations are deterministic Python; the AI only explains them.**

## Quick start

```bash
pip install -r requirements.txt          # add requirements-dev.txt to run the tests
sudo apt install tesseract-ocr tesseract-ocr-fra    # optional: OCR for scanned PDFs
cp .streamlit/secrets.toml.example .streamlit/secrets.toml   # then put your key in it
streamlit run app.py
python -m pytest tests -q                # 175 tests
```

### API key and secrets
Never commit keys. Either:
- **Streamlit Community Cloud:** App > Settings > Secrets, add `GEMINI_API_KEY = "..."` (optional `FINPILOT_MODEL = "..."`).
- **Local:** `.streamlit/secrets.toml` (git-ignored) or the environment variable `GEMINI_API_KEY`.

Without a key everything except the AI features works (documents, ratios, dashboard, PDF reports).
The default model `gemini-3.8-flash` was kept from Stage 1 and is listed in Google's current docs.

### Deploy on Streamlit Community Cloud
1. Push this folder to GitHub (the `.gitignore` already excludes secrets and `storage/`).
2. Create the app with `app.py` as the entry point.
3. `requirements.txt` installs the Python packages; `packages.txt` installs Tesseract for OCR.
4. Paste the secrets as above.

### Optional environment variables
| Variable | Effect |
|---|---|
| `FINPILOT_MAX_MB` | Upload limit (default 10) |
| `FINPILOT_OCR=0` | Disable OCR |
| `FINPILOT_WORKSPACE` | **Private single-user installs only.** Persists data in SQLite under `FINPILOT_STORAGE` (unencrypted) |
| `FINPILOT_KEEP_ORIGINALS=1` | With the above, also keep original uploads on disk (unencrypted) |
| `FINPILOT_AI_TIMEOUT` | Seconds before an AI call times out (default 45) |
| `FINPILOT_DEBUG=1` | Write full tracebacks to the server log (contains document-derived text; off by default) |

## Architecture

```
app.py                  page config, theme, navigation (6 main sections + 2 tools)
config.py               settings; secrets from env / st.secrets only
views/                  one file per page (dashboard, financial_analysis, ai_assistant,
                        financial_reports, documents, settings, audit_center, accounting_tools)
ui/                     styles.py (design tokens, CSS), components.py, charts.py, state.py (session state)
document_processing/    validation -> readers (csv, excel/xls, docx, pdf+OCR) -> extraction -> dataset checks
                        numbers.py (locale-aware parsing), labels.py (EN/FR-SCF dictionary), periods.py
financial_engine/       models, common (safe maths + Metric factory), profitability, liquidity, solvency,
                        efficiency, statements (balance/income/cash flow, vertical, horizontal, YoY),
                        risks, engine (orchestration + KPIs), accounting_tools, audit.   NO AI imports.
ai_engine/              prompts (grounding rules), tools (call the engine), assistant (tool loop,
                        timeouts, safe errors), grounding (numeric traceability check), analysis
reports/                report_builder (content), pdf_generator (ReportLab)
storage/                repository (SQLite, in-memory by default), ingest, demo data
utils/                  error_handler (safe messages, secret redaction), data_validation, helpers
tests/                  175 automated tests
```

**Data lifecycle (four clearly separated states).** Extracted (draft, never analysed) -> User-confirmed (after
you compare the table with the source and tick the box) -> Calculated (engine; formula, inputs, calculation,
result, meaning) -> AI-generated (always labelled, never changes a number).

## Visual design (redesign pass)
Presentation-only changes: `ui/styles.py`, `ui/charts.py` (colours), `ui/components.py` (card markup),
`assets/logo.svg`, `.streamlit/config.toml`, and the colour constants of `reports/pdf_generator.py`.
No view, calculation, document, AI, storage or test file was modified.
- Palette: olive `#556B2F / #71864A / #A3B18A`, light blue `#EAF2F8 / #D6E5F2 / #7CA6C9`, dark blue `#142B45 / #1F4568 / #376B91`.
- Light and dark appearances follow Streamlit's own **System / Light / Dark** menu (no extra switch). Page and text
  colours come from `[theme.light]` / `[theme.dark]` in `config.toml`; custom surfaces are translucent brand tints
  plus `color-mix()`, so they follow a live theme change with no rerun and no JavaScript.
- The sidebar is deep navy in both appearances; the selected page uses olive.
- Chart series use mid-tones that stay readable on both the off-white and the deep-navy page.

## Implemented features
- Dashboard: the 10 requested KPIs, shown only when their inputs exist; 5 interactive charts; reasons for hidden KPIs.
- 17 ratios (profitability, liquidity, solvency, efficiency) plus cash-flow indicators, each with formula, inputs, calculation, result, meaning and a neutral reading; closing or average-balance basis (Settings).
- Balance-sheet equation check, sub-total consistency, vertical analysis, horizontal analysis, year-over-year with period-compatibility warnings, rule-based risk indicators with evidence.
- Upload of PDF, .xlsx, .xls, CSV and Word tables: type/size/signature/zip-bomb validation, OCR for scanned PDFs, period/currency/unit detection, user verification table with editable cells, provenance per figure.
- AI assistant (assistant and tutor modes) that must call tools for figures, cites sources, and shows a warning when a figure in its answer cannot be traced to the engine.
- PDF report: cover, 10 sections, wrapped tables, native charts, FinPilot branding, "Page x of y".
- Audit Center and Accounting Tools preserved from Stage 1.

## Known limitations
- Tables (`st.dataframe`, `st.data_editor`) are drawn on a canvas by Streamlit, so alternating row colours cannot be
  styled with CSS; they take their header/background colours from the theme config instead.
- The design uses CSS `color-mix()` and `:has()` (Chrome/Edge 111+, Firefox 121+, Safari 16.4+). Older browsers fall back to plain Streamlit styling.
- **Live AI calls were not tested** (no API key or network in the build environment). The tool loop, grounding and error handling are tested with a scripted fake client. Test once with your key.
- OCR was tested on clean synthetic scans only. Photographed or low-quality scans can misread digits; the UI warns and requires verification. Large scans may exceed the 10 MB limit.
- Statement layouts vary. Label matching is exact (EN and French/SCF vocabulary); unknown labels are listed as "not recognised" for manual entry rather than guessed. Arabic-language statements are not supported, and the PDF font (Helvetica) cannot print Arabic text (it prints "?").
- One document per analysis (sheets of one workbook are merged). Multi-document merging is not implemented.
- Amounts are kept in the document's own unit; FinPilot labels the unit but does not rescale.
- Receivables turnover uses total revenue and payables turnover uses COGS (credit sales/purchases are rarely reported).
- Security: no user accounts, no encryption at rest, no rate limiting. A public deployment is suitable for non-sensitive data only.
- The grounding check is a heuristic (it flags, it does not prove). Results of derived calculations done by the model itself are flagged by design.
- The UI was checked in desktop Chromium; mobile layouts were not tested on devices.
