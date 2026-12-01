"""Plotly chart builders styled for the PayGuard glass theme.

Colours: categorical slots validated (CVD + contrast) against the app's navy surface.
Single-series charts use the cyan accent; review outcomes use the reserved status colours.
"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

# Two validated palettes: light (contrast-checked on white) and dark (checked on the navy surface).
PALETTES = {
    "light": {"ACCENT": "#2563EB",
              "CATEGORICAL": ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"],
              "INK": "#0F172A", "INK_2": "#475569", "GRID": "rgba(15,23,42,0.07)", "AXIS": "rgba(15,23,42,0.25)",
              "HOVER_BG": "#FFFFFF", "HOVER_BORDER": "#CBD5E1", "EDGE": "#FFFFFF", "REF": "rgba(15,23,42,0.30)",
              "BENCH": "#0F172A", "NEUTRAL": "rgba(100,116,139,0.35)"},
    "dark": {"ACCENT": "#22D3EE",
             "CATEGORICAL": ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"],
             "INK": "#E6EDF7", "INK_2": "#94A3B8", "GRID": "rgba(255,255,255,0.07)", "AXIS": "rgba(255,255,255,0.18)",
             "HOVER_BG": "rgba(15,23,48,0.95)", "HOVER_BORDER": "rgba(34,211,238,0.5)", "EDGE": "#0B1230",
             "REF": "rgba(255,255,255,0.35)", "BENCH": "#FFFFFF", "NEUTRAL": "rgba(148,163,184,0.45)"},
}
STATUS = {"good": "#0aac23", "warning": "#fbb315", "serious": "#f18a59", "critical": "#dc3c3d",
          "neutral": "#64748B"}


def _c(key: str):
    """Current palette value (follows the Light/Dark switch)."""
    try:
        import streamlit as st
        mode = "dark" if st.session_state.get("dark_mode", False) else "light"
    except Exception:
        mode = "light"
    return PALETTES[mode][key]


def __getattr__(name: str):
    """`from utils.charts import ACCENT` returns the colour for the current mode."""
    if name in PALETTES["light"]:
        return _c(name)
    raise AttributeError(name)


def _base(fig: go.Figure, height: int = 320, legend: bool = False) -> go.Figure:
    fig.update_layout(
        height=height,
        margin=dict(l=8, r=16, t=8, b=8),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, sans-serif", color=_c("INK_2"), size=12),
        hoverlabel=dict(bgcolor=_c("HOVER_BG"), bordercolor=_c("HOVER_BORDER"),
                        font=dict(color=_c("INK"), family="Inter, sans-serif", size=12)),
        showlegend=legend,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, font=dict(color=_c("INK_2")),
                    bgcolor="rgba(0,0,0,0)"),
        bargap=0.35,
    )
    fig.update_xaxes(showgrid=False, linecolor=_c("AXIS"), tickfont=dict(color=_c("INK_2")), title=None, zeroline=False)
    fig.update_yaxes(gridcolor=_c("GRID"), linecolor="rgba(0,0,0,0)", tickfont=dict(color=_c("INK_2")), title=None,
                     zeroline=False)
    return fig


def trend_line(df: pd.DataFrame, x: str, y: str, name: str, fmt: str = "$,.0f",
               color: str | None = None, height: int = 300, y_suffix: str = "") -> go.Figure:
    """Single-series line with a soft glow fill and a hover crosshair."""
    color = color or _c("ACCENT")
    fig = go.Figure(go.Scatter(
        x=df[x], y=df[y], name=name, mode="lines+markers",
        line=dict(color=color, width=2, shape="spline", smoothing=0.6),
        marker=dict(size=8, color=color, line=dict(color=_c("EDGE"), width=2)),
        fill="tozeroy", fillcolor=_rgba(color, 0.10),
        hovertemplate=f"%{{x|%b %Y}}<br><b>%{{y:{fmt}}}{y_suffix}</b><extra>{name}</extra>",
    ))
    fig = _base(fig, height)
    fig.update_layout(hovermode="x unified")
    fig.update_xaxes(showspikes=True, spikecolor=_c("AXIS"), spikethickness=1, spikedash="dot",
                     tickformat="%b %y")
    fig.update_yaxes(tickformat="$~s" if fmt.startswith("$") else "~s" if fmt == ",.0f" else fmt,
                     ticksuffix=y_suffix, rangemode="tozero")
    return fig


def hbar(df: pd.DataFrame, label: str, value: str, fmt: str = "$,.0f", colors: list[str] | str | None = None,
         height: int | None = None, text_fmt=None, hover_extra: str | None = None) -> go.Figure:
    """Horizontal bars, largest on top, value labels at the bar end."""
    colors = colors if colors is not None else _c("ACCENT")
    df = df.sort_values(value)
    text = df[value].map(text_fmt) if text_fmt else None
    custom = df[hover_extra] if hover_extra else None
    hover = f"<b>%{{y}}</b><br>%{{x:{fmt}}}" + ("<br>%{customdata}" if hover_extra else "") + "<extra></extra>"
    fig = go.Figure(go.Bar(
        x=df[value], y=df[label], orientation="h",
        marker=dict(color=colors, cornerradius=4, line=dict(width=0)),
        text=text, textposition="outside", textfont=dict(color=_c("INK"), size=11), cliponaxis=False,
        customdata=custom, hovertemplate=hover,
    ))
    fig = _base(fig, height or max(220, 34 * len(df) + 40))
    fig.update_xaxes(showgrid=True, gridcolor=_c("GRID"), showticklabels=False)
    fig.update_yaxes(showgrid=False, tickfont=dict(color=_c("INK")))
    fig.update_layout(margin=dict(l=8, r=60, t=8, b=8))
    return fig


def vbar(df: pd.DataFrame, label: str, value: str, fmt: str = "$,.0f", colors: list[str] | str | None = None,
         height: int = 300, text_fmt=None) -> go.Figure:
    colors = colors if colors is not None else _c("ACCENT")
    text = df[value].map(text_fmt) if text_fmt else None
    fig = go.Figure(go.Bar(
        x=df[label], y=df[value], marker=dict(color=colors, cornerradius=4),
        text=text, textposition="outside", textfont=dict(color=_c("INK"), size=11), cliponaxis=False,
        hovertemplate=f"<b>%{{x}}</b><br>%{{y:{fmt}}}<extra></extra>",
    ))
    fig = _base(fig, height)
    fig.update_yaxes(showticklabels=False)
    fig.update_xaxes(tickfont=dict(color=_c("INK")))
    fig.update_layout(margin=dict(l=8, r=8, t=24, b=8))
    return fig


def _rgba(hex_color: str, alpha: float) -> str:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{alpha})"


PLOTLY_CONFIG = {"displayModeBar": False}


def benchmark_bars(df: pd.DataFrame, label: str, ours: str, bench: str, bench_note: str) -> go.Figure:
    """Dumbbell: this plan's rate (cyan dot) vs the US benchmark (white diamond), joined by a line."""
    df = df.sort_values(ours).reset_index(drop=True)
    fig = go.Figure()
    for _, r in df.iterrows():
        fig.add_trace(go.Scatter(x=[r[ours] * 100, r[bench] * 100], y=[r[label]] * 2, mode="lines",
                                 line=dict(color=_c("REF"), width=2), showlegend=False,
                                 hoverinfo="skip"))
    fig.add_trace(go.Scatter(
        x=df[bench] * 100, y=df[label], mode="markers+text", name="US national rate (CMS FY 2025)",
        marker=dict(symbol="diamond", size=14, color=_c("BENCH"), line=dict(color=_c("EDGE"), width=2)),
        text=(df[bench] * 100).map(lambda v: f"US {v:.2f}%"), textposition="bottom center",
        textfont=dict(color=_c("INK_2"), size=11), customdata=df[bench_note],
        hovertemplate="<b>%{y}</b><br>US benchmark: %{x:.2f}%<br>%{customdata}<extra></extra>",
    ))
    fig.add_trace(go.Scatter(
        x=df[ours] * 100, y=df[label], mode="markers+text", name="This plan",
        marker=dict(size=16, color=_c("ACCENT"), line=dict(color=_c("EDGE"), width=2)),
        text=(df[ours] * 100).map(lambda v: f"{v:.2f}%"), textposition="top center",
        textfont=dict(color=_c("INK"), size=12),
        hovertemplate="<b>%{y}</b><br>This plan: %{x:.2f}%<extra></extra>",
    ))
    lo = min(df[ours].min(), df[bench].min()) * 100
    hi = max(df[ours].max(), df[bench].max()) * 100
    fig = _base(fig, 300, legend=True)
    fig.update_xaxes(showgrid=True, gridcolor=_c("GRID"), ticksuffix="%", range=[lo - 0.8, hi + 0.8])
    fig.update_yaxes(tickfont=dict(color=_c("INK")), showgrid=False)
    fig.update_traces(cliponaxis=False)
    fig.update_yaxes(range=[-0.6, len(df) - 0.4])
    fig.update_layout(margin=dict(l=8, r=16, t=24, b=8), legend=dict(traceorder="reversed", yanchor="top", y=-0.16, x=0))
    return fig


