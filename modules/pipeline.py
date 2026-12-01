"""One cached entry point: load → enrich → rules → ML score. Every page uses this."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from modules.claims_rules import RULE_BY_ID, RULE_COLS, apply_rules
from modules.data_loader import load_all
from modules.preprocessing import enrich_claims
from modules.risk_model import train_and_score
from utils.helpers import fmt_currency


@st.cache_data(show_spinner="Scoring claims: running rule checks and the risk model…")
def get_scored() -> dict:
    d = load_all()
    df = apply_rules(enrich_claims(d["claims"], d["providers"]))
    result = train_and_score(df)
    result["outcomes"] = d["outcomes"]
    _write_scores(result["scored"])
    return result


def _write_scores(scored: pd.DataFrame) -> None:
    """Expose PayGuard's scores to SQL (for the AI analyst) as table `claim_scores`."""
    import sqlite3

    from utils.helpers import DB_PATH
    out = scored[["claim_id", "risk_score", "risk_tier", "expected_loss", "review_team", "rules_hit",
                  "recommended_action"]].copy()
    out["failed_rules"] = scored["rule_names"].map(lambda names: "; ".join(names))
    with sqlite3.connect(DB_PATH) as con:
        out.to_sql("claim_scores", con, if_exists="replace", index=False)


def risk_signals(row: pd.Series, avg_error_rate: float) -> list[str]:
    """Plain-English reasons beyond the rules, built from the claim's own features."""
    out = []
    ratio = row["provider_past_error_rate"] / avg_error_rate if avg_error_rate else 0
    if ratio >= 2:
        out.append(f"This provider's past claims were wrong {ratio:.1f}× as often as average "
                   f"({row['provider_past_error_rate']:.0%} vs {avg_error_rate:.0%}).")
    if row["dup_count"] > 1:
        out.append(f"{int(row['dup_count'])} claims exist for the same patient, service and date.")
    if row["amount_zscore"] >= 2:
        out.append("The amount is far above what this service usually costs.")
    if row["submission_lag_days"] > 30:
        out.append(f"Billed {int(row['submission_lag_days'])} days after treatment (typical is about two weeks).")
    if row["provider_high_em_share"] >= 0.35 and row["procedure_category"] == "E&M":
        out.append(f"{row['provider_high_em_share']:.0%} of this provider's office visits are billed at the "
                   "highest level, well above normal.")
    if row["network_status"] == "Out-of-Network":
        out.append("The provider is out of network, so there are no contracted prices.")
    return out


def rule_reasons(row: pd.Series) -> list[dict]:
    return [RULE_BY_ID[c.split("_")[1]] for c in RULE_COLS if row[c]]


def describe_claim(row: pd.Series) -> str:
    sex = {"F": "female", "M": "male"}.get(row["gender"], "")
    return (f"<b>{row['provider_name']}</b> ({row['provider_type'].lower()}, {row['network_status'].lower()}) "
            f"billed <b>{fmt_currency(row['billed_amount'])}</b> for <b>{row['procedure_desc']}</b> "
            f"(code {row['procedure_code']}) for a {int(row['age'])}-year-old {sex} "
            f"<b>{row['plan_type']}</b> member. The diagnosis given was <i>{row['diagnosis_desc']}</i> "
            f"({row['diagnosis_code']}). Treated on {row['service_date']:%d %b %Y}, billed "
            f"{int(row['submission_lag_days'])} days later. Under the plan's prices it is worth "
            f"<b>{fmt_currency(row['allowed_amount'])}</b>.")
