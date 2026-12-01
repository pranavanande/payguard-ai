"""Value-Based Care Analytics: are hospitals delivering good outcomes for the money?"""
import pandas as pd
import streamlit as st

from modules import ai_insights as ai
from modules import outcome_analytics as oa
from modules.data_loader import load_providers
from modules.pipeline import get_scored
from utils.ai_ui import ai_buttons, bullet_box, source_badge
from utils.charts import (CATEGORICAL, PLOTLY_CONFIG, QUADRANT_COLORS, STATUS, compare_bars, hbar, simple_scatter,
                          value_map)
from utils.helpers import fmt_currency
from utils.theme import card, chart_title, explain_on, explainer, insight, mi, page_header, section

res = get_scored()
outcomes = res["outcomes"]
card_df = oa.hospital_scorecard(outcomes, load_providers())
by_type = oa.episode_type_summary(outcomes)
opp = oa.savings_opportunity(outcomes, card_df)

page_header("Value-Based Care",
            "Are hospitals delivering good outcomes for the money? Cost, readmissions, complications and "
            "follow-up care across 1,400 hospital episodes, adjusted for each hospital's mix of patients",
            badge=f"{len(card_df)} hospitals · {len(outcomes):,} episodes · {outcomes.episode_type.nunique()} types of stay")

# ------------------------------------------------------------------ explainer
explainer(
    '<div class="explainer"><h4>What is value-based care?</h4>'
    "Traditionally, US health plans pay hospitals <b>per service</b> (\"fee-for-service\"): more tests and more "
    "days mean more money, whether or not the patient gets better. <b>Value-based care</b> pays for "
    "<b>results</b>: a good outcome at a fair price. Medicare, for example, reduces payments to hospitals with "
    "too many patients coming back within 30 days, and many plans now pay one bundled price for a whole "
    "episode, such as a knee replacement plus the recovery period."
    '<div class="flow">'
    '<div class="step"><b>Episode</b>Everything around one hospital stay: the stay itself and the 30–90 days '
    "after it.</div>"
    '<div class="step"><b>Benchmark</b>The network\'s average cost for the <i>same type</i> of stay (DRG), '
    "so hospitals with sicker patients aren't penalised.</div>"
    '<div class="step"><b>30-day readmission</b>The patient is back in hospital within a month, often a sign '
    "of rushed discharge or poor follow-up.</div>"
    '<div class="step"><b>Expected rate</b>What we would expect given the hospital\'s mix of patients. '
    "Below expected is better.</div></div></div>",
    unsafe_allow_html=True,
)

# ------------------------------------------------------------------ KPIs
section("Network at a glance")
tile = dict(delta_color="off", delta_arrow="off")
k = st.columns(5, gap="small")
k[0].metric("Episodes", f"{len(outcomes):,}", f"{len(card_df)} hospitals", **tile)
k[1].metric("Episode spend", fmt_currency(outcomes.episode_cost.sum()), f"avg {fmt_currency(outcomes.episode_cost.mean())}",
            **tile, help="Total cost of all episodes: the hospital stay plus related care afterwards.")
k[2].metric("30-day readmissions", f"{outcomes.readmitted_30d.mean():.1%}", "within 30 days", **tile,
            help="Share of patients readmitted to hospital within 30 days of going home. Lower is better.")
k[3].metric("Complications", f"{outcomes.complication.mean():.1%}", "of episodes", **tile,
            help="Share of episodes with a complication (e.g. infection). Lower is better.")
k[4].metric("Follow-up in 7 days", f"{outcomes.followup_within_7d.mean():.0%}", "after discharge", **tile,
            help="Share of patients who had a follow-up visit within 7 days of leaving hospital. Higher is better.")

