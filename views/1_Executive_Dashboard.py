"""Executive Dashboard — US health-plan payment integrity, explained in plain English."""
import pandas as pd
import streamlit as st

from modules.pipeline import get_scored
from modules.preprocessing import kpi_summary
from modules.risk_model import TIER_ACTION, TIER_ORDER
from utils.charts import CATEGORICAL, PLOTLY_CONFIG, STATUS, TIER_COLORS, benchmark_bars, hbar, trend_line, vbar
from utils.glossary import BENCHMARK_SOURCE, GLOSSARY, ISSUE_EXPLAINED, OUTCOME_EXPLAINED, US_BENCHMARKS
from utils.helpers import fmt_currency
from utils.theme import CLAIM_FLOW_HTML, card, chart_title, explain_on, explainer, insight, page_header, section


claims = get_scored()["scored"]

page_header("Executive Dashboard",
            "How much a US health plan is paying out, how much of it is at risk of being paid wrongly, "
            "and where the problems come from",
            badge=f"Data through {claims.submission_date.max():%d %b %Y} · synthetic US health-plan claims")

# ------------------------------------------------------------------ what am I looking at?
explainer(
    '<div class="explainer"><h4>What you are looking at</h4>'
    "In the US, when a patient is treated, the doctor or hospital sends a <b>claim</b> (a bill) to the patient's "
    "<b>health plan</b>: a private insurer, Medicare Advantage or Medicaid. Nationally, roughly <b>6 in every "
    "100 dollars</b> the government pays out through Medicare and Medicaid are paid improperly: duplicated, "
    "over-coded or missing paperwork. This dashboard shows the same picture for one health plan's claims. "
    "It covers how much is being paid, how much was paid wrongly, which mistakes cost the most, and how much "
    "money is waiting in the queue that PayGuard checks <b>before</b> it is paid."
    f"{CLAIM_FLOW_HTML}</div>",
    unsafe_allow_html=True,
)
with st.expander(":material/menu_book: Jargon buster: US healthcare terms used on this page"):
    cols = st.columns(2, gap="large")
    for i, (term, meaning) in enumerate(GLOSSARY.items()):
        cols[i % 2].markdown(f"**{term}** — {meaning}")

# ------------------------------------------------------------------ filters (one row)
section("Filter the data")
months = sorted(claims.submission_month.unique())
f1, f2, f3 = st.columns([2.2, 1.4, 1.4], gap="medium")
with f1:
    start, end = st.select_slider("Period (month the claim was received)", options=months,
                                  value=(months[0], months[-1]),
                                  format_func=lambda m: pd.Timestamp(m).strftime("%b %Y"))
with f2:
    plans = st.multiselect("Plan type", sorted(claims.plan_type.unique()), placeholder="All plans",
                           help="Commercial = private/employer insurance · Medicare Advantage = private "
                                "Medicare plans for 65+ · Medicaid = low-income coverage")
with f3:
    ctypes = st.multiselect("Claim type", sorted(claims.claim_type.unique()), placeholder="All claim types",
                            help="Professional = doctor's bill · Institutional = hospital or facility bill "
                                 "(Inpatient = overnight stay, Outpatient = same-day)")

df = claims[claims.submission_month.between(start, end)]
if plans:
    df = df[df.plan_type.isin(plans)]
if ctypes:
    df = df[df.claim_type.isin(ctypes)]
if df.empty:
    st.warning("No claims match these filters. Widen the period or clear a filter.")
    st.stop()

k = kpi_summary(df)
hist = df[~df.is_pending].copy()
hist["imp_dollars"] = hist.allowed_amount * hist.is_improper
queue = df[df.is_pending]

# ------------------------------------------------------------------ KPI tiles
section("The headline numbers")
c = st.columns(5, gap="small")
tile = dict(delta_color="off", delta_arrow="off")
c[0].metric("Claims", f"{k['total_claims']:,}", f"from {k['providers']} providers", **tile,
            help="Number of bills received from doctors, hospitals, labs and suppliers in the selected period.")