TIER_COLORS = {"Critical": STATUS["critical"], "High": STATUS["serious"], "Medium": STATUS["warning"],
               "Low": STATUS["good"]}


def capture_chart(df: pd.DataFrame) -> go.Figure:
    """Grouped bars: share of wrong claims caught by the model vs by random picking, per review effort."""
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=df["label"], y=df["random"] * 100, name="Picking claims at random",
        marker=dict(color=_c("NEUTRAL"), cornerradius=4),
        text=(df["random"] * 100).map(lambda v: f"{v:.0f}%"), textposition="outside",
        textfont=dict(color=_c("INK_2"), size=11), cliponaxis=False,
        hovertemplate="%{x}<br>Random picking catches %{y:.0f}% of wrong claims<extra></extra>"))
    fig.add_trace(go.Bar(
        x=df["label"], y=df["recall"] * 100, name="Using the PayGuard risk score",
        marker=dict(color=_c("ACCENT"), cornerradius=4),
        text=(df["recall"] * 100).map(lambda v: f"{v:.0f}%"), textposition="outside",
        textfont=dict(color=_c("INK"), size=12), cliponaxis=False,
        hovertemplate="%{x}<br>PayGuard catches %{y:.0f}% of wrong claims<extra></extra>"))
    fig = _base(fig, 300, legend=True)
    fig.update_layout(barmode="group", bargap=0.35, bargroupgap=0.08,
                      legend=dict(yanchor="top", y=-0.14, x=0), margin=dict(l=8, r=8, t=24, b=8))
    fig.update_yaxes(ticksuffix="%", range=[0, 112])
    fig.update_xaxes(tickfont=dict(color=_c("INK")))
    return fig