hv = card_df[card_df.quadrant == "High value"]
ni = card_df[card_df.quadrant == "Needs improvement"]
corr = card_df[["quality_pct", "cost_index"]].corr().iloc[0, 1]
if explain_on():
  st.markdown(
    '<div class="verdict">'
    f'<div class="v"><span class="k">In one line</span><b>{len(hv)}</b> of {len(card_df)} hospitals deliver high value '
    f"(better quality at or below benchmark cost). <b>{len(ni)}</b> cost more <i>and</i> have weaker results.</div>"
    f'<div class="v"><span class="k">Quality saves money</span>Hospitals with better outcomes are also cheaper. '
    "Readmissions and complications add cost, so <b>good care and low cost go together</b> here.</div>"
    f'<div class="v"><span class="k">Overspend</span><b>{opp["overspend_hospitals"]}</b> hospitals spend '
    f'<b>{fmt_currency(opp["overspend_dollars"])}</b> more than benchmark for the same types of stay.</div>'
    f'<div class="v"><span class="k">Avoidable readmissions</span>About <b>{opp["avoidable_readmissions"]:.0f}</b> '
    f'readmissions above what case mix predicts, costing roughly <b>{fmt_currency(opp["readmission_dollars"])}</b>.</div>'
    "</div>", unsafe_allow_html=True)

# ------------------------------------------------------------------ value map
section("Which hospitals deliver value?")
v1, v2 = st.columns([1.45, 1], gap="medium")
with v1, card("valuemap"):
    chart_title("Hospital value map", "Each dot is a hospital (bigger = more episodes). Left = cheaper, up = better quality")
    st.plotly_chart(value_map(card_df), width="stretch", config=PLOTLY_CONFIG)
with v2:
    for quad, desc in oa.QUADRANTS.items():
        n = (card_df.quadrant == quad).sum()
        st.markdown(
            f'<div class="glass" style="border-left:4px solid {QUADRANT_COLORS[quad]} !important;'
            f'padding:.75rem 1rem;margin-bottom:.6rem;height:auto"><h4 style="font-size:.98rem">{quad} · {n}</h4>'
            f"<p>{desc}</p></div>", unsafe_allow_html=True)
    best, worst = card_df.iloc[0], card_df.iloc[-1]
    insight(f"<b>{best.provider_name}</b> leads: {(best.cost_index - 1):+.0%} vs benchmark, readmissions "
            f"{best.readmit:.0%}. <b>{worst.provider_name}</b> trails: {(worst.cost_index - 1):+.0%} vs benchmark, "
            f"readmissions {worst.readmit:.0%}. Steering patients and contracts toward high-value hospitals improves "
            "outcomes and lowers spend at the same time.")

# ------------------------------------------------------------------ by type of stay
section("Same treatment, different price")
t1, t2 = st.columns([1.25, 1], gap="medium")
with t1, card("spread"):
    chart_title("Average episode cost: cheapest vs most expensive hospital",
                "For each type of stay, among hospitals with at least 5 such episodes")
    st.plotly_chart(compare_bars(by_type, "episode_type", "lowest", "highest", "Lowest-cost hospital",
                                 "Highest-cost hospital", text_fmt=fmt_currency), width="stretch", config=PLOTLY_CONFIG)
    top = by_type.sort_values("spread_ratio", ascending=False).iloc[0]
    insight(f"For <b>{top.episode_type.lower()}</b>, the most expensive hospital averages "
            f"<b>{top.spread_ratio:.1f}×</b> the cost of the cheapest ({fmt_currency(top.highest)} vs "
            f"{fmt_currency(top.lowest)}). Wide price variation for the same treatment is common in the US "
            "and is the main opening for value-based contracts.")
with t2, card("readmit_type"):
    chart_title("30-day readmission rate by type of stay", "Share of patients back in hospital within a month")
    rt = by_type[["episode_type", "readmit"]].copy()
    st.plotly_chart(hbar(rt, "episode_type", "readmit", fmt=".1%", text_fmt=lambda v: f"{v:.0%}",
                         colors=CATEGORICAL[4]), width="stretch", config=PLOTLY_CONFIG)
    hi = by_type.sort_values("readmit", ascending=False).iloc[0]
    extra = oa.readmission_cost(outcomes).set_index("episode_type").extra_cost_per_readmission
    insight(f"<b>{hi.episode_type}</b> patients come back most often ({hi.readmit:.0%}). Each readmission adds about "
            f"<b>{fmt_currency(extra[hi.episode_type])}</b> to the episode for this type, so better discharge "
            "planning pays for itself.")