c[1].metric("Allowed amount", fmt_currency(k["total_allowed"]), f"Billed {fmt_currency(k['total_billed'])}",
            **tile, help="What the plan owes under its contracted prices. Providers 'bill' a much higher list "
                         "price; the 'allowed' amount is the real money at stake.")
c[2].metric("Improper rate", f"{k['improper_rate']:.1%}", "of resolved claims", **tile,
            help="Share of already-reviewed claims that turned out to be wrong (duplicate, over-coded, "
                 "missing records, etc.). US Medicare/Medicaid average ≈ 6.1–6.6% (CMS, FY 2025).")
c[3].metric("Improper $", fmt_currency(k["improper_dollars"]), f"{int(hist.is_improper.sum()):,} claims",
            **tile, help="Allowed dollars on claims that were found to be improper after review.")
c[4].metric("Waiting for review", fmt_currency(k["queue_exposure"]), f"{k['queue_claims']:,} claims",
            **tile, help="Recent claims not yet paid. This is the money PayGuard can still protect by catching "
                         "errors before payment.")

# ------------------------------------------------------------------ plain-English verdict
top_issue = (hist[hist.is_improper == 1].groupby("issue_type").imp_dollars.sum()
             .sort_values(ascending=False))
top_share = top_issue.iloc[0] / top_issue.sum() if len(top_issue) else 0
expected_queue_loss = k["queue_exposure"] * k["improper_rate"]
markup = k["total_billed"] / k["total_allowed"] if k["total_allowed"] else 0
if explain_on():
  st.markdown(
    '<div class="verdict">'
    f'<div class="v"><span class="k">In one line</span>Out of every <b>$100</b> this plan paid, about '
    f'<b>${k["improper_rate"] * 100:.2f}</b> should not have been paid. The US national average for Medicare '
    f'and Medicaid is roughly <b>$6.10–$6.55</b>.</div>'
    f'<div class="v"><span class="k">Biggest problem</span><b>{top_issue.index[0] if len(top_issue) else "—"}</b> '
    f'({ISSUE_EXPLAINED.get(top_issue.index[0], "") if len(top_issue) else ""}) accounts for '
    f'<b>{top_share:.0%}</b> of the money paid wrongly.</div>'
    f'<div class="v"><span class="k">What is at stake now</span>If the same error rate holds, about '
    f'<b>{fmt_currency(expected_queue_loss)}</b> of the {fmt_currency(k["queue_exposure"])} waiting for review '
    f'would be paid wrongly unless it is caught before payment.</div>'
    f'<div class="v"><span class="k">Billed vs paid</span>Providers billed <b>{markup:.1f}×</b> what the plan '
    f'actually owes. That is normal in the US, because list prices are far above negotiated rates.</div>'
    "</div>",
    unsafe_allow_html=True,
)

# ------------------------------------------------------------------ benchmark vs US
section("How does this compare with the US national rate?")
bm = (hist.groupby("plan_type").agg(ours=("is_improper", "mean"), n=("claim_id", "count")).reset_index())
bm["bench"] = bm.plan_type.map(lambda p: US_BENCHMARKS[p][0])
bm["note"] = bm.plan_type.map(lambda p: US_BENCHMARKS[p][1])
b1, b2 = st.columns([1.5, 1], gap="medium") if explain_on() else (st.container(), st.container())
with b1, card("bench"):
    chart_title("Improper payment rate by plan type vs US benchmark",
                "Round dot = this plan · diamond = official US rate (CMS, FY 2025) · the line shows the gap")
    st.plotly_chart(benchmark_bars(bm, "plan_type", "ours", "bench", "note"), width="stretch",
                    config=PLOTLY_CONFIG)