def compare_bars(df: pd.DataFrame, label: str, before: str, after: str, before_name: str, after_name: str,
                 fmt: str = "$,.0f", text_fmt=None) -> go.Figure:
    """Horizontal grouped bars: an earlier period (grey) vs a recent period (cyan), per category."""
    df = df.sort_values(after)
    fig = go.Figure()
    for col, name, color, ink in ((before, before_name, _c("NEUTRAL"), _c("INK_2")),
                                  (after, after_name, _c("ACCENT"), _c("INK"))):
        fig.add_trace(go.Bar(
            y=df[label], x=df[col], orientation="h", name=name, marker=dict(color=color, cornerradius=4),
            text=df[col].map(text_fmt) if text_fmt else None, textposition="outside",
            textfont=dict(color=ink, size=11), cliponaxis=False,
            hovertemplate=f"<b>%{{y}}</b><br>{name}: %{{x:{fmt}}}<extra></extra>"))
    fig = _base(fig, max(260, 46 * len(df) + 60), legend=True)
    fig.update_layout(barmode="group", bargap=0.3, bargroupgap=0.05,
                      legend=dict(yanchor="top", y=-0.08, x=0, traceorder="reversed"),
                      margin=dict(l=8, r=60, t=8, b=8))
    fig.update_xaxes(showgrid=True, gridcolor=_c("GRID"), showticklabels=False)
    fig.update_yaxes(tickfont=dict(color=_c("INK")))
    return fig


