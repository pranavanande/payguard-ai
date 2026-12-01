"""AI Healthcare Analyst: ask the claims data questions in plain English."""
import html

import streamlit as st

from modules import ai_insights as ai
from modules import sql_agent as sa
from modules.ai_assistant import resolve_model
from modules.pipeline import get_scored
from utils.charts import PLOTLY_CONFIG, auto_chart
from utils.theme import explainer, insight, mi, page_header, section

get_scored()  # makes sure the database (including PayGuard's scores) is ready

page_header("AI Healthcare Analyst",
            "Ask questions about claims, providers, hospitals and risk in plain English. Gemini writes the "
            "database query, PayGuard checks it is safe, runs it, and explains the answer",
            badge="Natural language → SQL · read-only")

configured = ai.ai_configured()
try:
    model_name = resolve_model() if configured else None
except Exception:
    model_name = None

explainer(
    '<div class="explainer"><h4>How it works</h4>'
    '<div class="flow">'
    '<div class="step"><b>1 · You ask</b>e.g. "Which providers have the most duplicate claims?"</div>'
    '<div class="arrow">→</div>'
    '<div class="step"><b>2 · Gemini writes SQL</b>A database query, using a description of the tables.</div>'
    '<div class="arrow">→</div>'
    '<div class="step hl"><b>3 · Safety check</b>Only read-only SELECT queries on approved tables pass. The '
    "database is opened read-only with a time limit.</div>"
    '<div class="arrow">→</div>'
    '<div class="step"><b>4 · Answer</b>The result is shown as a chart and table, with a plain-English summary and '
    "the exact SQL used.</div></div>"
    f'<p style="margin:.9rem 0 0 0;font-size:.88rem;color:var(--muted)">'
    f'{mi("check_circle", "#16A34A") + " Gemini connected · <b>" + model_name + "</b>" if model_name else mi("error", "#D97706") + " Gemini not reachable · example questions still work"}'
    f" · AI answers generated today: <b>{ai.calls_today()}</b> · answers are saved and reused</p></div>",
    unsafe_allow_html=True)

if "analyst_history" not in st.session_state:
    st.session_state.analyst_history = []
history = st.session_state.analyst_history

# ------------------------------------------------------------------ example questions
section("Try an example (tested queries, work even without AI)")
cols = st.columns(4, gap="small")
for i, ex in enumerate(sa.EXAMPLES):
    if cols[i % 4].button(ex["label"], key=f"ex_{i}", width="stretch", help=ex["q"]):
        with st.spinner("Running the query…"):
            history.append(sa.run_example(ex, use_ai=configured))


# ------------------------------------------------------------------ render conversation
def badge(r: dict) -> str:
    if r["source"] == "example":
        return mi("library_books") + " Example question · tested SQL · summary written by PayGuard"
    if r["source"] == "example+ai":
        return mi("library_books") + f" Example question · tested SQL · summary by Gemini ({r['model']}{', saved' if r['cached'] else ''})"
    return mi("auto_awesome") + f" Query written by Gemini ({r['model']}{', saved answer' if r['cached'] else ''}) · checked and run read-only"


section("Conversation")
if not history:
    st.caption("Ask a question below or click an example above. Your conversation appears here.")
for idx, r in enumerate(history):
    with st.chat_message("user", avatar=":material/person:"):
        st.markdown(html.escape(r["question"]))
    with st.chat_message("assistant", avatar=":material/shield:"):
        if r.get("error"):
            insight(html.escape(r["error"]), tag="Couldn't answer that", icon=mi("warning"))
            if r.get("sql"):
                with st.expander("Show the query that was blocked"):
                    st.code(r["sql"], language="sql")
            continue
        st.markdown(f'<span class="pg-badge">{badge(r)}</span>', unsafe_allow_html=True)
        insight(r["answer"] or "", tag="Answer")
        if r.get("caveat"):
            st.caption(f"Note: {r['caveat']}")
        fig = auto_chart(r["df"], r.get("chart", "bar"))
        if fig is not None:
            st.markdown(f'<p class="chart-title" style="margin-top:.4rem">{html.escape(r["title"])}</p>',
                        unsafe_allow_html=True)
            st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG, key=f"chart_{idx}")
        with st.expander(f"Show the data ({len(r['df'])} rows)"):
            st.dataframe(r["df"], hide_index=True, width="stretch")
        with st.expander("Show the SQL (how this answer was found)"):
            st.code(r["sql"], language="sql")
            if r.get("note"):
                st.caption(f"Assumption: {r['note']}")

if history:
    if st.button(":material/delete: Clear conversation"):
        st.session_state.analyst_history = []
        st.rerun()

# ------------------------------------------------------------------ free-text question
question = st.chat_input("Ask about claims, providers, hospitals, risk… e.g. Which states have the highest "
                         "improper rate?", disabled=not configured)
if not configured:
    st.caption("Free-text questions need Gemini (add GEMINI_API_KEY to .env). The example questions work without it.")
if question:
    with st.spinner("Gemini is writing the query, then PayGuard checks and runs it…"):
        history.append(sa.answer(question))
    st.rerun()

with st.expander(":material/lock: What the analyst can and can't do"):
    st.markdown(
        "- **Can:** count, total, average, rank and trend anything in the claims, providers, members, hospital "
        "episodes and PayGuard risk-score tables.\n"
        "- **Can't:** change data (read-only), see the hidden answer key for pending claims, or see medical-record "
        "completeness (only known after review).\n"
        "- **Won't:** recommend paying or denying a specific claim, or accuse anyone of fraud.\n"
        "- **Always shows its work:** the exact SQL behind every answer, so you can check it.\n"
        "- **Free-tier friendly:** each new question uses about two Gemini requests; repeats are free.")
