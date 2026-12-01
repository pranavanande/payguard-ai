"""AI Risk Intelligence: Gemini explains why claims are flagged, what patterns exist, and how providers compare.

The AI explains; it never decides. Answers are saved and reused to respect the free-tier quota.
"""
import pandas as pd
import streamlit as st

from modules import ai_insights as ai
from modules.ai_assistant import resolve_model
from modules.pipeline import describe_claim, get_scored
from modules.risk_model import TIER_ORDER
from utils.charts import PLOTLY_CONFIG, TIER_COLORS, compare_bars, hbar
from utils.glossary import ISSUE_EXPLAINED
from utils.helpers import fmt_currency
from utils.ai_ui import ai_buttons as _ai_buttons, bullet_box, source_badge
from utils.theme import card, chart_title, explainer, insight, mi, page_header, section

res = get_scored()
scored = res["scored"]
queue = scored[scored.is_pending]
hist = scored[~scored.is_pending]
avg_rate = hist.is_improper.mean()

page_header("AI Risk Intelligence",
            "Gemini turns PayGuard's flags into plain-English explanations, spots patterns across the queue "
            "and prepares provider briefings. It explains; people decide.",
            badge="Powered by Google Gemini · human-in-the-loop")

# ------------------------------------------------------------------ status + how the AI is used
configured = ai.ai_configured()
try:
    model_name = resolve_model() if configured else None
except Exception:
    model_name = None
status = (f"{mi('check_circle', '#16A34A')} Gemini connected · model <b>{model_name}</b>" if model_name
          else f"{mi('error', '#D97706')} Gemini not reachable · showing rule-based explanations")
explainer(
    '<div class="explainer"><h4>How AI is used on this page</h4>'
    "The risk model and rules (previous page) decide <b>which</b> claims look wrong. This page uses a large "
    "language model to explain <b>why</b>, in words a reviewer, manager or provider can understand. "
    "The AI only sees the facts listed for each claim, must give at least one innocent explanation, and is "
    "instructed never to recommend paying or denying a claim."
    '<div class="flow">'
    '<div class="step"><b>' + mi("rule") + ' Rule-based (free, instant)</b>Shown by default, built from the rule checks and '
    "risk signals.</div><div class=\"arrow\">→</div>"
    '<div class="step hl"><b>' + mi("auto_awesome") + ' Ask Gemini (one click)</b>A richer explanation written by the AI from the same '
    "facts.</div><div class=\"arrow\">→</div>"
    '<div class="step"><b>' + mi("save") + ' Saved</b>Each AI answer is stored and reused, so it costs one request only once.'
    "</div></div>"
    f'<p style="margin:.9rem 0 0 0;font-size:.88rem;color:var(--muted)">{status} · AI answers generated today: '
    f"<b>{ai.calls_today()}</b> (free tier ≈ 20 per model per day)</p></div>",
    unsafe_allow_html=True,
)


def ai_buttons(key: str, result: dict) -> tuple[bool, bool]:
    return _ai_buttons(key, result, configured)


tab1, tab2, tab3 = st.tabs([":material/search: Explain a flagged claim", ":material/explore: Patterns across the queue",
                             ":material/local_hospital: Provider briefing"])