with b2:
    worst = bm.assign(gap=bm.ours - bm.bench).sort_values("gap", ascending=False).iloc[0]
    above = bm[bm.ours > bm.bench].plan_type.tolist()
    insight(
        (f"<b>{', '.join(above)}</b> {'is' if len(above) == 1 else 'are'} running above the national rate. "
         if above else "Every plan type is at or below the national rate. ")
        + f"The largest gap is <b>{worst.plan_type}</b>: {worst.ours:.2%} here vs {worst.bench:.2%} nationally. "
          "A rate above the benchmark suggests that segment deserves closer pre-payment checks.")
    insight("Commercial (private) plans have no published federal rate, so the Medicare fee-for-service "
            "rate (6.55%) is shown as a reference point.", tag="Note")
    st.caption(f"Source: {BENCHMARK_SOURCE}")

# ------------------------------------------------------------------ trends
section("Is it getting better or worse? (monthly trends)")
monthly = (df.groupby("submission_month")
           .agg(claims=("claim_id", "count"), allowed=("allowed_amount", "sum"),
                lag=("submission_lag_days", "mean")).reset_index())
hist_m = hist.groupby("submission_month").agg(rate=("is_improper", "mean")).reset_index()
hist_m["rate"] *= 100

t1, t2 = st.columns(2, gap="medium")
with t1, card("exposure"):
    chart_title("Money the plan owes each month", "Allowed amount on claims received that month")
    st.plotly_chart(trend_line(monthly, "submission_month", "allowed", "Allowed"), width="stretch",
                    config=PLOTLY_CONFIG)
    avg, last = monthly.allowed.mean(), monthly.allowed.iloc[-1]
    insight(f"The plan owes about <b>{fmt_currency(avg)}</b> a month on average. The latest month is "
            f"<b>{fmt_currency(last)}</b> ({(last / avg - 1):+.0%} vs average). A sudden jump would be a "
            "reason to check for unusual billing.")
with t2, card("rate"):
    chart_title("Share of claims paid wrongly each month", "Improper rate among claims already reviewed")
    st.plotly_chart(trend_line(hist_m, "submission_month", "rate", "Improper rate", fmt=".1f",
                               color=CATEGORICAL[4], y_suffix="%"), width="stretch", config=PLOTLY_CONFIG)
    hi = hist_m.loc[hist_m.rate.idxmax()]
    insight(f"The rate moves between <b>{hist_m.rate.min():.1f}%</b> and <b>{hist_m.rate.max():.1f}%</b>, "
            f"peaking in <b>{hi.submission_month:%b %Y}</b>. It stays close to the ~6% US norm, so there is no "
            "runaway problem, but each point above it is avoidable spend.")

t3, t4 = st.columns(2, gap="medium")
with t3, card("volume"):
    chart_title("Number of claims each month", "Bills received from providers")
    st.plotly_chart(trend_line(monthly, "submission_month", "claims", "Claims", fmt=",.0f",
                               color=CATEGORICAL[0]), width="stretch", config=PLOTLY_CONFIG)
    insight(f"Around <b>{monthly.claims.mean():,.0f}</b> claims arrive each month. Steady volume means "
            "reviewers can plan capacity, which is why scoring claims by risk (step 4) matters: no team can "
            "check every one by hand.")
with t4, card("lag"):
    chart_title("How long providers take to bill", "Average days between treatment and the claim arriving")
    st.plotly_chart(trend_line(monthly, "submission_month", "lag", "Avg days", fmt=".1f",
                               color=CATEGORICAL[2], y_suffix=" d"), width="stretch", config=PLOTLY_CONFIG)
    late = (df.submission_lag_days > 30).mean()
    insight(f"Providers bill about <b>{df.submission_lag_days.mean():.0f} days</b> after treatment. "
            f"<b>{late:.0%}</b> of claims arrive more than 30 days later. Very late claims, especially "
            "repeats of earlier bills, are a classic sign of duplicates.")

