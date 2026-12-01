import streamlit as st

from utils.theme import apply_theme, sync_native_theme

st.set_page_config(page_title="PayGuard AI", page_icon=":material/shield:", layout="wide")
sync_native_theme()   # keep Streamlit's own widgets in step with the Light/Dark switch
apply_theme()

# Top-right switches: Dark mode, and Explain mode (off = clean product view; on = all plain-English notes)
_, dark_col, toggle_col = st.columns([5.2, 0.9, 1.1])
dark_col.toggle(":material/dark_mode: Dark", key="dark_mode", help="Switch between light and dark mode")
toggle_col.toggle(":material/menu_book: Explain", key="explain_mode",
                  help="Show plain-English notes under every chart and the 'how it works' boxes")


def home():
    from modules import roi_calculator as rc
    from modules.pipeline import get_scored
    from utils.helpers import fmt_currency
    from utils.theme import CLAIM_FLOW_HTML, explainer, hero, mi

    res = get_scored()
    scored, m = res["scored"], res["metrics"]
    queue = scored[scored.is_pending]
    held = queue[queue.risk_tier.isin(["Critical", "High"])]
    a = rc.Assumptions()
    sim = rc.simulate(rc.load_truth(queue), "PayGuard ranking", a)
    yr = rc.annualise(sim, a)

    st.markdown('<div class="pg-badge"><span class="pg-dot"></span>PayGuard AI · pre-payment integrity for US '
                "health plans</div>", unsafe_allow_html=True)
    hero("Projected net savings per year", fmt_currency(yr["net"]),
         "Stop wrong health-insurance payments <b>before</b> they go out. Rules, machine learning and AI "
         "explanations, with a human making every decision.",
         [(fmt_currency(held.allowed_amount.sum()), "on hold for review right now"),
          (f"{len(held)} of {len(queue):,}", "pending claims flagged"),
          (f"{m['queue_hold']['precision']:.0%}" if "queue_hold" in m else "–", "of flagged claims truly wrong"),
          (f"${sim['return_per_dollar']:.0f}", "back per $1 of review")])

    explainer('<div class="explainer"><h4>What PayGuard does</h4>'
              "US health plans pay billions in claims every year, and about 6% of government health spending is "
              "paid improperly. PayGuard checks each claim before it is paid, explains anything suspicious in "
              f"plain English, and leaves the final decision to a human reviewer.{CLAIM_FLOW_HTML}</div>")

    modules = [
        ("space_dashboard", "Executive Dashboard", "Spend, risk and trends vs the US benchmark", "views/1_Executive_Dashboard.py"),
        ("fact_check", "Pre-Payment Analytics", "Risk-scored review queue and claim inspector", "views/2_PrePayment_Analytics.py"),
        ("psychology", "AI Risk Intelligence", "Gemini explains flags, patterns and providers", "views/3_AI_Risk_Intelligence.py"),
        ("health_and_safety", "Value-Based Care", "Hospital cost vs quality and bundled payments", "views/4_Value_Based_Care.py"),
        ("savings", "Financial Impact & ROI", "Review-team simulator: savings and ROI", "views/5_Financial_Impact.py"),
        ("forum", "AI Healthcare Analyst", "Ask the data questions in plain English", "views/6_AI_Healthcare_Analyst.py"),
    ]
    for row in (modules[:3], modules[3:]):
        cols = st.columns(3, gap="medium")
        for col, (icon, title, body, path) in zip(cols, row):
            with col:
                st.markdown(f'<div class="glass" style="padding:1.2rem 1.3rem .4rem 1.3rem;height:auto">'
                            f'<div class="icon">{mi(icon)}</div><h4>{title}</h4><p>{body}</p></div>',
                            unsafe_allow_html=True)
                st.page_link(path, label="Open", icon=":material/arrow_forward:")
        st.write("")


pages = [
    st.Page(home, title="Home", icon=":material/home:", default=True),
    st.Page("views/1_Executive_Dashboard.py", title="Dashboard", icon=":material/space_dashboard:"),
    st.Page("views/2_PrePayment_Analytics.py", title="Pre-Payment", icon=":material/fact_check:"),
    st.Page("views/3_AI_Risk_Intelligence.py", title="AI Risk", icon=":material/psychology:"),
    st.Page("views/4_Value_Based_Care.py", title="Value-Based Care", icon=":material/health_and_safety:"),
    st.Page("views/5_Financial_Impact.py", title="ROI Simulator", icon=":material/savings:"),
    st.Page("views/6_AI_Healthcare_Analyst.py", title="AI Analyst", icon=":material/forum:"),
]
st.navigation(pages, position="top").run()
