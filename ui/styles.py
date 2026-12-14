"""FinPilot visual identity: olive green, light blue and dark blue, in a light and a dark appearance.

Presentation only. The appearance is the one chosen in Streamlit's own menu (System / Light / Dark); no switch
is added here. Page and text colours come from the per-theme sections of .streamlit/config.toml, which Streamlit
switches live. Every custom surface below is built from translucent brand tints and from `color-mix()` against
the inherited text colour, so it follows a live theme change with no server round-trip and no JavaScript.
"""
from __future__ import annotations

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

# ---- brand palette (fixed values from the design brief) ----------------------------------------------
OLIVE_DEEP, OLIVE_MID, OLIVE_SOFT = "#556B2F", "#71864A", "#A3B18A"
BLUE_PALE, BLUE_SOFT, BLUE_MID = "#EAF2F8", "#D6E5F2", "#7CA6C9"
NAVY_DEEP, NAVY_PRO, NAVY_STEEL = "#142B45", "#1F4568", "#376B91"
WHITE, OFFWHITE, GREY_LIGHT, TEXT_DARK, TEXT_MUTED = "#FFFFFF", "#F7F9FC", "#E5EAF0", "#263445", "#697586"

# Names used elsewhere in the app.
PRIMARY, PRIMARY_STRONG, PRIMARY_TINT = NAVY_STEEL, NAVY_PRO, BLUE_PALE
OLIVE, OLIVE_TINT = OLIVE_MID, "#EEF2E6"
NAVY, MUTED, BG_ALT, LINE = NAVY_DEEP, TEXT_MUTED, BLUE_PALE, GREY_LIGHT

# Chart series: mid-tones chosen to keep >= 3:1 contrast on BOTH the off-white and the deep-navy page.
CHART_COLORS = ["#5C8DB8", OLIVE_MID, "#8A9BAE", OLIVE_SOFT, BLUE_MID]


def palette() -> list:
    return CHART_COLORS


