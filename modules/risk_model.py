"""ML risk model: learns from already-reviewed claims which pending claims are likely to be improper.

Design choices
- Gradient-boosted trees (scikit-learn HistGradientBoostingClassifier): strong on tabular data,
  handles mixed feature types, fast to train on ~20k rows.
- Time-based validation: train on older months, test on the most recent resolved months,
  exactly as it would be used in production (no peeking at the future).
- Leak-free provider history: a provider's past error rate is computed only from months
  before the claim, never including the claim's own outcome.
- The model scores risk; it never approves or denies a claim.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.metrics import average_precision_score, roc_auc_score
from threadpoolctl import threadpool_limits

from modules.claims_rules import RULE_COLS
from utils.helpers import DATA_DIR

CATEGORICAL = ["plan_type", "claim_type", "procedure_category", "provider_type", "network_status", "gender"]
NUMERIC = [
    "allowed_amount", "billed_to_allowed", "units", "units_vs_p99", "amount_zscore", "submission_lag_days",
    "dup_count", "provider_high_em_share", "provider_past_error_rate", "provider_past_claims", "age",
    "years_in_network", "los_days", "rules_hit",
]
BOOLEAN = ["prior_auth_required", "prior_auth_on_file", "is_replacement", "has_modifier_59", *RULE_COLS]
FEATURES = NUMERIC + BOOLEAN + CATEGORICAL

PLAIN_FEATURE = {
    "rules_hit": "Number of rule checks failed",
    "rule_R1": "Looks like a duplicate", "rule_R2": "Units above limit", "rule_R3": "No prior authorization",
    "rule_R4": "Service doesn't fit patient", "rule_R5": "Possible unbundling",
    "rule_R6": "Complex visit, simple diagnosis",
    "is_replacement": "Marked as a corrected claim", "has_modifier_59": "Separate-procedure modifier (59)",
    "provider_past_error_rate": "Provider's past error rate", "provider_past_claims": "Provider's claim history size",
    "dup_count": "Similar claims for same patient & day", "submission_lag_days": "Days between treatment and bill",
    "allowed_amount": "Claim amount", "amount_zscore": "Amount vs typical for this service",
    "billed_to_allowed": "Billed price vs contracted price", "units": "Units billed",
    "units_vs_p99": "Units vs normal maximum", "provider_high_em_share": "Provider's share of top-level visits",
    "prior_auth_on_file": "Authorization on file",
    "prior_auth_required": "Service needs authorization", "age": "Patient age", "gender": "Patient sex",
    "plan_type": "Plan type", "claim_type": "Claim type", "procedure_category": "Type of service",
    "provider_type": "Provider type", "network_status": "In or out of network",
    "years_in_network": "Provider's years in network", "los_days": "Hospital length of stay",
}

TIERS = [(0.70, "Critical"), (0.40, "High"), (0.15, "Medium"), (0.0, "Low")]
TIER_ORDER = ["Critical", "High", "Medium", "Low"]
TIER_ACTION = {
    "Critical": "Hold payment: senior reviewer",
    "High": "Hold payment: review before paying",
    "Medium": "Pay, then spot-check records",
    "Low": "Auto-pass",
}
VALIDATION_MONTHS = 3
PRIOR_STRENGTH = 20  # smoothing for small providers


def add_provider_history(df: pd.DataFrame) -> pd.DataFrame:
    """Each provider's error rate using only resolved claims from months *before* the claim's month."""
    hist = df[~df["is_pending"]]
    global_rate = hist["is_improper"].mean()
    months = sorted(df["submission_month"].unique())
    providers = df["provider_id"].unique()
    full = pd.MultiIndex.from_product([providers, months], names=["provider_id", "submission_month"])
    monthly = (hist.groupby(["provider_id", "submission_month"])["is_improper"]
               .agg(bad="sum", n="count").reindex(full, fill_value=0))
    past = monthly.groupby(level=0).cumsum().groupby(level=0).shift(1).fillna(0)
    past["provider_past_error_rate"] = (past["bad"] + PRIOR_STRENGTH * global_rate) / (past["n"] + PRIOR_STRENGTH)
    past["provider_past_claims"] = past["n"]
    past = past.reset_index()[["provider_id", "submission_month", "provider_past_error_rate",
                               "provider_past_claims"]]
    return df.merge(past, on=["provider_id", "submission_month"], how="left")


def _matrix(df: pd.DataFrame) -> pd.DataFrame:
    df = df.assign(is_replacement=df["claim_frequency"].astype(str).str.startswith("7"),
                   has_modifier_59=df["modifier"].fillna("").astype(str) == "59")
    X = df[FEATURES].copy()
    for c in BOOLEAN:
        X[c] = X[c].astype(int)
    for c in CATEGORICAL:
        X[c] = X[c].astype("category")
    return X


def _new_model() -> HistGradientBoostingClassifier:
    return HistGradientBoostingClassifier(
        max_iter=200, learning_rate=0.08, max_leaf_nodes=31, min_samples_leaf=30,
        l2_regularization=1.0, categorical_features="from_dtype", random_state=42)


def tier(p: float) -> str:
    for cut, name in TIERS:
        if p >= cut:
            return name
    return "Low"


def _capture(y: np.ndarray, p: np.ndarray, dollars: np.ndarray, share: float) -> dict:
    """If reviewers check the top `share` riskiest claims, what do they catch?"""
    n = max(1, int(len(p) * share))
    top = np.argsort(-p)[:n]
    bad = y == 1
    return {
        "review_share": share,
        "precision": bad[top].mean(),
        "recall": bad[top].sum() / max(bad.sum(), 1),
        "dollar_recall": dollars[top][bad[top]].sum() / max(dollars[bad].sum(), 1),
        "lift": bad[top].mean() / max(bad.mean(), 1e-9),
    }


def train_and_score(df: pd.DataFrame) -> dict:
    """Train on resolved claims, validate on the latest resolved months, score the pending queue."""
    # Single-threaded on purpose: the data is small, and multi-threaded tree building stalls badly when
    # the machine is busy (e.g. a browser on a 2-core Streamlit Cloud box). One core = fast and predictable.
    with threadpool_limits(limits=1):
        return _train_and_score(df)


def _train_and_score(df: pd.DataFrame) -> dict:
    df = add_provider_history(df)
    hist = df[~df["is_pending"]].copy()
    cutoff = sorted(hist["submission_month"].unique())[-VALIDATION_MONTHS]
    train, valid = hist[hist["submission_month"] < cutoff], hist[hist["submission_month"] >= cutoff]

    model = _new_model().fit(_matrix(train), train["is_improper"].astype(int))
    pv = model.predict_proba(_matrix(valid))[:, 1]
    yv = valid["is_improper"].astype(int).to_numpy()

    # rules-only baseline on the same validation months
    rule_flag = valid["rules_hit"].gt(0).to_numpy()
    rules_only = {"flagged_share": rule_flag.mean(), "precision": yv[rule_flag].mean(),
                  "recall": yv[rule_flag].sum() / yv.sum()}

    metrics = {
        "train_rows": len(train), "valid_rows": len(valid),
        "train_period": (train["submission_month"].min(), train["submission_month"].max()),
        "valid_period": (valid["submission_month"].min(), valid["submission_month"].max()),
        "auc": roc_auc_score(yv, pv), "avg_precision": average_precision_score(yv, pv),
        "base_rate": yv.mean(),
        "capture": [_capture(yv, pv, valid["allowed_amount"].to_numpy(), s) for s in (0.05, 0.10, 0.20)],
        "rules_only": rules_only,
    }

    imp = permutation_importance(model, _matrix(valid), yv, scoring="average_precision",
                                 n_repeats=2, random_state=42, max_samples=0.6)
    importance = (pd.DataFrame({"feature": FEATURES, "importance": imp.importances_mean})
                  .assign(label=lambda d: d.feature.map(PLAIN_FEATURE).fillna(d.feature))
                  .sort_values("importance", ascending=False))

    # refit on all resolved claims, then score everything
    final = _new_model().fit(_matrix(hist), hist["is_improper"].astype(int))
    df["risk_prob"] = final.predict_proba(_matrix(df))[:, 1]
    # a failed high-severity rule always lifts the claim to at least High
    df.loc[df["high_rule_hit"] & (df["risk_prob"] < 0.40), "risk_prob"] = 0.40
    df["risk_score"] = (df["risk_prob"] * 100).round(0).astype(int)
    df["risk_tier"] = df["risk_prob"].map(tier)
    df["expected_loss"] = df["risk_prob"] * df["allowed_amount"]
    df["recommended_action"] = df["risk_tier"].map(TIER_ACTION)

    # honest check against the hidden answer key for the pending queue
    key_path = DATA_DIR / "queue_answer_key.csv"
    if key_path.exists():
        key = pd.read_csv(key_path, keep_default_na=False, na_values=[""])
        q = df[df["is_pending"]].merge(key, on="claim_id", how="inner")
        yq = (q["true_issue_type"] != "None").astype(int).to_numpy()
        if yq.sum() and len(np.unique(yq)) > 1:
            metrics["queue_auc"] = roc_auc_score(yq, q["risk_prob"])
            metrics["queue_capture"] = _capture(yq, q["risk_prob"].to_numpy(),
                                                q["allowed_amount"].to_numpy(), 0.10)
            flagged = q["risk_tier"].isin(["Critical", "High"]).to_numpy()
            metrics["queue_hold"] = {
                "held": flagged.sum(), "held_share": flagged.mean(),
                "caught": (flagged & (yq == 1)).sum(), "total_bad": yq.sum(),
                "dollars_caught": q.loc[flagged & (yq == 1), "allowed_amount"].sum(),
                "dollars_bad": q.loc[yq == 1, "allowed_amount"].sum(),
                "precision": yq[flagged].mean() if flagged.any() else 0.0,
            }
    return {"scored": df, "metrics": metrics, "importance": importance}
