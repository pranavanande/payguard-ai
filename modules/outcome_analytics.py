"""Value-based care analytics: are hospitals delivering good outcomes for the money?

All hospital comparisons are adjusted for case mix: a hospital that treats more heart-failure
patients is compared with what is expected for heart-failure patients, not with the overall average.

Benchmark = the network's average cost for the same DRG (type of hospital stay). This mirrors how
bundled-payment programmes set target prices from historical spend for comparable episodes.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

QUADRANTS = {
    "High value": "Costs at or below benchmark and above-average quality",
    "Good care, high cost": "Above-average quality, but spends more than benchmark",
    "Low cost, weaker care": "Spends at or below benchmark, but below-average quality",
    "Needs improvement": "Spends more than benchmark and below-average quality",
}


def add_benchmark(outcomes: pd.DataFrame) -> pd.DataFrame:
    o = outcomes.copy()
    o["benchmark"] = o.groupby("drg_code")["episode_cost"].transform("mean")
    return o


def hospital_scorecard(outcomes: pd.DataFrame, providers: pd.DataFrame) -> pd.DataFrame:
    o = add_benchmark(outcomes)
    # expected rates for each episode's type (the case-mix adjustment)
    for col in ("readmitted_30d", "complication", "followup_within_7d", "length_of_stay"):
        o[f"exp_{col}"] = o.groupby("episode_type")[col].transform("mean")

    g = o.groupby("provider_id").agg(
        episodes=("episode_id", "count"),
        spend=("episode_cost", "sum"), benchmark=("benchmark", "sum"),
        readmit=("readmitted_30d", "mean"), exp_readmit=("exp_readmitted_30d", "mean"),
        complication=("complication", "mean"), exp_complication=("exp_complication", "mean"),
        followup=("followup_within_7d", "mean"), exp_followup=("exp_followup_within_7d", "mean"),
        los=("length_of_stay", "mean"), exp_los=("exp_length_of_stay", "mean"),
        satisfaction=("patient_satisfaction", "mean"), er_visits=("er_visits_90d", "mean"),
    ).reset_index()
    g["cost_index"] = g.spend / g.benchmark                      # 1.00 = exactly on benchmark
    g["readmit_oe"] = g.readmit / g.exp_readmit                  # observed ÷ expected; <1 is better
    g["complication_oe"] = g.complication / g.exp_complication
    g["excess_spend"] = g.spend - g.benchmark

    # quality composite: average of standardised components (higher = better), then a 0–100 percentile
    z = lambda s: (s - s.mean()) / (s.std() or 1)
    g["quality_raw"] = (-z(g.readmit_oe) - z(g.complication_oe) + z(g.followup - g.exp_followup)
                        + z(g.satisfaction)) / 4
    g["quality_pct"] = (g.quality_raw.rank(pct=True) * 100).round(0)
    good_q = g.quality_pct > 50
    cheap = g.cost_index <= 1.0
    g["quadrant"] = np.select([cheap & good_q, ~cheap & good_q, cheap & ~good_q],
                              ["High value", "Good care, high cost", "Low cost, weaker care"],
                              "Needs improvement")
    g = g.merge(providers[["provider_id", "provider_name", "state", "network_status"]], on="provider_id")
    return g.sort_values("quality_pct", ascending=False).reset_index(drop=True)


def episode_type_summary(outcomes: pd.DataFrame, min_episodes: int = 5) -> pd.DataFrame:
    """Per type of stay: network average, and the cheapest vs most expensive hospital (price variation)."""
    h = (outcomes.groupby(["episode_type", "provider_id"]).agg(n=("episode_id", "count"), cost=("episode_cost", "mean"))
         .reset_index())
    h = h[h.n >= min_episodes]
    spread = h.groupby("episode_type").cost.agg(lowest="min", highest="max").reset_index()
    base = (outcomes.groupby("episode_type").agg(
        episodes=("episode_id", "count"), avg_cost=("episode_cost", "mean"),
        readmit=("readmitted_30d", "mean"), complication=("complication", "mean"),
        los=("length_of_stay", "mean"), followup=("followup_within_7d", "mean")).reset_index())
    out = base.merge(spread, on="episode_type")
    out["spread_ratio"] = out.highest / out.lowest
    return out


def readmission_cost(outcomes: pd.DataFrame) -> pd.DataFrame:
    """Average extra episode cost when a patient is readmitted, per episode type."""
    m = outcomes.groupby(["episode_type", "readmitted_30d"])["episode_cost"].mean().unstack()
    return (m[1] - m[0]).rename("extra_cost_per_readmission").reset_index()


def savings_opportunity(outcomes: pd.DataFrame, card: pd.DataFrame) -> dict:
    """Two plain levers: bring overspending hospitals to benchmark; bring readmissions down to expected."""
    over = card[card.excess_spend > 0]
    extra = readmission_cost(outcomes).set_index("episode_type")["extra_cost_per_readmission"]
    o = outcomes.copy()
    o["exp"] = o.groupby("episode_type")["readmitted_30d"].transform("mean")
    by_h = o.groupby(["provider_id", "episode_type"]).agg(obs=("readmitted_30d", "sum"), exp=("exp", "sum")).reset_index()
    by_h["avoidable"] = (by_h.obs - by_h.exp).clip(lower=0)
    by_h["dollars"] = by_h.avoidable * by_h.episode_type.map(extra).clip(lower=0)
    return {
        "overspend_hospitals": len(over),
        "overspend_dollars": float(over.excess_spend.sum()),
        "avoidable_readmissions": float(by_h.avoidable.sum()),
        "readmission_dollars": float(by_h.dollars.sum()),
        "total_spend": float(outcomes.episode_cost.sum()),
    }


def bundle_simulation(outcomes: pd.DataFrame, card: pd.DataFrame, episode_type: str,
                      target_pct: float, share: float) -> pd.DataFrame:
    """Bundled payment: plan sets a target price per episode; hospitals keep `share` of savings below it
    and repay `share` of any overspend above it (two-sided risk).

    Compared with paying actual cost, the plan pays each hospital cost + share × (target − cost), so the plan's
    saving is exactly the negative of what hospitals gain in total."""
    o = outcomes[outcomes.episode_type == episode_type]
    target = o.episode_cost.mean() * target_pct
    g = o.groupby("provider_id").agg(episodes=("episode_id", "count"), avg_cost=("episode_cost", "mean"),
                                     readmit=("readmitted_30d", "mean")).reset_index()
    g["target"] = target
    g["gap_per_episode"] = g.target - g.avg_cost
    g["hospital_result"] = g.gap_per_episode * g.episodes * share       # + bonus to hospital, − repayment
    g["plan_result"] = -g["hospital_result"]                            # + = plan saves vs paying actual cost
    return g.merge(card[["provider_id", "provider_name", "quality_pct"]], on="provider_id").sort_values(
        "hospital_result", ascending=False)


def billing_vs_quality(card: pd.DataFrame, scored_claims: pd.DataFrame) -> pd.DataFrame:
    hist = scored_claims[~scored_claims.is_pending]
    rate = hist.groupby("provider_id")["is_improper"].agg(improper_rate="mean", claims="count").reset_index()
    return card.merge(rate, on="provider_id", how="left")
