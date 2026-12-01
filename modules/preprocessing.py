"""Feature preparation shared by the dashboard, rules engine and ML model."""
from __future__ import annotations

import numpy as np
import pandas as pd


def enrich_claims(claims: pd.DataFrame, providers: pd.DataFrame) -> pd.DataFrame:
    """Join provider attributes and derive analysis features (no ground-truth leakage)."""
    df = claims.merge(
        providers[["provider_id", "provider_name", "provider_type", "specialty", "state",
                   "network_status", "years_in_network"]],
        on="provider_id", how="left",
    )
    df["service_month"] = df["service_date"].dt.to_period("M").dt.to_timestamp()
    df["submission_month"] = df["submission_date"].dt.to_period("M").dt.to_timestamp()
    df["submission_lag_days"] = (df["submission_date"] - df["service_date"]).dt.days
    df["billed_to_allowed"] = (df["billed_amount"] / df["allowed_amount"]).round(3)
    df["is_pending"] = df["review_outcome"].eq("Pending")

    # How far a claim's allowed amount sits from the norm for that procedure
    grp = df.groupby("procedure_code")["allowed_amount"]
    df["amount_zscore"] = ((df["allowed_amount"] - grp.transform("mean")) /
                           grp.transform("std").replace(0, np.nan)).fillna(0).round(3)

    # Units above the 99th percentile for the code
    df["units_vs_p99"] = (df["units"] / df.groupby("procedure_code")["units"].transform(
        lambda s: s.quantile(0.99))).round(3)

    # Provider-level behaviour: share of high-level E&M visits (99215) among their E&M claims
    em = df[df["procedure_category"] == "E&M"]
    high_em = (em["procedure_code"] == "99215").groupby(em["provider_id"]).mean()
    df["provider_high_em_share"] = df["provider_id"].map(high_em).fillna(0).round(3)

    # Same member + provider + code + service date seen more than once
    key = ["member_id", "provider_id", "procedure_code", "service_date"]
    df["dup_count"] = df.groupby(key)["claim_id"].transform("count")
    return df


def kpi_summary(df: pd.DataFrame) -> dict[str, float]:
    hist = df[~df["is_pending"]]
    queue = df[df["is_pending"]]
    return {
        "total_claims": len(df),
        "total_billed": df["billed_amount"].sum(),
        "total_allowed": df["allowed_amount"].sum(),
        "improper_rate": hist["is_improper"].mean(),
        "improper_dollars": hist.loc[hist["is_improper"] == 1, "allowed_amount"].sum(),
        "queue_claims": len(queue),
        "queue_exposure": queue["allowed_amount"].sum(),
        "providers": df["provider_id"].nunique(),
    }