QUADRANT_COLORS = {"High value": STATUS["good"], "Good care, high cost": STATUS["warning"],
                   "Low cost, weaker care": STATUS["serious"], "Needs improvement": STATUS["critical"]}


def value_map(df: pd.DataFrame) -> go.Figure:
    """Hospital value map: cost vs benchmark (x) against quality percentile (y), one dot per hospital."""
    fig = go.Figure()
    for quad, color in QUADRANT_COLORS.items():
        d = df[df.quadrant == quad]
        if d.empty:
            continue
        fig.add_trace(go.Scatter(
            x=(d.cost_index - 1) * 100, y=d.quality_pct, mode="markers", name=quad,
            marker=dict(size=(d.episodes / df.episodes.max() * 22 + 8), color=color,
                        line=dict(color=_c("EDGE"), width=2), opacity=0.9),
            customdata=d[["provider_name", "episodes", "readmit", "complication"]].to_numpy(),
            hovertemplate="<b>%{customdata[0]}</b><br>Spend vs benchmark: %{x:+.1f}%<br>"
                          "Quality: better than %{y:.0f}% of hospitals<br>30-day readmissions: %{customdata[2]:.0%}"
                          "<br>Complications: %{customdata[3]:.0%}<br>%{customdata[1]} episodes<extra></extra>"))
    span = max(abs((df.cost_index - 1) * 100).max() * 1.15, 5)
    fig.add_vline(x=0, line=dict(color=_c("REF"), width=1, dash="dot"))
    fig.add_hline(y=50, line=dict(color=_c("REF"), width=1, dash="dot"))
    for x, y, text, anchor in ((-span, 104, "◀ Cheaper · better ▲", "left"), (span, 104, "Costlier · better ▲", "right"),
                               (-span, -6, "Cheaper · weaker ▼", "left"), (span, -6, "▶ Costlier · weaker ▼", "right")):
        fig.add_annotation(x=x, y=y, text=text, showarrow=False, xanchor=anchor, font=dict(color=_c("INK_2"), size=11))
    fig = _base(fig, 430, legend=True)
    fig.update_layout(legend=dict(yanchor="top", y=-0.2, x=0), margin=dict(l=8, r=16, t=16, b=8))
    fig.update_xaxes(range=[-span, span], ticksuffix="%", showgrid=True, gridcolor=_c("GRID"),
                     title=dict(text="Spend vs benchmark for the same type of stay", font=dict(color=_c("INK_2"), size=12)))
    fig.update_yaxes(range=[-12, 110], title=dict(text="Quality percentile", font=dict(color=_c("INK_2"), size=12)))
    return fig


