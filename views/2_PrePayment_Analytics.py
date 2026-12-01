"""Pre-Payment Analytics: rule checks + ML risk score for every claim waiting to be paid."""
import pandas as pd
import streamlit as st

from modules.claims_rules import RULES, rule_scorecard
from modules.pipeline import describe_claim, get_scored, risk_signals, rule_reasons
from modules.risk_model import TIER_ACTION, TIER_ORDER
from utils.charts import ACCENT, PLOTLY_CONFIG, TIER_COLORS, capture_chart, hbar, vbar
from utils.helpers import fmt_currency
from utils.theme import card, chart_title, explain_on, explainer, insight, page_header, section, tier_html

res = get_scored()
scored, m, importance = res["scored"], res["metrics"], res["importance"]
queue = scored[scored.is_pending].copy()
hist = scored[~scored.is_pending]
avg_rate = hist.is_improper.mean()

page_header("Pre-Payment Analytics",
            "Every claim waiting to be paid is checked against billing rules and scored by a risk model, "
            "so reviewers look at the right claims first",
            badge=f"{len(queue):,} claims in the queue · {fmt_currency(queue.allowed_amount.sum())} waiting")

# ------------------------------------------------------------------ how it works
explainer(
    '<div class="explainer"><h4>How PayGuard checks a claim before it is paid</h4>'
    "Reviewers cannot open every bill, so PayGuard does a first pass in two layers and tells them where "
    "to look:"
    '<div class="flow">'
    '<div class="step"><b>1 · Rule checks</b>Six known US billing checks, like a reviewer\'s checklist: '
    "duplicates, unit limits, missing authorization, and so on.</div><div class=\"arrow\">→</div>"
    '<div class="step"><b>2 · Risk model</b>A machine-learning model trained on '
    f"{len(hist):,} already-reviewed claims spots patterns the rules miss.</div><div class=\"arrow\">→</div>"
    '<div class="step hl"><b>3 · Risk score 0–100</b>The chance the claim is wrong, grouped into four tiers, '
    "each with a recommended action.</div><div class=\"arrow\">→</div>"
    '<div class="step"><b>4 · A person decides</b>PayGuard only recommends. Paying, adjusting or denying is '
    "always a human decision.</div></div></div>",
    unsafe_allow_html=True,
)

st.write("")
tc = st.columns(4, gap="small") if explain_on() else []
tier_meaning = {
    "Critical": "Score 70–100. Very likely wrong, or failed a serious rule check.",
    "High": "Score 40–69. Likely wrong; check before paying.",
    "Medium": "Score 15–39. Some warning signs; pay, then audit a sample.",
    "Low": "Score 0–14. Looks normal; pay without delay.",
}
for col, t in zip(tc, TIER_ORDER):
    col.markdown(
        f'<div class="glass" style="border-left:4px solid {TIER_COLORS[t]} !important;padding:1rem 1.1rem;min-height:178px">'
        f"<h4>{tier_html(t)} {t}</h4><p>{tier_meaning[t]}<br><b style='color:var(--text)'>→ {TIER_ACTION[t]}</b></p>"
        "</div>", unsafe_allow_html=True)

# ------------------------------------------------------------------ KPIs
section("The queue at a glance")
held = queue[queue.risk_tier.isin(["Critical", "High"])]
c = st.columns(5, gap="small")
tile = dict(delta_color="off", delta_arrow="off")
c[0].metric("Claims waiting", f"{len(queue):,}", "not yet paid", **tile,
            help="Claims received in the latest month that have not been paid yet.")
c[1].metric("Money waiting", fmt_currency(queue.allowed_amount.sum()), "allowed amount", **tile,
            help="What the plan would pay if every pending claim were paid as billed.")
c[2].metric("Held for review", f"{len(held):,}", f"{len(held) / len(queue):.0%} of the queue", **tile,
            help="Critical + High tier claims. PayGuard recommends holding payment until a person checks them.")
c[3].metric("Money held", fmt_currency(held.allowed_amount.sum()), "Critical + High", **tile,
            help="Allowed dollars on the held claims.")
