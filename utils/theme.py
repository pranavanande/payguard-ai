"""Futuristic glassmorphism theme for PayGuard AI. Call apply_theme() once in app.py."""
import streamlit as st

_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;700&family=Inter:wght@400;500;600&display=swap');

:root {
  --glass: rgba(255, 255, 255, 0.055);
  --glass-strong: rgba(255, 255, 255, 0.09);
  --glass-border: rgba(255, 255, 255, 0.13);
  --cyan: #22D3EE;
  --violet: #A78BFA;
  --blue: #3B82F6;
  --text: #E6EDF7;
  --muted: #94A3B8;
}

html, body, [class*="css"], .stMarkdown, p, li, label { font-family: 'Inter', sans-serif; }
h1, h2, h3, h4 { font-family: 'Space Grotesk', sans-serif !important; letter-spacing: -0.02em; }

/* ---------- animated aurora background ---------- */
.stApp {
  background: radial-gradient(ellipse at top, #0B1230 0%, #070B1A 55%, #04060F 100%);
  overflow: hidden;
}
.stApp::before, .stApp::after {
  content: ""; position: fixed; z-index: 0; pointer-events: none;
  width: 60vmax; height: 60vmax; border-radius: 50%;
  filter: blur(110px); opacity: 0.5;
  will-change: transform;  /* keep the glow on its own GPU layer so it doesn't repaint the page */
}
.stApp::before {
  background: radial-gradient(circle, var(--cyan) 0%, transparent 65%);
  top: -25vmax; left: -15vmax;
  animation: drift1 26s ease-in-out infinite alternate;
}
.stApp::after {
  background: radial-gradient(circle, var(--violet) 0%, transparent 65%);
  bottom: -30vmax; right: -20vmax;
  animation: drift2 32s ease-in-out infinite alternate;
}
@keyframes drift1 { to { transform: translate(18vmax, 12vmax) scale(1.15); } }
@keyframes drift2 { to { transform: translate(-16vmax, -10vmax) scale(1.1); } }

@media (prefers-reduced-motion: reduce) {
  .stApp::before, .stApp::after, .pg-dot { animation: none !important; }
}

/* subtle grid overlay */
[data-testid="stAppViewContainer"] {
  background-image:
    linear-gradient(rgba(255,255,255,0.025) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255,255,255,0.025) 1px, transparent 1px);
  background-size: 48px 48px;
  position: relative; z-index: 1;
}
[data-testid="stHeader"] { background: transparent; }

/* ---------- glass sidebar ---------- */
[data-testid="stSidebar"] {
  background: rgba(10, 16, 38, 0.45) !important;
  backdrop-filter: blur(22px) saturate(140%);
  -webkit-backdrop-filter: blur(22px) saturate(140%);
  border-right: 1px solid var(--glass-border);
}
[data-testid="stSidebarNav"] a, [data-testid="stSidebarNavLink"] {
  border-radius: 12px; transition: all .2s ease;
}
[data-testid="stSidebarNavLink"]:hover { background: var(--glass-strong) !important; }
[data-testid="stSidebarNavLink"][aria-current="page"] {
  background: linear-gradient(90deg, rgba(34,211,238,0.18), rgba(167,139,250,0.12)) !important;
  border: 1px solid rgba(34,211,238,0.35);
  box-shadow: 0 0 18px rgba(34,211,238,0.18);
}

/* ---------- gradient headings ---------- */
.pg-title {
  font-family: 'Space Grotesk', sans-serif; font-weight: 700;
  font-size: clamp(2rem, 3.6vw, 2.9rem); line-height: 1.1; margin: 0; display: inline-block; padding-bottom: .1em;
  background: linear-gradient(92deg, #FFFFFF 0%, var(--cyan) 45%, var(--violet) 100%);
  -webkit-background-clip: text !important; background-clip: text !important;
  -webkit-text-fill-color: transparent !important; color: transparent !important;
  filter: drop-shadow(0 0 24px rgba(34,211,238,0.25));
}
.pg-sub { color: var(--muted); font-size: 1rem; margin-top: .35rem; max-width: 60rem; }
.pg-badge {
  display: inline-flex; align-items: center; gap: .45rem;
  padding: .3rem .8rem; border-radius: 999px; font-size: .78rem; font-weight: 600;
  color: var(--cyan); background: rgba(34,211,238,0.08);
  border: 1px solid rgba(34,211,238,0.3); margin-bottom: 1rem;
}
.pg-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--cyan);
  box-shadow: 0 0 10px var(--cyan); animation: pulse 2s infinite; }
