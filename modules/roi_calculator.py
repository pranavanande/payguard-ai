"""Pre-payment review simulator: play one month's queue against the hidden true outcomes.

A payer has limited reviewers. This module decides WHICH pending claims get reviewed (by strategy and
team capacity), then uses the answer key to count what that review would really have caught, what it
cost, and how many honest providers were delayed.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from utils.helpers import DATA_DIR

STRATEGIES = {
    "PayGuard ranking": "Review the claims with the highest expected loss (risk × amount) first",
    "Rules only": "Review claims that fail a rule check, in the order they arrived",
    "Random sample": "Review a random sample of claims (what many audits did before analytics)",
}

# Share of the claim's allowed amount actually saved when review confirms the problem
SAVINGS_FRACTION = {
    "Duplicate claim": 1.0,          # second payment not made
    "Demographic mismatch": 1.0,     # returned for correction
    "No prior authorization": 1.0,   # denied per contract
    "Missing documentation": 1.0,    # not paid until records support it
    "Unbundling": 1.0,               # component line denied
    "Excessive units": 0.6,          # paid up to the limit
    "Upcoding": 0.4,                 # re-priced to the correct, lower level
}
TURNAROUND_DAYS = {"Coder": 2, "Nurse (clinical)": 7}   # nurses usually need to request medical records


@dataclass
class Assumptions:
    coder_reviews: int = 15          # claims coders can review this month (≈ 1 a working day)
    nurse_reviews: int = 5           # claims nurses can review this month
    coder_cost: float = 25.0         # $ per coder review
    nurse_cost: float = 60.0         # $ per nurse review
    reviewer_accuracy: float = 0.90  # share of truly wrong claims the reviewer confirms
    overturn_rate: float = 0.10      # share of correct savings later lost on provider appeal
    platform_cost_year: float = 60000.0


def load_truth(queue: pd.DataFrame) -> pd.DataFrame:
    key = pd.read_csv(DATA_DIR / "queue_answer_key.csv", keep_default_na=False, na_values=[""])
    q = queue.merge(key, on="claim_id", how="left")
    q["true_issue_type"] = q["true_issue_type"].fillna("None")
    q["is_wrong"] = q["true_issue_type"] != "None"
    q["savable"] = np.where(q.is_wrong, q.allowed_amount * q.true_issue_type.map(SAVINGS_FRACTION).fillna(1.0), 0.0)
    return q


def order_for(strategy: str, q: pd.DataFrame, seed: int = 7) -> pd.DataFrame:
    if strategy == "PayGuard ranking":
        return q.sort_values("expected_loss", ascending=False)
    if strategy == "Rules only":
        return q[q.rules_hit > 0].sort_values(["submission_date", "claim_id"])
    return q.sample(frac=1, random_state=seed)


def pick_reviews(ordered: pd.DataFrame, a: Assumptions) -> pd.DataFrame:
    """Walk down the strategy's list; each claim goes to its team if that team still has capacity."""
    left = {"Coder": a.coder_reviews, "Nurse (clinical)": a.nurse_reviews}
    chosen = []
    for idx, team in zip(ordered.index, ordered.review_team):
        if left[team] > 0:
            chosen.append(idx)
            left[team] -= 1
        if left["Coder"] <= 0 and left["Nurse (clinical)"] <= 0:
            break
    return ordered.loc[chosen]


def simulate(q: pd.DataFrame, strategy: str, a: Assumptions) -> dict:
    reviewed = pick_reviews(order_for(strategy, q), a)
    caught = reviewed[reviewed.is_wrong]
    gross = caught.savable.sum() * a.reviewer_accuracy
    net_saved = gross * (1 - a.overturn_rate)
    n_coder = int((reviewed.review_team == "Coder").sum())
    n_nurse = int((reviewed.review_team == "Nurse (clinical)").sum())
    cost = n_coder * a.coder_cost + n_nurse * a.nurse_cost
    honest = reviewed[~reviewed.is_wrong]
    return {
        "strategy": strategy,
        "reviewed": len(reviewed), "coder_reviews": n_coder, "nurse_reviews": n_nurse,
        "wrong_found": int(round(len(caught) * a.reviewer_accuracy)), "wrong_total": int(q.is_wrong.sum()),
        "hit_rate": len(caught) / len(reviewed) if len(reviewed) else 0.0,
        "dollars_prevented": net_saved, "dollars_wrong_total": float(q.savable.sum()),
        "review_cost": cost, "net_benefit": net_saved - cost,
        "return_per_dollar": net_saved / cost if cost else 0.0,
        "honest_delayed": len(honest),
        "honest_delay_days": float((honest.review_team.map(TURNAROUND_DAYS)).mean()) if len(honest) else 0.0,
        "reviewed_ids": reviewed.claim_id.tolist(),
    }


def compare(q: pd.DataFrame, a: Assumptions) -> pd.DataFrame:
    return pd.DataFrame([simulate(q, s, a) for s in STRATEGIES]).drop(columns="reviewed_ids")


def gain_curve(q: pd.DataFrame, a: Assumptions, max_reviews: int = 300) -> pd.DataFrame:
    """Cumulative dollars prevented as reviews increase (ignoring the team split), per strategy."""
    rows = []
    for s in STRATEGIES:
        o = order_for(s, q).head(max_reviews)
        cum = (o.savable * a.reviewer_accuracy * (1 - a.overturn_rate)).cumsum().to_numpy()
        for n in range(0, max_reviews + 1, 5):
            val = 0.0 if n == 0 else float(cum[min(n, len(cum)) - 1]) if len(cum) else 0.0
            rows.append({"strategy": s, "reviews": n, "prevented": val})
    return pd.DataFrame(rows)


def annualise(result: dict, a: Assumptions, months: int = 12) -> dict:
    saved = result["dollars_prevented"] * months
    staff = result["review_cost"] * months
    total_cost = staff + a.platform_cost_year
    return {"saved": saved, "staff_cost": staff, "platform_cost": a.platform_cost_year,
            "net": saved - total_cost, "roi": (saved - total_cost) / total_cost if total_cost else 0.0}