# ================================================================== TAB 1 · explain a claim
with tab1:
    st.write("")
    show_all = st.toggle("Include Medium and Low risk claims", value=False)
    pool = queue if show_all else queue[queue.risk_tier.isin(["Critical", "High"])]
    pool = pool.sort_values("expected_loss", ascending=False)
    labels = {r.claim_id: f"{r.risk_tier.upper()} · {r.claim_id} · {r.provider_name} · {r.procedure_desc} · "
                          f"{fmt_currency(r.allowed_amount)}" for r in pool.itertuples()}
    cid = st.selectbox("Choose a claim (riskiest first)", list(labels), format_func=labels.get)
    st.caption(f"Showing all {len(pool):,} pending claims, riskiest first. Scroll the list to reach Medium and Low."
               if show_all else
               f"Showing the {len(pool):,} held claims (Critical + High). Switch on the toggle to see all {len(queue):,}.")
    row = pool[pool.claim_id == cid].iloc[0]

    m1, m2, m3, m4 = st.columns(4, gap="small")
    tile = dict(delta_color="off", delta_arrow="off")
    m1.metric("Risk score", f"{row.risk_score} / 100", f"{row.risk_tier} risk", **tile)
    m2.metric("Claim value", fmt_currency(row.allowed_amount), f"billed {fmt_currency(row.billed_amount)}", **tile)
    m3.metric("Expected loss", fmt_currency(row.expected_loss), "if paid as billed", **tile,
              help="Chance the claim is wrong × its value")
    m4.metric("Rule checks failed", int(row.rules_hit), "of 6 checks", **tile)

    with card("claim_facts"):
        chart_title("The facts the AI is given")
        st.markdown(f'<p style="line-height:1.65;margin:0">{describe_claim(row)}</p>', unsafe_allow_html=True)

    result = ai.explain_claim(row, avg_rate)  # saved AI answer if any, else rule-based (no quota used)
    ask_clicked, redo_clicked = ai_buttons(f"claim_{cid}", result)
    if ask_clicked or redo_clicked:
        with st.spinner("Gemini is reading the claim…"):
            result = ai.explain_claim(row, avg_rate, use_ai=True, force=redo_clicked)

    with card("claim_ai"):
        source_badge(result)
        st.markdown(f'<p style="font-size:1.05rem;line-height:1.6;margin:.6rem 0 .8rem 0">{result.get("summary", "")}</p>',
                    unsafe_allow_html=True)
        c1, c2 = st.columns(2, gap="medium")
        with c1:
            bullet_box("Why it was flagged", result.get("why_flagged"), "flag")
            bullet_box("Possible innocent explanations", result.get("innocent_explanations"), "handshake")
        with c2:
            bullet_box("Suggested next steps for the reviewer", result.get("next_steps"), "route")
            bullet_box("Records to request from the provider", result.get("documents_to_request"), "description")
            if result.get("what_would_clear_it"):
                insight(result["what_would_clear_it"], tag="What would clear it", icon=mi("check_circle"))
        st.caption("AI-generated text can be wrong. Check it against the claim facts above. "
                   "The decision to pay, adjust or deny always rests with a human reviewer.")

# ================================================================== TAB 2 · patterns
with tab2:
    st.write("")
    facts = ai.pattern_facts(scored)
    trend = pd.DataFrame(facts["issue_trend_recent_vs_prior"])
    p1, p2 = st.columns([1.2, 1], gap="medium")
    with p1, card("trend"):
        chart_title("Which problems are growing?",
                    "Average improper dollars per month: last 3 months vs the 12 months before")
        trend["label"] = trend.issue
        st.plotly_chart(compare_bars(trend, "label", "avg_monthly_$_prior_12m", "avg_monthly_$_recent_3m",
                                     "Prior 12 months", "Last 3 months", text_fmt=fmt_currency),
                        width="stretch", config=PLOTLY_CONFIG)
        g = trend.dropna(subset=["change_pct"]).sort_values("change_pct", ascending=False).iloc[0]
        insight(f"<b>{g.issue}</b> ({ISSUE_EXPLAINED[g.issue].lower()}) moved <b>{g.change_pct:+.0f}%</b> "
                "compared with its usual monthly level, the biggest shift of any problem type.")
    with p2, card("late"):
        chart_title("Are late claims riskier?", "Improper rate by how long the provider took to bill")
        late = facts["improper_rate_late_vs_on_time_claims"]
        ldf = pd.DataFrame({"label": ["Billed within 30 days", "Billed over 30 days late"],
                            "rate": [late["billed_within_30_days"], late["billed_over_30_days_late"]]})
        st.plotly_chart(hbar(ldf, "label", "rate", fmt=".1%", text_fmt=lambda v: f"{v:.1%}",
                             colors=["#338ced", "#e24d8b"]), width="stretch", config=PLOTLY_CONFIG)
        ratio = late["billed_over_30_days_late"] / max(late["billed_within_30_days"], 1e-9)
        insight(f"Claims sent more than a month after treatment are about <b>{ratio:.0f}×</b> as likely to be "
                "wrong. Late re-billing is a common way duplicates slip in.")

    section("AI briefing for the head of payment integrity")
    brief = ai.explain_patterns(scored)
    ask_clicked, redo_clicked = ai_buttons("patterns", brief)
    if ask_clicked or redo_clicked:
        with st.spinner("Gemini is looking for patterns…"):
            brief = ai.explain_patterns(scored, use_ai=True, force=redo_clicked)
    source_badge(brief)
    st.markdown(f'<div class="explainer" style="margin:.6rem 0 1rem 0"><h4>{mi("push_pin")} {brief.get("headline", "")}</h4></div>',
                unsafe_allow_html=True)
    pats = brief.get("patterns", [])
    for i in range(0, len(pats), 2):
        cols = st.columns(2, gap="medium")
        for col, ptn in zip(cols, pats[i:i + 2]):
            col.markdown(
                f'<div class="glass" style="margin-bottom:.8rem"><h4>{ptn.get("title", "")}</h4>'
                f'<p><b style="color:var(--text)">Evidence:</b> {ptn.get("evidence", "")}</p>'
                f'<p style="margin-top:.4rem"><b style="color:var(--text)">Why it matters:</b> {ptn.get("why_it_matters", "")}</p>'
                f'<p style="margin-top:.4rem"><b style="color:var(--cyan)">→ {ptn.get("suggested_action", "")}</b></p></div>',
                unsafe_allow_html=True)
    if brief.get("watchlist"):
        bullet_box("Providers worth a closer look",
                   [f"<b>{w.get('provider')}</b>: {w.get('reason')}" for w in brief["watchlist"]], "visibility")
    if brief.get("caveat"):
        st.caption(f"Caveat: {brief['caveat']}")