@keyframes pulse { 50% { opacity: .35; } }

/* ---------- glass cards ---------- */
.glass, [data-testid="stMetric"], [data-testid="stExpander"], [data-testid="stAlert"] > div {
  background: var(--glass) !important;
  border: 1px solid var(--glass-border) !important;
  border-radius: 18px !important;
  backdrop-filter: blur(18px) saturate(140%);
  -webkit-backdrop-filter: blur(18px) saturate(140%);
  box-shadow: 0 8px 32px rgba(0,0,0,0.35), inset 0 1px 0 rgba(255,255,255,0.06);
}
.glass { padding: 1.3rem 1.4rem; height: 100%; transition: transform .25s ease, border-color .25s ease, box-shadow .25s ease; }
.glass:hover {
  transform: translateY(-4px);
  border-color: rgba(34,211,238,0.45) !important;
  box-shadow: 0 12px 40px rgba(34,211,238,0.15), inset 0 1px 0 rgba(255,255,255,0.08);
}
.glass .icon { font-size: 1.5rem; margin-bottom: .6rem; }
.glass h4 { margin: 0 0 .35rem 0; font-size: 1.08rem; color: var(--text); }
.glass p { margin: 0; color: var(--muted); font-size: .92rem; line-height: 1.5; }
.glass .num { font-family: 'Space Grotesk', sans-serif; color: rgba(255,255,255,0.18); font-size: .8rem; float: right; }

[data-testid="stMetric"] { padding: 1rem 1.2rem; }
[data-testid="stMetricLabel"] p { color: var(--muted) !important; font-size: .82rem !important;
  text-transform: uppercase; letter-spacing: .06em; }
[data-testid="stMetricValue"] { color: #FFFFFF; font-size: clamp(1.5rem, 2.4vw, 2.3rem) !important; font-weight: 700; }
[data-testid="stMetricValue"] > div, [data-testid="stMetricLabel"] p, [data-testid="stMetricDelta"] div {
  overflow: visible !important; text-overflow: clip !important; white-space: normal !important; }

/* bordered containers become glass panels (used for chart cards) */
[class*="st-key-glass_"] {
  padding: 1.1rem 1.2rem 1rem 1.2rem !important;
  background: var(--glass); border-radius: 18px !important;
  border: 1px solid var(--glass-border) !important;
  backdrop-filter: blur(18px) saturate(140%); -webkit-backdrop-filter: blur(18px) saturate(140%);
  box-shadow: 0 8px 32px rgba(0,0,0,0.30), inset 0 1px 0 rgba(255,255,255,0.05);
}
.chart-title { font-family: 'Space Grotesk', sans-serif; font-size: 1.02rem; font-weight: 600;
  color: var(--text); margin: 0; }
.chart-sub { color: var(--muted); font-size: .82rem; margin: .1rem 0 .4rem 0; }
.section-label { font-family: 'Space Grotesk', 'Inter', sans-serif; color: var(--cyan); font-size: .78rem; letter-spacing: .14em;
  text-transform: uppercase; margin: 1.6rem 0 .6rem 0; }
[data-testid="stMetricValue"] { font-family: 'Space Grotesk', sans-serif; }

.pg-banner {
  margin-top: 1.6rem; padding: 1.1rem 1.4rem; border-radius: 16px;
  background: linear-gradient(90deg, rgba(34,211,238,0.10), rgba(167,139,250,0.10));
  border: 1px solid rgba(34,211,238,0.25); color: var(--text);
  backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px);
}
.pg-banner b { color: var(--cyan); }