# ------------------------------------------------------------------ scorecard
section("Hospital scorecard")
st.caption("Rates marked 'vs expected' are adjusted for each hospital's mix of patients: below 1.00 means fewer "
           "events than expected (better). Sort any column by clicking its header.")
sc = card_df.assign(spend_vs=(card_df.cost_index - 1))[[
    "provider_name", "quadrant", "quality_pct", "spend_vs", "episodes", "readmit", "readmit_oe", "complication_oe",
    "followup", "satisfaction", "state"]]
st.dataframe(sc, hide_index=True, width="stretch", height=380, column_config={
    "provider_name": st.column_config.TextColumn("Hospital", width="medium"),
    "quadrant": "Value group",
    "quality_pct": st.column_config.ProgressColumn("Quality percentile", min_value=0, max_value=100, format="%d",
                                                   help="Better than this % of network hospitals"),
    "spend_vs": st.column_config.NumberColumn("Spend vs benchmark", format="percent",
                                              help="+10% = spends 10% more than average for the same stays"),
    "episodes": "Episodes",
    "readmit": st.column_config.NumberColumn("Readmission rate", format="percent"),
    "readmit_oe": st.column_config.NumberColumn("Readmissions vs expected", format="%.2f"),
    "complication_oe": st.column_config.NumberColumn("Complications vs expected", format="%.2f"),
    "followup": st.column_config.NumberColumn("Follow-up in 7 days", format="percent"),
    "satisfaction": st.column_config.NumberColumn("Patient rating (/5)", format="%.1f"),
    "state": "State",
})

# ------------------------------------------------------------------ bundled payment simulator
section("What if we paid one bundled price per episode?")
explainer(
    '<div class="explainer" style="margin-bottom:1rem">Under a <b>bundled payment</b>, the plan sets a '
    "<b>target price</b> for a whole episode. Hospitals that deliver the episode for less keep a share of the "
    "savings; hospitals that spend more repay a share of the excess. Try different settings below to see who "
    "would gain and who would owe.</div>", unsafe_allow_html=True)
s1, s2, s3 = st.columns([1.3, 1, 1], gap="medium")
etype = s1.selectbox("Type of stay", sorted(outcomes.episode_type.unique()),
                     index=sorted(outcomes.episode_type.unique()).index("Joint Replacement"))
target_pct = s2.slider("Target price (% of network average)", 85, 110, 97, step=1,
                       help="Lower target = tougher for hospitals, more savings for the plan") / 100
share = s3.slider("Hospital's share of savings / losses", 10, 90, 50, step=5,
                  help="50% = the plan and hospital split any savings or overspend equally") / 100
sim = oa.bundle_simulation(outcomes, card_df, etype, target_pct, share)
avg_cost = outcomes[outcomes.episode_type == etype].episode_cost.mean()
b1, b2 = st.columns([1.35, 1], gap="medium")
with b1, card("bundle"):
    chart_title(f"{etype}: what each hospital would gain or owe",
                f"Target price {fmt_currency(avg_cost * target_pct)} per episode · green = earns a bonus, "
                "red = repays")
    sim_sorted = sim.sort_values("hospital_result")
    sim_sorted["label"] = sim_sorted.provider_name.str.slice(0, 28)
    sim_sorted["info"] = sim_sorted.apply(lambda r: f"{r.episodes} episodes · avg {fmt_currency(r.avg_cost)} · "
                                                    f"quality pct {r.quality_pct:.0f}", axis=1)
    colors = [STATUS["good"] if v >= 0 else STATUS["critical"] for v in sim_sorted.hospital_result]
    fig = hbar(sim_sorted, "label", "hospital_result", colors=colors, hover_extra="info",
               text_fmt=lambda v: ("+" if v >= 0 else "−") + fmt_currency(abs(v)))
    lo, hi_ = sim_sorted.hospital_result.min(), sim_sorted.hospital_result.max()
    pad = (hi_ - lo) * 0.18 or 1000
    fig.update_xaxes(zeroline=True, zerolinecolor="rgba(255,255,255,0.35)", range=[min(lo, 0) - pad, max(hi_, 0) + pad])
    st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)