c[4].metric("Expected savings", fmt_currency(held.expected_loss.sum()), "on held claims", **tile,
            help="For each held claim: the chance it is wrong × its amount. This estimates the money that would "
                 "otherwise be paid wrongly.")

# ------------------------------------------------------------------ distribution + rules
section("Where the risk sits")
d1, d2 = st.columns(2, gap="medium")
with d1, card("tiers"):
    chart_title("Claims in each risk tier", "Number of pending claims · hover for dollars")
    tiers = (queue.groupby("risk_tier").agg(n=("claim_id", "count"), dollars=("allowed_amount", "sum"))
             .reindex(TIER_ORDER).fillna(0).reset_index())
    tiers["label"] = tiers.risk_tier
    tiers["info"] = tiers.apply(lambda r: f"{fmt_currency(r.dollars)} · {TIER_ACTION[r.risk_tier]}", axis=1)
    fig = vbar(tiers, "label", "n", fmt=",.0f", colors=[TIER_COLORS[t] for t in tiers.risk_tier],
               text_fmt=lambda v: f"{v:,.0f}")
    fig.data[0].customdata = tiers["info"]
    fig.data[0].hovertemplate = "<b>%{x}</b><br>%{y:,.0f} claims<br>%{customdata}<extra></extra>"
    st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)
    low = queue[queue.risk_tier == "Low"]
    insight(f"<b>{len(low) / len(queue):.0%}</b> of claims ({fmt_currency(low.allowed_amount.sum())}) look "
            f"normal and can be paid straight away, so providers aren't kept waiting. Reviewers can put their "
            f"time into the <b>{len(held)}</b> claims PayGuard recommends holding.")
with d2, card("rules"):
    chart_title("Which rule checks failed", "Pending claims failing each check · hover for what it means")
    rc = pd.DataFrame([{"label": f"{r.rule_id} · {r.name}", "n": int(queue[f'rule_{r.rule_id}'].sum()),
                        "info": r.plain} for r in RULES])
    rc = rc[rc.n > 0]
    st.plotly_chart(hbar(rc, "label", "n", fmt=",.0f", colors=ACCENT, text_fmt=lambda v: f"{v:,.0f}",
                         hover_extra="info"), width="stretch", config=PLOTLY_CONFIG)
    top_rule = rc.sort_values("n", ascending=False).iloc[0]
    insight(f"<b>{(queue.rules_hit > 0).sum()}</b> pending claims fail at least one check. The most common "
            f"is <b>{top_rule.label.split(' · ')[1]}</b> ({top_rule.n} claims). Rules alone flag a lot, "
            "and roughly half turn out fine. The risk score ranks these flags so the strongest cases come "
            "first.")

# ------------------------------------------------------------------ work queue
section("Review work queue")
st.caption("Sorted by expected loss: the chance a claim is wrong × its amount. Start at the top.")
f1, f2, f3 = st.columns([1.4, 1.6, 1.2], gap="medium")
with f1:
    pick_tiers = st.multiselect("Risk tier", TIER_ORDER, default=["Critical", "High"])
with f2:
    pick_rules = st.multiselect("Failed rule check", [f"{r.rule_id} · {r.name}" for r in RULES],
                                placeholder="Any (or none)")
with f3:
    search = st.text_input("Provider name contains", placeholder="e.g. Orthopedics")

wq = queue.copy()
if pick_tiers:
    wq = wq[wq.risk_tier.isin(pick_tiers)]
for rname in pick_rules:
    wq = wq[wq[f"rule_{rname.split(' · ')[0]}"]]
if search:
    wq = wq[wq.provider_name.str.contains(search, case=False, na=False)]
wq = wq.sort_values("expected_loss", ascending=False)
wq["why"] = wq.rule_names.map(lambda names: "; ".join(names) if len(names) else "Pattern flagged by risk model")
wq["tier_label"] = wq.risk_tier

table = wq[["claim_id", "tier_label", "risk_score", "allowed_amount", "expected_loss", "why",
            "review_team", "recommended_action", "provider_name", "procedure_desc", "plan_type"]]