# ------------------------------------------------------------------ where the money goes wrong
section("Where does the money go wrong?")
r1, r2 = st.columns([1.15, 1], gap="medium")
with r1, card("issues"):
    chart_title("Money paid wrongly, by type of mistake", "Allowed dollars on improper claims · hover for detail")
    by_issue = (hist[hist.is_improper == 1].groupby("issue_type")
                .agg(dollars=("allowed_amount", "sum"), n=("claim_id", "count")).reset_index())
    by_issue["label"] = by_issue.issue_type
    by_issue["info"] = by_issue.apply(
        lambda r: f"{ISSUE_EXPLAINED.get(r.issue_type, '')}<br>{r.n:,} claims", axis=1)
    st.plotly_chart(hbar(by_issue, "label", "dollars", text_fmt=fmt_currency, hover_extra="info"),
                    width="stretch", config=PLOTLY_CONFIG)
    top2 = by_issue.nlargest(2, "dollars")
    insight(f"<b>{top2.iloc[0].issue_type}</b> and <b>{top2.iloc[1].issue_type}</b> together make up "
            f"<b>{top2.dollars.sum() / by_issue.dollars.sum():.0%}</b> of the wrongly paid dollars. These are "
            "mostly <b>preventable with automatic checks</b> before payment, without accusing anyone of fraud.")
with r2, card("outcomes"):
    chart_title("What happened to each claim", "Number of claims by review outcome")
    order = ["Paid", "Adjusted", "Denied", "Pending"]
    outc = df.review_outcome.value_counts().reindex(order).fillna(0).reset_index()
    outc.columns = ["outcome", "n"]
    outc["outcome"] = outc.outcome.map(lambda o: f"{o}<br><sub>{OUTCOME_EXPLAINED[o]}</sub>")
    colors = [STATUS["good"], STATUS["warning"], STATUS["critical"], STATUS["neutral"]]
    st.plotly_chart(vbar(outc, "outcome", "n", fmt=",.0f", colors=colors, text_fmt=lambda v: f"{v:,.0f}"),
                    width="stretch", config=PLOTLY_CONFIG)
    paid_share = (df.review_outcome == "Paid").mean()
    insight(f"<b>{paid_share:.0%}</b> of claims are paid exactly as billed. The goal is not to deny more; it "
            "is to find the small share that is wrong <b>before</b> paying, so honest providers are paid "
            "quickly and errors never leave the building.")

p1, p2 = st.columns([1.15, 1], gap="medium")
with p1, card("providers"):
    chart_title("Providers with the most money paid wrongly", "Top 10 by improper dollars · hover for their error rate")
    prov = (hist.groupby(["provider_id", "provider_name", "provider_type"])
            .agg(dollars=("imp_dollars", "sum"), rate=("is_improper", "mean"), n=("claim_id", "count"))
            .reset_index().nlargest(10, "dollars"))
    prov["label"] = prov.provider_name.str.slice(0, 30)
    prov["info"] = prov.apply(lambda r: f"{r.provider_type}<br>{r.rate:.0%} of their claims improper · "
                                        f"{r.n:,} claims", axis=1)
    st.plotly_chart(hbar(prov, "label", "dollars", text_fmt=fmt_currency, hover_extra="info",
                         colors=CATEGORICAL[1]), width="stretch", config=PLOTLY_CONFIG)
    share10 = prov.dollars.sum() / hist.imp_dollars.sum()
    worst_rate = prov.loc[prov.rate.idxmax()]
    insight(f"Just <b>10 of {hist.provider_id.nunique()}</b> providers account for <b>{share10:.0%}</b> of "
            f"wrongly paid dollars. <b>{worst_rate.provider_name}</b> has <b>{worst_rate.rate:.0%}</b> of its "
            f"claims found improper, about <b>{worst_rate.rate / k['improper_rate']:.0f}×</b> the plan average. "
            "Focusing reviews on a few outliers gives the most "
            "return.")
