import streamlit as st

from ai_engine.analysis import QUICK_PROMPTS
from ui import components as ui, state
from utils.data_validation import clean_question
from utils.error_handler import FinPilotError, log_exception, user_message

ss = st.session_state
ui.page_header("AI Financial Assistant", "Ask about your figures. Numbers come from FinPilot's calculations; the AI explains them.")
ds = state.dataset()
assistant = state.assistant()

ui.status_bar(ds)
if ds is None:
    st.info("No confirmed figures yet, so the assistant can only answer general accounting questions. "
            "Upload and confirm a document for answers about your company.")
if not assistant.configured:
    st.warning("The AI assistant is not configured. Add GEMINI_API_KEY to your Streamlit secrets or environment "
               "(see Settings). Calculations and reports still work without it.")

c1, c2 = st.columns(2)
mode_label = c1.selectbox("Mode", ["Assistant", "Tutor (practice questions)"])
level = c2.selectbox("Explanation level", ["beginner", "intermediate", "professional"], index=1)
mode = "tutor" if mode_label.startswith("Tutor") else "assistant"

topic = None
if mode == "tutor":
    topic = st.selectbox("Practice topic", ["Journal entries", "IFRS", "IAS", "IPSAS", "Algerian SCF", "Financial ratios"])

history = ss.setdefault("chat", [])
ready = assistant.configured
quick, display = None, None
if mode == "assistant":
    cols = st.columns(4)
    for col, (key, label) in zip(cols, (("summary", "Executive summary"), ("weaknesses", "Find weaknesses"),
                                        ("changes", "Explain changes"), ("ratios", "Explain ratios"))):
        if col.button(label, disabled=ds is None or not ready):
            quick, display = QUICK_PROMPTS[key], label
else:
    t1, t2 = st.columns(2)
    if t1.button("Quiz me", disabled=not ready):
        quick, display = f"Give me one multiple-choice question on {topic}.", "Quiz me"
    if t2.button("Give me an exercise", disabled=not ready):
        quick, display = f"Give me one practical exercise on {topic}.", "Give me an exercise"
if history and st.button("Clear conversation"):
    history.clear()
    st.rerun()

for m in history:
    with st.chat_message(m["role"]):
        if m["role"] == "assistant":
            ui.ai_block(m["content"], m.get("sources", []), m.get("warnings", []))
        else:
            st.markdown(m.get("display", m["content"]))

typed = st.chat_input("Ask about the figures, an indicator, or an accounting topic", disabled=not ready)
question = typed or quick
if question:
    try:
        question = clean_question(question)
        with st.spinner("Analysing with FinPilot's calculation engine..."):
            answer = assistant.ask([*history, {"role": "user", "content": question}], state.ai_context(),
                                   mode=mode, level=level)
        history.append({"role": "user", "content": question, "display": display or question})
        history.append({"role": "assistant", "content": answer.text, "sources": answer.sources,
                        "warnings": answer.warnings})
        st.rerun()
    except FinPilotError as exc:
        st.error(user_message(exc))
    except Exception as exc:
        log_exception(exc, "assistant page")
        st.error("The assistant could not answer this time. Please try again.")