# ================================================================== TAB 3 · provider briefing
with tab3:
    st.write("")
    held = queue[queue.risk_tier.isin(["Critical", "High"])]
    order = (hist.groupby(["provider_id", "provider_name"]).agg(rate=("is_improper", "mean")).reset_index()
             .assign(held=lambda d: d.provider_id.map(held.groupby("provider_id").size()).fillna(0))
             .sort_values(["held", "rate"], ascending=False))
    plabels = {r.provider_id: f"{r.provider_name} · {int(r.held)} held claims · {r.rate:.0%} past error rate"
               for r in order.itertuples()}
    pid = st.selectbox("Choose a provider (most held claims first)", list(plabels), format_func=plabels.get)
    pf = ai.provider_facts(scored, pid)
    h = pf["history"]

    t = st.columns(4, gap="small")
    tile = dict(delta_color="off", delta_arrow="off")
    t[0].metric("Improper rate", f"{h['improper_rate']:.1%}", f"peers {h['peer_improper_rate']:.1%}", **tile,
                help=f"Share of this provider's reviewed claims found improper, vs other {pf['provider']['type']} providers")
    t[1].metric("Claims reviewed", f"{h['claims_reviewed']:,}", pf["provider"]["type"], **tile)
    t[2].metric("Improper $", fmt_currency(h["improper_dollars"]), "historical", **tile)
    t[3].metric("Pending now", f"{pf['pending_queue']['claims']}", f"{pf['pending_queue']['held_claims']} held", **tile)

    brief_p = ai.explain_provider(scored, pid)
    ask_clicked, redo_clicked = ai_buttons(f"prov_{pid}", brief_p)
    if ask_clicked or redo_clicked:
        with st.spinner("Gemini is preparing the briefing…"):
            brief_p = ai.explain_provider(scored, pid, use_ai=True, force=redo_clicked)

    b1, b2 = st.columns([1, 1.25], gap="medium")
    with b1, card("prov_issues"):
        chart_title("Problems found in this provider's past claims", "Number of improper claims by type")
        if h["issues_found"]:
            idf = pd.DataFrame({"label": list(h["issues_found"]), "n": list(h["issues_found"].values())})
            idf["info"] = idf.label.map(ISSUE_EXPLAINED)
            st.plotly_chart(hbar(idf, "label", "n", fmt=",.0f", text_fmt=lambda v: f"{v:,.0f}",
                                 colors="#e76624", hover_extra="info"), width="stretch", config=PLOTLY_CONFIG)
        else:
            st.markdown("No improper claims found in this provider's history. :material/thumb_up:")
        st.caption(f"{pf['provider']['specialty']} · {pf['provider']['state']} · {pf['provider']['network']} · "
                   f"{pf['provider']['years_in_network']} years in network")
    with b2, card("prov_ai"):
        source_badge(brief_p)
        st.markdown(f'<p style="font-size:1.02rem;line-height:1.6;margin:.6rem 0 .8rem 0">{brief_p.get("summary", "")}</p>',
                    unsafe_allow_html=True)
        bullet_box("Concerns", brief_p.get("concerns"), "warning")
        bullet_box("What looks normal", brief_p.get("strengths"), "check_circle")
        bullet_box("Neutral questions to ask the provider", brief_p.get("questions_for_provider"), "chat")
        bullet_box("Proportionate next actions", brief_p.get("recommended_actions"), "route")
    st.caption("Provider briefings compare billing patterns with peers. A high error rate is a reason to look "
               "closer and offer billing education, not evidence of fraud.")
