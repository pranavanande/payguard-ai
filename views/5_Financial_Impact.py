"""Financial Impact & ROI: a simple pre-payment review simulator for one month's queue."""
import pandas as pd
import streamlit as st

from modules import roi_calculator as rc
from modules.pipeline import get_scored
from utils.charts import ACCENT, CATEGORICAL, NEUTRAL, PLOTLY_CONFIG, multi_line, vbar
from utils.helpers import fmt_currency
from utils.theme import card, chart_title, explainer, insight, mi, page_header, section

scored = get_scored()["scored"]
q = rc.load_truth(scored[scored.is_pending])

page_header("Financial Impact & ROI",
            "A payer can't review every claim. This simulator plays one month's pending claims against the true "
            "answers to show what each review strategy really catches, what it costs, and the return",
            badge=f"{len(q):,} pending claims · {fmt_currency(q.allowed_amount.sum())} · "
                  f"{int(q.is_wrong.sum())} truly wrong (hidden answer key)")

explainer(
    '<div class="explainer"><h4>How it works</h4>'
    "Every month, a health plan has a limited number of <b>coders</b> (who check coding and billing rules) and "
    "<b>nurses</b> (who check whether hospital stays, surgery, scans and equipment were medically necessary). "
    "You choose how many claims each team can review and <b>how to pick</b> which claims they look at. The "
    "simulator then reveals the hidden true answers for this month's queue and counts what the reviews would "
    "really have caught.</div>", unsafe_allow_html=True)

with st.expander(":material/mic: How to demo this in 60 seconds"):
    st.markdown(
        "1. **Leave the reviewers at 15 coder / 5 nurse reviews** (about one a day). Choose **PayGuard ranking**, "
        "then **Rules only**, then **Random sample**. Same team and same cost, very different savings.\n"
        "2. **Slide capacity up to 100 / 50.** Rules-only stops improving: it only sees what its rules were written "
        "for. PayGuard keeps finding problems the rules miss, such as missing documentation.\n"
        "3. **Point at 'Honest providers delayed'.** Better targeting also means fewer good claims held up.\n"
        "4. **Finish on the annual ROI**, and add that the data is synthetic, so the method matters more than the "
        "exact numbers.")

# ------------------------------------------------------------------ controls
section("Set up your review team")
c1, c2, c3 = st.columns([1.4, 1, 1], gap="medium")
strategy = c1.radio("How should reviewers pick claims?", list(rc.STRATEGIES), horizontal=False,
                    captions=list(rc.STRATEGIES.values()))
coder_n = c2.slider("Coder reviews per month", 0, 200, 15, step=5,
                    help="Claims your certified coders can review this month (≈ 1 a day = 20)")
nurse_n = c3.slider("Nurse reviews per month", 0, 100, 5, step=5,
                    help="Claims your nurses can review this month. Nurse reviews take longer because medical "
                         "records must be requested.")
with st.expander(":material/tune: Assumptions (editable)"):
    a1, a2, a3 = st.columns(3)
    coder_cost = a1.number_input("Cost per coder review ($)", 5, 200, 25, step=5)
    nurse_cost = a1.number_input("Cost per nurse review ($)", 10, 400, 60, step=5)
    accuracy = a2.slider("Reviewer accuracy", 50, 100, 90, step=5, format="%d%%",
                         help="Share of truly wrong claims a reviewer confirms") / 100
    overturn = a2.slider("Savings lost on appeal", 0, 50, 10, step=5, format="%d%%",
                         help="Share of savings later reversed when providers appeal") / 100
    platform = a3.number_input("PayGuard platform cost per year ($)", 0, 1_000_000, 60_000, step=10_000)
    st.caption("Money saved per caught claim: full amount for duplicates, missing authorization, unbundling, "
               "mismatches and missing documentation; 60% for excess units (paid up to the limit); 40% for "
               "upcoding (re-priced to the correct level).")

a = rc.Assumptions(coder_reviews=coder_n, nurse_reviews=nurse_n, coder_cost=coder_cost, nurse_cost=nurse_cost,
                   reviewer_accuracy=accuracy, overturn_rate=overturn, platform_cost_year=platform)
comp = rc.compare(q, a)
res = comp[comp.strategy == strategy].iloc[0]

# ------------------------------------------------------------------ results
section(f"This month with “{strategy}”")
tile = dict(delta_color="off", delta_arrow="off")
k = st.columns(5, gap="small")
k[0].metric("Claims reviewed", f"{res.reviewed}", f"{res.coder_reviews} coder · {res.nurse_reviews} nurse", **tile)
k[1].metric("Wrong claims caught", f"{res.wrong_found} of {res.wrong_total}", f"hit rate {res.hit_rate:.0%}", **tile,
            help="Hit rate = share of reviewed claims that really were wrong")
k[2].metric("Money prevented", fmt_currency(res.dollars_prevented),
            f"of {fmt_currency(res.dollars_wrong_total)} at stake", **tile,
            help="After reviewer accuracy and appeal reversals")
k[3].metric("Review cost", fmt_currency(res.review_cost), "staff time", **tile)
k[4].metric("Return per $1", f"${res.return_per_dollar:,.1f}" if res.review_cost else "–", "of review spend", **tile)

if res.reviewed == 0:
    insight("No reviewers, no reviews. Every claim is paid as billed, including the wrong ones.", tag="Result")