CSS = """
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

:root {
  --fp-blue: 124,166,201;      /* light-blue tint base  (#7CA6C9) */
  --fp-olive: 113,134,74;      /* olive tint base       (#71864A) */
  --fp-tint: rgba(var(--fp-blue), .10);
  --fp-tint-strong: rgba(var(--fp-blue), .18);
  --fp-border: rgba(var(--fp-blue), .38);
  --fp-hairline: color-mix(in srgb, currentColor 13%, transparent);
  --fp-muted: color-mix(in srgb, currentColor 66%, transparent);
  --fp-olive-text: color-mix(in srgb, #71864A 72%, currentColor 28%);
  --fp-blue-text: color-mix(in srgb, #376B91 62%, currentColor 38%);
  --fp-shadow: 0 1px 2px rgba(10,25,45,.07), 0 8px 24px rgba(10,25,45,.08);
}

/* Typography (icon fonts are deliberately NOT overridden) */
.stApp, .stApp p, .stApp label, .stApp input, .stApp textarea, .stApp li, .stApp td, .stApp th,
.stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp [data-testid="stMarkdownContainer"],
.stApp [data-testid="stSidebarNav"] a span:not([data-testid="stIconMaterial"]) {
  font-family: 'Inter', system-ui, -apple-system, 'Segoe UI', sans-serif; }
[data-testid="stIconMaterial"], .material-symbols-rounded, .material-icons {
  font-family: "Material Symbols Rounded", "Material Icons" !important; }
.block-container { max-width: 1200px; padding: 2.4rem 2.2rem 5rem; }
h1 { font-weight: 700 !important; letter-spacing: -0.025em; font-size: 2rem !important; }
h2, h3 { font-weight: 600 !important; letter-spacing: -0.012em; }
h3 { font-size: 1.15rem !important; }
[data-testid="stCaptionContainer"], .stApp small { color: var(--fp-muted) !important; opacity: 1 !important; }
hr { border-color: var(--fp-hairline) !important; }

/* ---------- Sidebar: deep-blue primary navigation in both appearances ---------- */
[data-testid="stSidebar"] { background: #142B45 !important; border-right: 1px solid #1F4568; }
[data-testid="stSidebar"] * { color: #D6E5F2; }
[data-testid="stSidebarHeader"] { padding-bottom: .4rem; }
[data-testid="stSidebar"] [data-testid="stNavSectionHeader"] p {
  font-size: .68rem; font-weight: 600; letter-spacing: .09em; text-transform: uppercase; color: #8FA9C2 !important; }
[data-testid="stSidebar"] [data-testid="stSidebarNavLink"] {
  border-radius: 10px; margin: 2px 0; padding: .45rem .7rem; border-left: 3px solid transparent; transition: background .15s ease; }
[data-testid="stSidebar"] [data-testid="stSidebarNavLink"]:hover { background: rgba(214,229,242,.09); }
[data-testid="stSidebar"] [data-testid="stSidebarNavLink"][aria-current="page"] { background: rgba(163,177,138,.20); border-left-color: #A3B18A; }
[data-testid="stSidebar"] [data-testid="stSidebarNavLink"][aria-current="page"] span { color: #FFFFFF !important; font-weight: 600; }
[data-testid="stSidebar"] [data-testid="stSidebarNavLink"][aria-current="page"] [data-testid="stIconMaterial"] { color: #A3B18A !important; }
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] { color: #8FA9C2 !important; }
[data-testid="stSidebar"] hr { border-color: #1F4568 !important; }

/* ---------- Buttons (primary colour comes from the theme config, so it switches live) ---------- */
.stButton > button, .stDownloadButton > button, [data-testid="stFormSubmitButton"] > button {
  border-radius: 10px; font-weight: 600; letter-spacing: .005em; padding: .5rem 1rem;
  border: 1px solid var(--fp-border); box-shadow: 0 1px 2px rgba(10,25,45,.06); transition: border-color .15s, box-shadow .15s, background .15s; }
.stButton > button:not([kind="primary"]):hover, .stDownloadButton > button:not([kind="primary"]):hover { border-color: #5C8DB8; background: var(--fp-tint); }
.stButton > button[kind="primary"], .stDownloadButton > button[kind="primary"], [data-testid="stFormSubmitButton"] > button[kind="primary"] {
  box-shadow: 0 2px 8px rgba(10,25,45,.22); border-color: transparent; }
.stButton > button:disabled, .stDownloadButton > button:disabled { opacity: .5; box-shadow: none; }
.stApp button:focus-visible, .stApp [role="tab"]:focus-visible, .stApp a:focus-visible { outline: 3px solid #71864A; outline-offset: 2px; }

/* ---------- Inputs ---------- */
[data-baseweb="input"], [data-baseweb="select"] > div, [data-baseweb="textarea"] { border-radius: 10px !important; border-color: var(--fp-border) !important; }
[data-baseweb="input"]:focus-within, [data-baseweb="select"] > div:focus-within, [data-baseweb="textarea"]:focus-within {
  border-color: #5C8DB8 !important; box-shadow: 0 0 0 2px rgba(92,141,184,.30) !important; }
[data-testid="stWidgetLabel"] p { font-weight: 500; font-size: .86rem; }

/* ---------- Tabs / expanders / containers ---------- */
[data-baseweb="tab-list"] { gap: 6px; border-bottom: 1px solid var(--fp-hairline); }
[data-baseweb="tab"] { font-weight: 500; padding: .55rem .9rem; border-radius: 8px 8px 0 0; }
[data-baseweb="tab"][aria-selected="true"] { font-weight: 600; }
[data-baseweb="tab-highlight"] { background: #71864A !important; height: 3px !important; border-radius: 3px; }
[data-testid="stExpander"] { border: 1px solid var(--fp-border) !important; border-radius: 12px !important; background: var(--fp-tint); overflow: hidden; }
[data-testid="stExpander"] summary { font-weight: 600; }
[data-testid="stExpander"] summary:hover { background: var(--fp-tint-strong); }
[data-testid="stExpander"] [data-testid="stMarkdownContainer"] p > strong:first-child {
  font-size: .68rem; letter-spacing: .08em; text-transform: uppercase; color: var(--fp-olive-text); margin-right: .4rem; }
[data-testid="stVerticalBlockBorderWrapper"] { border-radius: 12px; }
[data-testid="stAlert"] { border-radius: 12px; }

/* ---------- Data containers ---------- */
[data-testid="stDataFrame"], [data-testid="stDataEditor"] { border: 1px solid var(--fp-border); border-radius: 12px; overflow: hidden; box-shadow: var(--fp-shadow); }
[data-testid="stPlotlyChart"] { border: 1px solid var(--fp-border); border-radius: 14px; overflow: hidden; background: var(--fp-tint); box-shadow: var(--fp-shadow); padding: 4px 4px 0; }
[data-testid="stPlotlyChart"] svg.main-svg { background: transparent !important; }

/* ---------- Upload ---------- */
[data-testid="stFileUploader"] section { background: var(--fp-tint-strong); border: 1.5px dashed rgba(var(--fp-blue), .85);
  border-radius: 16px; padding: 1.1rem; transition: border-color .15s, background .15s; }
[data-testid="stFileUploader"] section:hover { border-color: #71864A; background: rgba(var(--fp-blue), .26); }
[data-testid="stFileUploaderFile"] { border: 1px solid var(--fp-border); border-radius: 12px; padding: .35rem .6rem; }

/* ---------- Chat ---------- */
[data-testid="stChatMessage"] { background: var(--fp-tint); border: 1px solid var(--fp-border); border-radius: 14px;
  padding: 1rem 1.1rem; margin-bottom: .7rem; box-shadow: var(--fp-shadow); gap: .9rem; }
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) { background: var(--fp-tint-strong); margin-left: auto; max-width: 88%; }
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarAssistant"]) { border-left: 4px solid #71864A; max-width: 94%; }
[data-testid="stChatMessageAvatarUser"] { background: #376B91 !important; color: #FFFFFF !important; }
[data-testid="stChatMessageAvatarAssistant"] { background: #556B2F !important; color: #FFFFFF !important; }
[data-testid="stChatInput"] { border-radius: 14px; }

/* ---------- Custom components ---------- */
.fp-sub { color: var(--fp-muted); margin: -.5rem 0 1.4rem; line-height: 1.6; font-size: .98rem; max-width: 80ch; }
.fp-statusbar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin: .2rem 0 1rem; font-size: .8rem; color: var(--fp-muted); }
.fp-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(215px, 1fr)); gap: 16px; margin: 10px 0 22px; }
.fp-card { position: relative; background: var(--fp-tint); border: 1px solid var(--fp-border); border-radius: 16px;
  padding: 1.05rem 1.2rem 1rem; box-shadow: var(--fp-shadow); overflow: hidden; transition: transform .15s ease; }
.fp-card::before { content: ""; position: absolute; inset: 0 0 auto 0; height: 3px; background: linear-gradient(90deg, #376B91, #7CA6C9); }
.fp-card.olive::before { background: linear-gradient(90deg, #556B2F, #A3B18A); }
.fp-card:hover { transform: translateY(-2px); }
.fp-card .fp-icon { display: inline-flex; padding: 8px; border-radius: 10px; background: rgba(var(--fp-blue), .22); color: var(--fp-blue-text); margin-bottom: .7rem; }
.fp-card.olive .fp-icon { background: rgba(var(--fp-olive), .22); color: var(--fp-olive-text); }
.fp-label { font-size: .72rem; color: var(--fp-muted); font-weight: 600; letter-spacing: .06em; text-transform: uppercase; }
.fp-unit { font-size: .55em; font-weight: 600; letter-spacing: .02em; color: var(--fp-muted); }
.fp-value { font-size: 1.65rem; font-weight: 700; font-variant-numeric: tabular-nums; line-height: 1.2; margin-top: .15rem; letter-spacing: -0.02em; }
.fp-delta { font-size: .76rem; color: var(--fp-muted); margin-top: .35rem; padding-top: .45rem; border-top: 1px solid var(--fp-hairline); font-variant-numeric: tabular-nums; }
.fp-hero { background: linear-gradient(135deg, rgba(var(--fp-blue), .22), rgba(var(--fp-blue), .05) 75%); border: 1px solid var(--fp-border);
  border-left: 5px solid #71864A; border-radius: 18px; padding: 1.7rem 1.9rem; margin-bottom: 1.1rem; box-shadow: var(--fp-shadow); }
.fp-hero h2 { margin: 0 0 .35rem; font-size: 1.4rem !important; }
.fp-badge { display: inline-block; font-size: .7rem; font-weight: 600; padding: 3px 10px; border-radius: 999px; margin-right: 6px; border: 1px solid transparent; letter-spacing: .01em; }
.fp-b-extracted { background: rgba(var(--fp-blue), .20); color: var(--fp-blue-text); border-color: var(--fp-border); }
.fp-b-confirmed { background: rgba(var(--fp-olive), .20); color: var(--fp-olive-text); border-color: rgba(var(--fp-olive), .65); }
.fp-b-calculated { background: transparent; color: inherit; border-color: color-mix(in srgb, currentColor 45%, transparent); }
.fp-b-ai { background: transparent; color: var(--fp-olive-text); border: 1px dashed rgba(var(--fp-olive), .9); }
.fp-b-demo { background: rgba(240,200,80,.22); color: color-mix(in srgb, #7A5B00 60%, currentColor 40%); border-color: rgba(214,170,40,.55); }

@media (max-width: 640px) { .block-container { padding: 1.4rem 1rem 4rem; } .fp-value { font-size: 1.35rem; }
  [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) { max-width: 100%; } }
@media (prefers-reduced-motion: reduce) { * { animation: none !important; transition: none !important; } .fp-card:hover { transform: none; } }
"""


def apply_theme() -> None:
    """Inject the stylesheet and register the Plotly template (transparent, so the active theme shows through)."""
    st.markdown(f"<style>{CSS}</style>", unsafe_allow_html=True)
    grid = "rgba(128,140,155,.22)"
    pio.templates["finpilot"] = go.layout.Template(layout=dict(
        colorway=CHART_COLORS, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, sans-serif", size=12),
        margin=dict(l=48, r=20, t=56, b=40), title=dict(x=0.02, font=dict(size=15)),
        xaxis=dict(gridcolor=grid, linecolor=grid, type="category"),
        yaxis=dict(gridcolor=grid, linecolor=grid, zerolinecolor=grid, tickformat=",.0f"),
        legend=dict(orientation="h", y=-0.2, title_text=""), bargap=0.35))
    pio.templates.default = "finpilot"