st.dataframe(
    table, hide_index=True, width="stretch", height=420,
    column_config={
        "claim_id": st.column_config.TextColumn("Claim", width=110),
        "tier_label": st.column_config.TextColumn("Tier", width="small"),
        "risk_score": st.column_config.ProgressColumn("Risk score", min_value=0, max_value=100, format="%d",
                                                      help="Chance the claim is wrong, 0–100"),
        "provider_name": "Provider", "procedure_desc": "Service billed", "plan_type": "Plan",
        "allowed_amount": st.column_config.NumberColumn("Amount", format="$%,.0f"),
        "expected_loss": st.column_config.NumberColumn("Expected loss", format="$%,.0f",
                                                       help="Risk × amount: likely money lost if paid as is"),
        "why": st.column_config.TextColumn("Why flagged", width="medium"),
        "recommended_action": st.column_config.TextColumn("Recommended action", width="medium"),
        "review_team": st.column_config.TextColumn("Review team", help="Coders check coding and billing rules; "
                                                   "nurses check medical necessity for hospital stays, surgery, "
                                                   "imaging and equipment"),
    },
)
st.download_button("⬇ Download this work queue (CSV)", table.to_csv(index=False).encode(),
                   "payguard_work_queue.csv", "text/csv")

# ------------------------------------------------------------------ claim inspector
section("Look inside a claim")
if wq.empty:
    st.info("No claims match the filters above.")
else:
    options = wq.claim_id.tolist()
    labels = {r.claim_id: f"{r.claim_id} · {r.tier_label} · {r.provider_name} · {fmt_currency(r.allowed_amount)}"
              for r in wq.itertuples()}
    cid = st.selectbox("Pick a claim from the work queue", options, format_func=labels.get)
    row = wq[wq.claim_id == cid].iloc[0]
    i1, i2 = st.columns([1.6, 1], gap="medium")
    with i1, card("claim"):
        chart_title("What was billed", f"Claim {row.claim_id} · {row.claim_type} · {row.claim_frequency} · "
                                       f"goes to: {row.review_team}")
        st.markdown(f'<p style="line-height:1.65">{describe_claim(row)}</p>', unsafe_allow_html=True)
        reasons = rule_reasons(row)
        if reasons:
            chart_title("Rule checks it failed")
            for r in reasons:
                insight(f"<b>{r.plain}</b><br>Why it matters: {r.why}<br>Suggested step: <b>{r.action}</b>",
                        tag=f"{r.rule_id} · {r.name} · {r.severity} severity")
        signals = risk_signals(row, avg_rate)
        if signals:
            chart_title("Other warning signs the model noticed")
            st.markdown("\n".join(f"- {s}" for s in signals))
        if not reasons and not signals:
            st.markdown("No rule failed and no single warning sign stands out. The model's score comes from "
                        "the overall combination of the claim's features.")
    with i2, card("score"):
        color = TIER_COLORS[row.risk_tier]
        st.markdown(
            f'<p class="chart-sub" style="margin:0">PayGuard risk score</p>'
            f'<p style="font-family:Space Grotesk,Inter,sans-serif;font-size:4rem;font-weight:700;margin:0;'
            f'color:{color};line-height:1.1">{row.risk_score}<span style="font-size:1.4rem;color:var(--muted)">'
            f" / 100</span></p>"
            f'<p style="font-size:1.05rem;margin:.2rem 0 1rem 0">{tier_html(row.risk_tier)} <b>{row.risk_tier} '
            f"risk</b></p>", unsafe_allow_html=True)
        st.progress(int(row.risk_score))
        insight(f"There is roughly a <b>{row.risk_prob:.0%}</b> chance this claim is wrong. If it is paid as "
                f"billed, the expected loss is <b>{fmt_currency(row.expected_loss)}</b>.",
                tag="In plain English")
        insight(f"<b>{row.recommended_action}</b>", tag="Recommended next step")
        st.caption("PayGuard recommends; a person decides. For an AI explanation, open the AI Risk page.")