/* ---------- top navigation bar (product look) ---------- */
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"] { display: none !important; }
[data-testid="stHeader"] {
  background: rgba(7, 11, 26, 0.72) !important; backdrop-filter: blur(18px) saturate(140%);
  -webkit-backdrop-filter: blur(18px) saturate(140%); border-bottom: 1px solid var(--glass-border);
  height: 3.6rem;
}
[data-testid="stHeader"] a, [data-testid="stHeader"] [role="link"], [data-testid="stTopNavLink"] {
  border-radius: 10px !important; font-weight: 500;
}
[data-testid="stTopNavLink"][aria-current="page"], [data-testid="stHeader"] a[aria-current="page"] {
  background: linear-gradient(90deg, rgba(34,211,238,0.20), rgba(167,139,250,0.14)) !important;
  box-shadow: inset 0 0 0 1px rgba(34,211,238,0.45);
}
.block-container { padding-top: 4.4rem !important; }
.st-key-explain_mode, .st-key-dark_mode { margin-bottom: -2.6rem; position: relative; z-index: 5; }

/* ---------- hero ---------- */
.hero { padding: 2.2rem 2.2rem 1.6rem 2.2rem; border-radius: 24px; margin: .4rem 0 1.4rem 0;
  background: radial-gradient(ellipse at top left, rgba(34,211,238,0.16), transparent 55%),
              radial-gradient(ellipse at bottom right, rgba(167,139,250,0.16), transparent 55%), var(--glass);
  border: 1px solid var(--glass-border); backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px); }