def simple_scatter(df: pd.DataFrame, x: str, y: str, label: str, x_title: str, y_title: str,
                   x_fmt: str = ".0%", y_suffix: str = "") -> go.Figure:
    fig = go.Figure(go.Scatter(
        x=df[x], y=df[y], mode="markers", marker=dict(size=11, color=_c("ACCENT"), line=dict(color=_c("EDGE"), width=2)),
        customdata=df[[label]].to_numpy(),
        hovertemplate=f"<b>%{{customdata[0]}}</b><br>{x_title}: %{{x:{x_fmt}}}<br>{y_title}: %{{y:.0f}}{y_suffix}<extra></extra>"))
    fig = _base(fig, 340)
    fig.update_xaxes(tickformat=x_fmt, showgrid=True, gridcolor=_c("GRID"), title=dict(text=x_title, font=dict(color=_c("INK_2"), size=12)))
    fig.update_yaxes(title=dict(text=y_title, font=dict(color=_c("INK_2"), size=12)), ticksuffix=y_suffix)
    return fig


def multi_line(df: pd.DataFrame, x: str, y: str, series: str, colors: dict, x_title: str, y_fmt: str = "$,.0f",
               vline: float | None = None, vline_label: str = "") -> go.Figure:
    fig = go.Figure()
    for name, color in colors.items():
        d = df[df[series] == name]
        fig.add_trace(go.Scatter(x=d[x], y=d[y], name=name, mode="lines", line=dict(color=color, width=2.5),
                                 hovertemplate=f"<b>{name}</b><br>%{{x}} reviews → %{{y:{y_fmt}}}<extra></extra>"))
        last = d.iloc[-1]
        fig.add_annotation(x=last[x], y=last[y], text=name, showarrow=False, xanchor="right", yanchor="bottom",
                           font=dict(color=_c("INK"), size=11))
    if vline is not None:
        fig.add_vline(x=vline, line=dict(color=_c("REF"), width=1, dash="dot"))
        fig.add_annotation(x=vline, y=1, yref="paper", text=vline_label, showarrow=False, xanchor="left",
                           yanchor="top", font=dict(color=_c("INK_2"), size=11))
    fig = _base(fig, 360, legend=True)
    fig.update_layout(hovermode="x unified", legend=dict(yanchor="top", y=-0.25, x=0),
                      margin=dict(l=8, r=16, t=16, b=8), height=390)
    fig.update_xaxes(title=dict(text=x_title, font=dict(color=_c("INK_2"), size=12)), showspikes=True,
                     spikecolor=_c("AXIS"), spikethickness=1, spikedash="dot")
    fig.update_yaxes(tickformat="$~s", rangemode="tozero")
    return fig


def auto_chart(df: pd.DataFrame, kind: str = "bar") -> go.Figure | None:
    """Pick a sensible chart for a query result: first text column as labels, first numeric column as values."""
    if df is None or df.empty or len(df) > 60:
        return None
    num_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])]
    text_cols = [c for c in df.columns if c not in num_cols]
    if not text_cols or not num_cols:
        return None
    label, value = text_cols[0], num_cols[0]
    d = df[[label, value]].dropna().copy()
    d[label] = d[label].astype(str)
    is_rate = d[value].between(0, 1).all() and not d[value].eq(d[value].round()).all()
    is_money = any(w in value.lower() for w in ("dollar", "cost", "amount", "spend", "paid", "loss"))
    fmt = ".1%" if is_rate else ("$,.0f" if is_money else ",.0f")
    tf = (lambda v: f"{v:.1%}") if is_rate else ((lambda v: f"${v:,.0f}") if is_money else (lambda v: f"{v:,.0f}"))
    if kind == "line" and len(d) > 2:
        fig = go.Figure(go.Scatter(x=d[label], y=d[value], mode="lines+markers", line=dict(color=_c("ACCENT"), width=2),
                                   marker=dict(size=7, color=_c("ACCENT")),
                                   hovertemplate=f"%{{x}}<br><b>%{{y:{fmt}}}</b><extra></extra>"))
        fig = _base(fig, 320)
        fig.update_yaxes(tickformat=".0%" if is_rate else ("$~s" if is_money else "~s"), rangemode="tozero")
        return fig
    fig = hbar(d, label, value, fmt=fmt, text_fmt=tf)
    fig.update_yaxes(title=None)
    return fig