# ------------------------------------------------------------------ can we trust it?
section("Can we trust the risk score?")
cap = pd.DataFrame(m["capture"])
cap["label"] = cap.review_share.map(lambda s: f"Review top {s:.0%}")
cap["random"] = cap.review_share
v1, v2 = st.columns([1.2, 1], gap="medium")
with v1, card("capture"):
    chart_title("Share of wrong claims caught, by how many claims reviewers check",
                f"Test on {m['valid_rows']:,} claims from {m['valid_period'][0]:%b}–{m['valid_period'][1]:%b %Y} "
                "that the model never saw during training")
    st.plotly_chart(capture_chart(cap), width="stretch", config=PLOTLY_CONFIG)
    c10 = cap[cap.review_share == 0.10].iloc[0]
    insight(f"If reviewers check only the <b>10%</b> of claims PayGuard ranks riskiest, they catch "
            f"<b>{c10.recall:.0%}</b> of the wrong claims and <b>{c10.dollar_recall:.0%}</b> of the wrong dollars. "
            f"Picking at random would catch about 10%. Each reviewed claim is "
            f"<b>{c10.lift:.0f}×</b> more likely to be a real problem.")
with v2:
    if "queue_hold" in m:
        qh = m["queue_hold"]
        insight(f"We hid the true answers for the {len(queue):,} pending claims and checked afterwards. "
                f"Holding the <b>{qh['held']}</b> Critical/High claims ({qh['held_share']:.0%} of the queue) "
                f"catches <b>{qh['caught']} of {qh['total_bad']}</b> truly wrong claims, worth "
                f"<b>{fmt_currency(qh['dollars_caught'])} of {fmt_currency(qh['dollars_bad'])}</b>. "
                f"<b>{qh['precision']:.0%}</b> of held claims really are wrong, against "
                f"{avg_rate:.0%} at random.", tag="Tested on the live queue")
    ro = m["rules_only"]
    insight(f"Rules alone flag <b>{ro['flagged_share']:.0%}</b> of claims, but only <b>{ro['precision']:.0%}</b> "
            f"of those are truly wrong. The model keeps what the rules catch and puts the real problems at the "
            f"top, so reviewers waste less time on clean claims.", tag="Rules vs rules + model")
    insight("The data is synthetic, so the patterns are cleaner than real claims and real-world accuracy would "
            "be lower. The method is the one payers actually use: train on reviewed history, test on later "
            "months, and keep a human in the loop.", tag="Honest caveat")

with card("importance"):
    chart_title("What the model pays most attention to",
                "How much accuracy drops when each piece of information is hidden from the model")
    top = importance[importance.importance > 0].head(8).copy()
    top["pct"] = top.importance / top.importance.sum()
    st.plotly_chart(hbar(top, "label", "pct", fmt=".0%", text_fmt=lambda v: f"{v:.0%}"),
                    width="stretch", config=PLOTLY_CONFIG)
    insight(f"The model leans most on <b>{top.iloc[0].label.lower()}</b>, then <b>{top.iloc[1].label.lower()}</b> "
            f"and <b>{top.iloc[2].label.lower()}</b>. That is reassuring: these are the same signals an "
            "experienced US claims auditor would check first.")

# ------------------------------------------------------------------ rule scorecard
section("Rule checks: what each one does and how reliable it is")
sc = rule_scorecard(scored)[["Rule", "Severity", "Right when it fires", "Pending claims flagged",
                              "Pending $ flagged", "Suggested action", "Historical hits", "What it checks"]]
st.dataframe(
    sc, hide_index=True, width="stretch",
    column_config={
        "Rule": st.column_config.TextColumn(width="medium"),
        "Severity": st.column_config.TextColumn(width="small"),
        "Suggested action": st.column_config.TextColumn(width="medium"),
        "What it checks": st.column_config.TextColumn(width="large"),
        "Pending $ flagged": st.column_config.NumberColumn(format="$%,.0f"),
        "Right when it fires": st.column_config.ProgressColumn(
            format="percent", min_value=0, max_value=1,
            help="Of past claims this rule flagged, the share that review confirmed were improper"),
    },
)
insight("Rules such as <b>duplicates</b>, <b>unit limits</b> and <b>unbundling</b> are almost always right. "
        "<b>Complex visit, simple diagnosis</b> is right only about 1 in 5 times, so it is a hint for a "
        "reviewer, not grounds to deny. This is why PayGuard never denies a claim automatically.")