.hero .hk { color: var(--cyan); font-size: .8rem; letter-spacing: .16em; text-transform: uppercase; font-weight: 600; }
.hero .hn { font-family: 'Space Grotesk', 'Inter', sans-serif; font-weight: 700; line-height: 1;
  font-size: clamp(3.2rem, 8vw, 6rem); margin: .5rem 0 .4rem 0; display: inline-block;
  background: linear-gradient(92deg, #FFFFFF 0%, var(--cyan) 50%, var(--violet) 100%);
  -webkit-background-clip: text; background-clip: text; -webkit-text-fill-color: transparent; color: transparent; }
.hero .hc { color: var(--text); font-size: 1.1rem; max-width: 46rem; }
.hero .hstrip { display: flex; flex-wrap: wrap; gap: 2.4rem; margin-top: 1.6rem; padding-top: 1.2rem;
  border-top: 1px solid var(--glass-border); }
.hero .hv { font-family: 'Space Grotesk', 'Inter', sans-serif; font-size: 1.9rem; font-weight: 700; color: #fff; }
.hero .hl { color: var(--muted); font-size: .85rem; margin-top: .1rem; }

/* plain-English explainers */
.insight { margin: .2rem 0 .4rem 0; padding: .7rem .9rem; border-radius: 12px; font-size: .9rem;
  line-height: 1.5; color: var(--text); background: rgba(34,211,238,0.06);
  border-left: 3px solid var(--cyan); }
.insight b { color: #FFFFFF; }
.insight .tag { color: var(--cyan); font-weight: 600; font-size: .74rem; letter-spacing: .08em;
  text-transform: uppercase; display: block; margin-bottom: .15rem; }
.explainer { padding: 1.2rem 1.4rem; border-radius: 18px; background: var(--glass);
  border: 1px solid var(--glass-border); backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px);
  color: var(--text); line-height: 1.6; font-size: .95rem; }
.explainer h4 { margin: 0 0 .4rem 0; font-size: 1.05rem; }
.flow { display: flex; gap: .6rem; align-items: stretch; flex-wrap: wrap; margin-top: .9rem; }
.flow .step { flex: 1 1 150px; padding: .75rem .85rem; border-radius: 14px; background: rgba(255,255,255,0.04);
  border: 1px solid var(--glass-border); font-size: .84rem; color: var(--muted); }
.flow .step b { display: block; color: var(--text); font-size: .9rem; margin-bottom: .15rem; }
.flow .step.hl { border-color: rgba(34,211,238,0.55); background: rgba(34,211,238,0.08);
  box-shadow: 0 0 18px rgba(34,211,238,0.15); }
.flow .arrow { align-self: center; color: var(--cyan); font-size: 1.1rem; }
.verdict { display: grid; grid-template-columns: repeat(auto-fit, minmax(205px, 1fr)); gap: .8rem; }
.verdict .v { padding: .9rem 1rem; border-radius: 14px; background: rgba(255,255,255,0.04);
  border: 1px solid var(--glass-border); font-size: .9rem; color: var(--text); line-height: 1.5; }
.verdict .v .k { display: block; font-size: .74rem; color: var(--cyan); letter-spacing: .08em;
  text-transform: uppercase; margin-bottom: .2rem; font-weight: 600; }

/* buttons & inputs */
.stButton > button {
  background: linear-gradient(90deg, rgba(34,211,238,0.2), rgba(167,139,250,0.2));
  border: 1px solid rgba(34,211,238,0.4); border-radius: 12px; color: var(--text);
  backdrop-filter: blur(10px);
}
.stButton > button:hover { border-color: var(--cyan); box-shadow: 0 0 20px rgba(34,211,238,0.3); }
[data-baseweb="input"], [data-baseweb="select"] > div, textarea {
  background: var(--glass) !important; border-radius: 12px !important;
}
</style>
"""


LIGHT_CSS = """
<style>
:root { --glass: #FFFFFF; --glass-strong: #F1F5F9; --glass-border: #E2E8F0;
  --cyan: #2563EB; --violet: #0D9488; --blue: #2563EB; --text: #0F172A; --muted: #475569; }
html, body, .stApp { font-size: 16.5px; }
.stApp { background: linear-gradient(160deg, #F4F8FF 0%, #EEF3FA 45%, #EFF8F6 100%) !important; color: #0F172A; }
.stApp::before { background: radial-gradient(circle, rgba(37,99,235,0.55) 0%, transparent 65%) !important; opacity: .28 !important; }
.stApp::after { background: radial-gradient(circle, rgba(13,148,136,0.55) 0%, transparent 65%) !important; opacity: .24 !important; }
[data-testid="stAppViewContainer"] { background-image:
    linear-gradient(rgba(15,23,42,0.025) 1px, transparent 1px),
    linear-gradient(90deg, rgba(15,23,42,0.025) 1px, transparent 1px) !important; }
p, li, label, .stMarkdown { color: #1E293B; }
[data-testid="stHeader"] { background: rgba(255,255,255,0.7) !important; backdrop-filter: blur(18px) saturate(160%);
  border-bottom: 1px solid #E2E8F0 !important; box-shadow: 0 1px 3px rgba(15,23,42,0.05); }
[data-testid="stTopNavLink"] span, [data-testid="stTopNavLink"] p { color: #334155 !important; }
[data-testid="stTopNavLink"][aria-current="page"] { background: #EFF6FF !important;
  box-shadow: inset 0 0 0 1px #BFDBFE !important; }
[data-testid="stTopNavLink"][aria-current="page"] p, [data-testid="stTopNavLink"][aria-current="page"] span { color: #1D4ED8 !important; }

/* frosted-glass cards on a light background */
.glass, [data-testid="stMetric"], [data-testid="stExpander"], [class*="st-key-glass_"], .explainer, .hero, .verdict .v {
  background: rgba(255,255,255,0.62) !important; border: 1px solid rgba(255,255,255,0.85) !important;
  backdrop-filter: blur(18px) saturate(160%) !important; -webkit-backdrop-filter: blur(18px) saturate(160%) !important;
  box-shadow: 0 1px 2px rgba(15,23,42,0.05), 0 10px 30px rgba(30,64,175,0.07),
              inset 0 0 0 1px rgba(226,232,240,0.6) !important; }
.glass:hover { border-color: #93C5FD !important; box-shadow: 0 8px 28px rgba(37,99,235,0.10) !important; }
.glass h4, .explainer h4, .chart-title { color: #0F172A !important; }
.glass p, .chart-sub { color: #475569 !important; }

.pg-title { background: none !important; -webkit-text-fill-color: #0F172A !important; color: #0F172A !important;
  filter: none !important; }
.pg-sub { color: #475569 !important; }
.pg-badge { color: #1D4ED8 !important; background: #EFF6FF !important; border-color: #BFDBFE !important; }
.pg-dot { background: #2563EB !important; box-shadow: none !important; }
.section-label { color: #1D4ED8 !important; font-weight: 600; }

[data-testid="stMetricLabel"] p { color: #475569 !important; }
[data-testid="stMetricValue"] { color: #0F172A !important; }
[data-testid="stMetricDelta"] { background: #F1F5F9 !important; color: #334155 !important; }

.insight { background: rgba(239,246,255,0.75) !important; backdrop-filter: blur(10px); border-left: 3px solid #2563EB !important; color: #0F172A !important; }
.insight .tag { color: #1D4ED8 !important; }
.insight b { color: #0F172A !important; }
.flow .step { background: rgba(248,250,252,0.7) !important; border-color: #E2E8F0 !important; color: #475569 !important; }
.flow .step b { color: #0F172A !important; }
.flow .step.hl { background: #EFF6FF !important; border-color: #93C5FD !important; box-shadow: none !important; }
.flow .arrow { color: #2563EB !important; }
.verdict .v { color: #1E293B !important; }
.verdict .v .k { color: #1D4ED8 !important; }

.hero { background: linear-gradient(135deg, rgba(255,255,255,0.75) 0%, rgba(239,246,255,0.62) 60%,
  rgba(236,253,248,0.6) 100%) !important; }
.hero .hk { color: #1D4ED8 !important; }
.hero .hn { background: linear-gradient(92deg, #1D4ED8 0%, #0D9488 100%) !important; -webkit-background-clip: text !important;
  background-clip: text !important; }
.hero .hc { color: #334155 !important; }
.hero .hstrip { border-top-color: #E2E8F0 !important; }
.hero .hv { color: #0F172A !important; }
.hero .hl { color: #475569 !important; }

.stButton > button { background: #FFFFFF !important; border: 1px solid #CBD5E1 !important; color: #0F172A !important; }
.stButton > button:hover { border-color: #2563EB !important; color: #1D4ED8 !important; box-shadow: none !important; }
.stButton > button[kind="primary"] { background: #2563EB !important; color: #FFFFFF !important; border-color: #2563EB !important; }
[data-baseweb="input"], [data-baseweb="select"] > div, textarea { background: #FFFFFF !important; }

</style>
"""


COMMON_CSS = """
<style>
[data-testid="stBottom"], [data-testid="stBottom"] > div, [data-testid="stBottomBlockContainer"] {
  background: transparent !important; }
.mi { font-family: 'Material Symbols Rounded'; font-weight: normal; font-style: normal; font-size: 1.35em;
  line-height: 1; vertical-align: -0.22em; display: inline-block; font-variation-settings: 'FILL' 0, 'wght' 500; }
.glass .icon .mi { font-size: 1.9rem; color: var(--cyan); background: rgba(37,99,235,0.10); border-radius: 12px; padding: .45rem; }
</style>
"""

# Streamlit's own widgets (tables, dropdowns, sliders) follow these settings; switched together with our CSS
NATIVE_THEME = {
    "light": {"base": "light", "primaryColor": "#2563EB", "backgroundColor": "#F5F7FB",
              "secondaryBackgroundColor": "#FFFFFF", "textColor": "#0F172A"},
    "dark": {"base": "dark", "primaryColor": "#22D3EE", "backgroundColor": "#070B1A",
             "secondaryBackgroundColor": "#111833", "textColor": "#E6EDF7"},
}


def is_dark() -> bool:
    return bool(st.session_state.get("dark_mode", False))


def sync_native_theme() -> None:
    """Point Streamlit's built-in theme at this session's choice. Streamlit sends its theme at the start of
    every run, so if it changed we rerun once to deliver it (call at the very top of app.py)."""
    from streamlit import config as _config
    want = NATIVE_THEME["dark" if is_dark() else "light"]
    if _config.get_option("theme.base") != want["base"]:
        for k, v in want.items():
            _config.set_option(f"theme.{k}", v)
        st.rerun()


def apply_theme() -> None:
    st.markdown(_CSS, unsafe_allow_html=True)          # dark frosted-glass design (base)
    if not is_dark():
        st.markdown(LIGHT_CSS, unsafe_allow_html=True)  # light frosted-glass overrides
    st.markdown(COMMON_CSS, unsafe_allow_html=True)


TIER_ICON_NAME = {"Critical": ("error", "#DC2626"), "High": ("warning", "#EA580C"),
                  "Medium": ("info", "#D97706"), "Low": ("check_circle", "#16A34A")}


def tier_html(tier: str) -> str:
    name, color = TIER_ICON_NAME.get(tier, ("help", "#64748B"))
    return mi(name, color)


def mi(name: str, color: str | None = None) -> str:
    """Material Symbols icon as inline HTML (the font ships with Streamlit)."""
    style = f' style="color:{color}"' if color else ""
    return f'<span class="mi"{style}>{name}</span>'



def page_header(title: str, subtitle: str = "", badge: str | None = None) -> None:
    badge_html = f'<div class="pg-badge"><span class="pg-dot"></span>{badge}</div>' if badge else ""
    st.markdown(
        f'{badge_html}<h1 class="pg-title">{title}</h1><p class="pg-sub">{subtitle}</p>',
        unsafe_allow_html=True,
    )


def card(key: str):
    """Frosted-glass panel for a chart. Usage: `with card("exposure"): ...`"""
    return st.container(border=True, key=f"glass_{key}")


def chart_title(title: str, subtitle: str = "") -> None:
    st.markdown(f'<p class="chart-title">{title}</p><p class="chart-sub">{subtitle}</p>',
                unsafe_allow_html=True)


def section(label: str) -> None:
    st.markdown(f'<p class="section-label">{label}</p>', unsafe_allow_html=True)


# Notes that only appear when "Explain" mode is on (keeps the product view clean)
NOTE_TAGS = {"What this tells you", "Why this matters", "Keep in mind", "Honest caveat", "Note",
             "Why hit rate matters", "Rules vs rules + model"}


def explain_on() -> bool:
    return bool(st.session_state.get("explain_mode", False))


def insight(text: str, tag: str = "What this tells you", icon: str = '<span class="mi">lightbulb</span>',
            always: bool = False) -> None:
    """Plain-English takeaway. Explanatory notes are hidden unless Explain mode is on."""
    if tag in NOTE_TAGS and not always and not explain_on():
        return
    st.markdown(f'<div class="insight"><span class="tag">{icon} {tag}</span>{text}</div>',
                unsafe_allow_html=True)


def explainer(body: str, **_) -> None:
    """Big 'how it works' box: shown in Explain mode, otherwise folded into a one-line expander."""
    if explain_on():
        st.markdown(body, unsafe_allow_html=True)
        return
    import re
    m = re.search(r"<h4>(.*?)</h4>", body)
    with st.expander(f":material/info: {m.group(1) if m else 'How this works'}"):
        st.markdown(body.replace('class="explainer"', 'class="explainer" style="border:none;background:none;'
                                 'padding:0;backdrop-filter:none"'), unsafe_allow_html=True)


def hero(kicker: str, value: str, caption: str, stats: list[tuple[str, str]] | None = None) -> None:
    """Big product-style headline number with a strip of supporting stats."""
    strip = "".join(f'<div class="hs"><div class="hv">{v}</div><div class="hl">{l}</div></div>'
                    for v, l in (stats or []))
    st.markdown(f'<div class="hero"><div class="hk">{kicker}</div><div class="hn">{value}</div>'
                f'<div class="hc">{caption}</div><div class="hstrip">{strip}</div></div>', unsafe_allow_html=True)


CLAIM_FLOW_HTML = """
<div class="flow">
  <div class="step"><b>1 · Patient is treated</b>A member visits a doctor, hospital, lab or supplier.</div>
  <div class="arrow">→</div>
  <div class="step"><b>2 · Provider sends a claim</b>The bill lists the service code, diagnosis and price.</div>
  <div class="arrow">→</div>
  <div class="step hl"><b>3 · PayGuard checks it</b>Before payment: rules, risk score and an AI explanation.</div>
  <div class="arrow">→</div>
  <div class="step"><b>4 · Human decision</b>A reviewer pays, adjusts or denies. The AI never decides.</div>
</div>
"""


def glass_card(title: str, body: str, icon: str = "", num: str = "") -> None:
    st.markdown(
        f'<div class="glass"><span class="num">{num}</span><div class="icon">{icon}</div>'
        f"<h4>{title}</h4><p>{body}</p></div>",
        unsafe_allow_html=True,
    )
