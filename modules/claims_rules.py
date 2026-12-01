"""Rules engine: known US billing checks, each explained in plain English.

Rules only use information available on the claim itself (never review outcomes),
so they can run on pending claims before payment.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from modules.data_generator import LOW_COMPLEXITY_DX, PROCEDURES, UNBUNDLE_PAIRS


@dataclass(frozen=True)
class Rule:
    rule_id: str
    name: str
    plain: str        # what the rule checks, for a non-expert
    why: str          # why it matters
    severity: str     # High / Medium
    action: str       # suggested reviewer step


RULES = [
    Rule("R1", "Possible duplicate",
         "The same patient, provider, service and date were already billed on an earlier claim, and this one "
         "is not marked as a correction (replacement claim).",
         "Paying twice for one service is the single most common avoidable error.",
         "High", "Hold and compare with the earlier claim before paying"),
    Rule("R2", "Units above the plausible limit",
         "More units were billed than are normally possible for this service in one day.",
         "Each extra unit is paid separately, so inflated units inflate the bill.",
         "High", "Pay up to the limit; request records for the rest"),
    Rule("R3", "No prior authorization on file",
         "This service needs the plan's approval in advance, and none was found.",
         "Most US plan contracts allow denial when required authorization is missing.",
         "High", "Check the authorization system; deny if none exists"),
    Rule("R4", "Service does not fit the patient",
         "The service is not plausible for this patient's sex or age (e.g. maternity care for a male).",
         "Usually a data-entry error or a wrong patient, occasionally fraud.",
         "High", "Return to provider to correct the patient details"),
    Rule("R5", "Possible unbundling",
         "A part of a service was billed separately on the same day as the full service that already "
         "includes it, without modifier 59 (the code providers use to show it was a separate procedure).",
         "Billing the parts on top of the whole means paying for the same work twice.",
         "High", "Deny the separately billed component"),
    Rule("R6", "Complex visit for a simple diagnosis",
         "The highest-level office visit (99215) was billed for a routine diagnosis such as a cold, "
         "a check-up or back pain.",
         "A pattern of top-level visits for simple problems is a classic sign of upcoding. One case alone "
         "proves nothing.",
         "Medium", "Review the visit notes; watch the provider's pattern"),
]
RULE_BY_ID = {r.rule_id: r for r in RULES}
RULE_COLS = [f"rule_{r.rule_id}" for r in RULES]

MAX_UNITS = {code: v[3] for code, v in PROCEDURES.items()}
MATERNITY_CODES = {"59400", "DRG 807"}
MATERNITY_DX = {"Z34.90"}


def apply_rules(df: pd.DataFrame) -> pd.DataFrame:
    """Add one boolean column per rule plus a readable summary. Expects enrich_claims() output."""
    out = df.copy()

    # R1 duplicate: a later claim with the same member, provider, code and service date,
    # unless it is a replacement (frequency code 7), which legitimately corrects the earlier claim
    key = ["member_id", "provider_id", "procedure_code", "service_date"]
    order = out.sort_values(["submission_date", "claim_id"]).groupby(key).cumcount()
    is_replacement = out.get("claim_frequency", pd.Series("1-Original", index=out.index)).str.startswith("7")
    out["rule_R1"] = (order.reindex(out.index) > 0) & ~is_replacement

    # R2 units above the per-code limit
    limit = out["procedure_code"].map(MAX_UNITS).fillna(1)
    out["rule_R2"] = out["units"] > limit

    # R3 prior auth required but missing
    out["rule_R3"] = out["prior_auth_required"].astype(bool) & ~out["prior_auth_on_file"].astype(bool)

    # (Missing documentation is NOT a pre-payment rule: it can only be known after records are requested.)

    # R4 demographic mismatch
    maternity = out["procedure_code"].isin(MATERNITY_CODES) | out["diagnosis_code"].isin(MATERNITY_DX)
    out["rule_R4"] = maternity & ((out["gender"] == "M") | ~out["age"].between(12, 55))

    # R5 unbundling: component billed on the same day as its comprehensive code, without modifier 59
    day_key = (out["member_id"] + "|" + out["provider_id"] + "|" + out["service_date"].astype(str))
    r6 = pd.Series(False, index=out.index)
    for comprehensive, component in UNBUNDLE_PAIRS:
        days_with_full = set(day_key[out["procedure_code"] == comprehensive])
        r6 |= (out["procedure_code"] == component) & day_key.isin(days_with_full)
    out["rule_R5"] = r6 & (out["modifier"].fillna("").astype(str) != "59")

    # R6 top-level visit for a low-complexity diagnosis
    out["rule_R6"] = (out["procedure_code"] == "99215") & out["diagnosis_code"].isin(LOW_COMPLEXITY_DX)

    hits = out[RULE_COLS]
    out["rules_hit"] = hits.sum(axis=1)
    out["high_rule_hit"] = hits[[f"rule_{r.rule_id}" for r in RULES if r.severity == "High"]].any(axis=1)
    names = [RULE_BY_ID[c.split("_")[1]].name for c in RULE_COLS]
    out["rule_names"] = [[n for n, hit in zip(names, row) if hit] for row in hits.to_numpy()]

    # route each claim to the team that would review it: nurses check medical necessity for hospital stays,
    # surgery, imaging and equipment; certified coders check everything else (coding and billing rules)
    clinical = out["procedure_category"].isin(["Inpatient", "Surgery", "Imaging", "DME"]) | out["rule_R3"]
    out["review_team"] = np.where(clinical, "Nurse (clinical)", "Coder")
    return out


def rule_scorecard(df: pd.DataFrame) -> pd.DataFrame:
    """How often each rule fires, and how often it was right on already-reviewed claims."""
    hist = df[~df["is_pending"]]
    rows = []
    for r in RULES:
        col = f"rule_{r.rule_id}"
        fired_hist = hist[hist[col]]
        fired_queue = df[df["is_pending"] & df[col]]
        rows.append({
            "Rule": f"{r.rule_id} · {r.name}",
            "What it checks": r.plain,
            "Severity": r.severity,
            "Pending claims flagged": len(fired_queue),
            "Pending $ flagged": fired_queue["allowed_amount"].sum(),
            "Historical hits": len(fired_hist),
            "Right when it fires": fired_hist["is_improper"].mean() if len(fired_hist) else None,
            "Suggested action": r.action,
        })
    return pd.DataFrame(rows)