with b2:
    winners = sim[sim.hospital_result > 0]
    plan_total = sim.plan_result.sum()
    m1, m2 = st.columns(2)
    m1.metric("Hospitals earning a bonus", f"{len(winners)} of {len(sim)}", **tile)
    breakeven = abs(plan_total) < 1000
    m2.metric("Plan breaks even" if breakeven else ("Plan saves" if plan_total > 0 else "Plan pays extra"),
              fmt_currency(abs(plan_total)), "vs paying actual cost", **tile)
    corr_q = sim[["hospital_result", "quality_pct"]].corr().iloc[0, 1]
    plan_text = ("would break even: the bundle simply moves money from costly hospitals to efficient ones"
                 if breakeven else
                 f"would {'save' if plan_total > 0 else 'pay an extra'} <b>{fmt_currency(abs(plan_total))}</b>")
    insight(f"At a target of <b>{target_pct:.0%}</b> of today's average, <b>{len(winners)}</b> hospitals would earn "
            f"a bonus and the plan {plan_text} on {etype.lower()} episodes. "
            + ("Hospitals with better quality tend to come out ahead, so the bundle rewards good care. "
               if corr_q > 0.2 else ""))
    insight("A real programme would also include quality gates (e.g. no bonus if readmissions are high) and "
            "adjust targets for patient risk, so hospitals aren't rewarded for avoiding sicker patients.",
            tag="Keep in mind", icon=mi("balance"))

# ------------------------------------------------------------------ billing vs quality
section("Do billing problems and poor care go together?")
bq = oa.billing_vs_quality(card_df, res["scored"]).dropna(subset=["improper_rate"])
q1, q2 = st.columns([1.3, 1], gap="medium")
with q1, card("bq"):
    chart_title("Billing accuracy vs quality of care", "Each dot is a hospital: improper claim rate (from payment "
                "integrity) vs quality percentile")
    st.plotly_chart(simple_scatter(bq, "improper_rate", "quality_pct", "provider_name", "Improper claim rate",
                                   "Quality percentile"), width="stretch", config=PLOTLY_CONFIG)
with q2:
    r = bq[["improper_rate", "quality_pct"]].corr().iloc[0, 1]
    strength = "no clear" if abs(r) < 0.3 else ("a moderate" if abs(r) < 0.6 else "a strong")
    insight(f"There is <b>{strength}</b> link between billing errors and quality here (correlation {r:+.2f}). "
            "A hospital can bill accurately and still have weak outcomes, or the reverse. That is why PayGuard "
            "looks at <b>both</b>: payment integrity protects the money, and value-based care protects the patient.")

# ------------------------------------------------------------------ AI hospital briefing
section("Hospital briefing")
configured = ai.ai_configured()
hlabels = {r.provider_id: f"{r.provider_name} · {r.quadrant} · quality pct {r.quality_pct:.0f}"
           for r in card_df.sort_values("quality_pct").itertuples()}
hid = st.selectbox("Choose a hospital", list(hlabels), format_func=hlabels.get)
brief = ai.explain_hospital_value(card_df, outcomes, hid)
ask_clicked, redo_clicked = ai_buttons(f"hv_{hid}", brief, configured)
if ask_clicked or redo_clicked:
    with st.spinner("Gemini is preparing the briefing…"):
        brief = ai.explain_hospital_value(card_df, outcomes, hid, use_ai=True, force=redo_clicked)
with card("hv_brief"):
    source_badge(brief)
    st.markdown(f'<p style="font-size:1.03rem;line-height:1.6;margin:.6rem 0 .8rem 0">{brief.get("summary", "")}</p>',
                unsafe_allow_html=True)
    c1, c2 = st.columns(2, gap="medium")
    with c1:
        bullet_box("Strengths", brief.get("strengths"), "check_circle")
        bullet_box("Areas to improve", brief.get("improvement_areas"), "warning")
    with c2:
        bullet_box("Possible drivers", brief.get("likely_drivers"), "search")
        bullet_box("Ideas to work on together", brief.get("collaboration_ideas"), "handshake")
st.caption("All hospitals and episodes are synthetic. Comparisons are adjusted for each hospital's mix of stay types; "
           "a real analysis would also adjust for patient age and health.")