elif res.net_benefit > 0:
    insight(f"Reviewing <b>{res.reviewed}</b> claims ({res.reviewed / len(q):.0%} of the queue) stops "
            f"<b>{fmt_currency(res.dollars_prevented)}</b> of wrong payments for "
            f"<b>{fmt_currency(res.review_cost)}</b> of staff time: <b>${res.return_per_dollar:,.1f}</b> back for "
            f"every $1 spent. <b>{res.honest_delayed}</b> honest claims were held for about "
            f"{res.honest_delay_days:.0f} days while they were checked.", tag="In plain English")
else:
    insight(f"This strategy costs more than it saves: <b>{fmt_currency(res.review_cost)}</b> of reviews to stop "
            f"<b>{fmt_currency(res.dollars_prevented)}</b>. Reviewing the wrong claims is worse than not reviewing.",
            tag="In plain English", icon=mi("warning"))

# ------------------------------------------------------------------ comparison
section("Same team, three strategies")
s1, s2 = st.columns([1, 1.25], gap="medium")
with s1, card("compare"):
    chart_title("Money prevented this month", "Same reviewers and same cost, only the choice of claims differs")
    colors = [ACCENT if s == strategy else NEUTRAL for s in comp.strategy]
    st.plotly_chart(vbar(comp, "strategy", "dollars_prevented", colors=colors, text_fmt=fmt_currency),
                    width="stretch", config=PLOTLY_CONFIG)
    pg_, ro_ = comp.set_index("strategy").loc["PayGuard ranking"], comp.set_index("strategy").loc["Rules only"]
    if ro_.dollars_prevented > 0:
        ratio = pg_.dollars_prevented / ro_.dollars_prevented
        insight(f"With this team, PayGuard ranking prevents <b>{ratio:.1f}×</b> as much as rules-only "
                f"({fmt_currency(pg_.dollars_prevented)} vs {fmt_currency(ro_.dollars_prevented)})."
                + (" The gap is widest when reviewers are scarce." if ratio > 1.5 else
                   " With plenty of reviewers the strategies converge; the difference is in what is left over."))
with s2:
    view = comp[["strategy", "reviewed", "wrong_found", "hit_rate", "dollars_prevented", "review_cost",
                 "return_per_dollar", "honest_delayed"]]
    st.dataframe(view, hide_index=True, width="stretch", column_config={
        "strategy": "Strategy", "reviewed": "Reviewed", "wrong_found": "Wrong caught",
        "hit_rate": st.column_config.ProgressColumn("Hit rate", format="percent", min_value=0, max_value=1),
        "dollars_prevented": st.column_config.NumberColumn("Prevented", format="$%,.0f"),
        "review_cost": st.column_config.NumberColumn("Cost", format="$%,.0f"),
        "return_per_dollar": st.column_config.NumberColumn("Return per $1", format="$%.1f"),
        "honest_delayed": st.column_config.NumberColumn("Honest claims delayed",
                                                        help="Correct claims held up while being reviewed"),
    })
    insight("<b>Hit rate</b> is the number US payment-integrity teams watch most: of the claims we review, how many "
            "were really wrong? A low hit rate wastes reviewer time and delays honest providers.",
            tag="Why hit rate matters", icon=mi("ads_click"))

# ------------------------------------------------------------------ gain curve
section("What happens as you add reviewers?")
g = rc.gain_curve(q, a, max_reviews=300)
with card("gain"):
    chart_title("Money prevented as the number of reviews grows",
                "Each line picks claims in its own order; the dotted line is your current team size")
    st.plotly_chart(multi_line(g, "reviews", "prevented", "strategy",
                               {"PayGuard ranking": ACCENT, "Rules only": CATEGORICAL[1], "Random sample": "#94A3B8"},
                               "Claims reviewed this month", vline=coder_n + nurse_n, vline_label=" your team"),
                    width="stretch", config=PLOTLY_CONFIG)
    gi = g.pivot(index="reviews", columns="strategy", values="prevented")
    pg_plateau = gi["PayGuard ranking"].max()
    n90 = int(gi.index[gi["PayGuard ranking"] >= 0.9 * pg_plateau][0])
    insight(f"PayGuard reaches 90% of what's possible after about <b>{n90}</b> reviews "
            f"({n90 / len(q):.0%} of the queue). Rules-only levels off at "
            f"<b>{fmt_currency(gi['Rules only'].max())}</b>, because it never looks at claims its rules don't flag. "
            "That's the case for adding a model on top of the rules.")

# ------------------------------------------------------------------ annual
section("Over a full year")
yr = rc.annualise(res.to_dict(), a)
y = st.columns(4, gap="small")
y[0].metric("Wrong payments prevented", fmt_currency(yr["saved"]), "12 × this month", **tile)
y[1].metric("Review staff cost", fmt_currency(yr["staff_cost"]), "coders + nurses", **tile)
y[2].metric("Platform cost", fmt_currency(yr["platform_cost"]), "software & running", **tile)
y[3].metric("Net benefit", fmt_currency(yr["net"]), f"ROI {yr['roi']:.0%}" if yr["roi"] > -1 else "loss", **tile)
insight(f"At this team size and strategy, the program would return <b>{fmt_currency(yr['net'])}</b> a year after "
        f"all costs (ROI {yr['roi']:.0%}). This synthetic plan pays about "
        f"<b>{fmt_currency(scored.allowed_amount.sum() / 22 * 12)}</b> a year in claims; real US health plans pay "
        "hundreds of millions to billions, so the same hit-rate improvement scales accordingly.",
        tag="Bottom line", icon=mi("payments"))
st.caption("Simulation on synthetic data, one month annualised. Real programs also weigh provider relations, appeal "
           "workload and regulatory review deadlines.")