with p2, card("queue"):
    chart_title("Money waiting for review, by type of service", "Pending claims · allowed dollars")
    if queue.empty:
        st.caption("No pending claims in the selected period.")
    else:
        q = queue.groupby("procedure_category").agg(dollars=("allowed_amount", "sum"),
                                                    n=("claim_id", "count")).reset_index()
        q["info"] = q.n.map(lambda v: f"{v:,} pending claims")
        st.plotly_chart(hbar(q, "procedure_category", "dollars", text_fmt=fmt_currency, hover_extra="info",
                             colors=CATEGORICAL[0]), width="stretch", config=PLOTLY_CONFIG)
        top_q = q.nlargest(2, "dollars")
        insight(f"<b>{top_q.iloc[0].procedure_category}</b> and <b>{top_q.iloc[1].procedure_category}</b> hold "
                f"<b>{top_q.dollars.sum() / q.dollars.sum():.0%}</b> of the money awaiting review. A few "
                "high-cost hospital stays and surgeries matter more than hundreds of small lab bills, so these "
                "should be checked first.")

# ------------------------------------------------------------------ risk of the pending queue
section("How risky is the money waiting to be paid?")
if not queue.empty:
    k1, k2 = st.columns([1.15, 1], gap="medium")
    with k1, card("queue_tiers"):
        chart_title("Money waiting for review, by risk tier",
                    "Pending claims scored by PayGuard's rule checks and risk model")
        qt = (queue.groupby("risk_tier").agg(dollars=("allowed_amount", "sum"), n=("claim_id", "count"))
              .reindex(TIER_ORDER).fillna(0).reset_index())
        qt["info"] = qt.apply(lambda r: f"{int(r.n):,} claims · {TIER_ACTION[r.risk_tier]}", axis=1)
        fig = vbar(qt, "risk_tier", "dollars", colors=[TIER_COLORS[t] for t in qt.risk_tier],
                   text_fmt=fmt_currency)
        fig.data[0].customdata = qt["info"]
        fig.data[0].hovertemplate = "<b>%{x}</b><br>%{y:$,.0f}<br>%{customdata}<extra></extra>"
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)
    with k2:
        held_q = queue[queue.risk_tier.isin(["Critical", "High"])]
        insight(f"PayGuard recommends holding <b>{len(held_q)}</b> of {len(queue):,} pending claims "
                f"(<b>{fmt_currency(held_q.allowed_amount.sum())}</b>) for a person to check before payment. "
                f"Its estimate of the wrong payments inside them is <b>{fmt_currency(held_q.expected_loss.sum())}</b>.")
        insight(f"The other <b>{1 - len(held_q) / len(queue):.0%}</b> of claims can be paid on time. Pre-payment "
                "review is about stopping the few bad payments, not slowing down the many good ones.",
                tag="Why this matters")
        try:
            st.page_link("views/2_PrePayment_Analytics.py", label="Open the review work queue", icon=":material/fact_check:")
        except Exception:  # page opened outside the app's navigation (e.g. in tests)
            pass

# ------------------------------------------------------------------ plan table
section("Summary by plan type")
plan_tbl = (df.groupby("plan_type")
            .agg(Claims=("claim_id", "count"), Billed=("billed_amount", "sum"),
                 Allowed=("allowed_amount", "sum"))
            .join(hist.groupby("plan_type").agg(**{"Improper rate": ("is_improper", "mean"),
                                                   "Improper $": ("imp_dollars", "sum")}))
            .reset_index().rename(columns={"plan_type": "Plan type"}))
plan_tbl["US benchmark"] = plan_tbl["Plan type"].map(lambda p: US_BENCHMARKS[p][0])
st.dataframe(
    plan_tbl, hide_index=True, width="stretch",
    column_config={
        "Claims": st.column_config.NumberColumn(format="localized"),
        "Billed": st.column_config.NumberColumn(format="$%,.0f", help="Providers' list price"),
        "Allowed": st.column_config.NumberColumn(format="$%,.0f", help="What the plan owes under contract"),
        "Improper rate": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=0.12,
                                                         help="Share of reviewed claims found improper"),
        "Improper $": st.column_config.NumberColumn(format="$%,.0f"),
        "US benchmark": st.column_config.NumberColumn(format="percent", help="CMS FY 2025 national rate"),
    },
)
st.caption("All claims, providers and members are synthetic. Benchmarks are real CMS figures.")
