"""Shared Streamlit widgets for AI answers: source badge, bullet boxes, ask/regenerate buttons."""
import streamlit as st

from utils.theme import insight, mi


def source_badge(result: dict) -> None:
    meta = result.get("_meta", {})
    if meta.get("source") == "gemini":
        when = "saved " + meta["created"] if meta.get("cached") else "generated just now"
        st.markdown(f'<span class="pg-badge">{mi("auto_awesome")} Written by Gemini · {meta.get("model")} · {when}</span>',
                    unsafe_allow_html=True)
    else:
        st.markdown('<span class="pg-badge" style="color:#94A3B8;border-color:rgba(148,163,184,.35);'
                    'background:rgba(148,163,184,.08)">' + mi("rule") + ' Rule-based explanation</span>', unsafe_allow_html=True)
        if meta.get("reason"):
            st.caption(f"Gemini was not used: {meta['reason']}")


def bullet_box(title: str, items, tag_icon: str = "lightbulb") -> None:
    items = [i for i in (items or []) if i]
    if items:
        insight("<br>".join(f"• {i}" for i in items), tag=title, icon=mi(tag_icon))


def ai_buttons(key: str, result: dict, configured: bool) -> tuple[bool, bool]:
    is_ai = result.get("_meta", {}).get("source") == "gemini"
    c1, c2, _ = st.columns([1.3, 1.2, 3])
    ask_clicked = c1.button(":material/auto_awesome: Explain with Gemini", key=f"ask_{key}", disabled=is_ai or not configured,
                            type="primary", help="Uses one Gemini request. The answer is saved for next time.")
    redo_clicked = c2.button(":material/refresh: Regenerate", key=f"redo_{key}", disabled=not is_ai,
                             help="Ask Gemini again (uses one request).")
    return ask_clicked, redo_clicked
