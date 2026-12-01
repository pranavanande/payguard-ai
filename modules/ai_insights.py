"""AI Risk Intelligence: Gemini explains flags, patterns and provider risk. It never decides.

Every AI answer is cached in SQLite (data/ai_cache.db), so the free-tier quota is spent once per
question. When Gemini is unavailable, a rule-based answer with the same structure is returned,
so the page always works.
"""
from __future__ import annotations

import hashlib
import html
import json
import sqlite3
from datetime import date, datetime

import pandas as pd

from modules.ai_assistant import GeminiUnavailable, ask, get_client
from modules.claims_rules import RULE_BY_ID, RULE_COLS
from modules.pipeline import risk_signals
from utils.glossary import ISSUE_EXPLAINED
from utils.helpers import DATA_DIR, fmt_currency

CACHE_DB = DATA_DIR / "ai_cache.db"
PROMPT_VERSION = "v2"  # bump to invalidate cached answers after changing prompts

SYSTEM = (
    "You are PayGuard AI, an assistant to payment-integrity reviewers at a US health plan. "
    "Your job is to EXPLAIN, never to DECIDE.\n"
    "Rules you must follow:\n"
    "1. Never say a claim should be approved, paid, denied or rejected. Recommend review steps instead.\n"
    "2. Never accuse anyone of fraud. Use careful words such as 'possible', 'may indicate', 'worth checking'.\n"
    "3. Use ONLY the facts provided. Do not invent numbers, codes, people or policies.\n"
    "4. Write for a smart non-expert: plain English, short sentences; briefly explain any US healthcare term "
    "(e.g. 'prior authorization (advance approval from the plan)').\n"
    "5. Always include at least one innocent explanation that could account for the flag.\n"
    "6. Reply with valid JSON only, matching the requested keys."
)


# ------------------------------------------------------------------ cache + usage log
def _db() -> sqlite3.Connection:
    con = sqlite3.connect(CACHE_DB)
    con.execute("CREATE TABLE IF NOT EXISTS answers (key TEXT PRIMARY KEY, kind TEXT, subject TEXT, "
                "payload TEXT, model TEXT, created TEXT)")
    con.execute("CREATE TABLE IF NOT EXISTS calls (day TEXT, kind TEXT, model TEXT, ok INTEGER)")
    return con


def _key(kind: str, facts: dict) -> str:
    raw = json.dumps({"v": PROMPT_VERSION, "kind": kind, "facts": facts}, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()


def cached(kind: str, facts: dict, escape: bool = True) -> dict | None:
    with _db() as con:
        row = con.execute("SELECT payload, model, created FROM answers WHERE key=?",
                          (_key(kind, facts),)).fetchone()
    if not row:
        return None
    out = json.loads(row[0])
    out = _escape(out) if escape else out
    out["_meta"] = {"source": "gemini", "model": row[1], "created": row[2], "cached": True}
    return out


def _store(kind: str, subject: str, facts: dict, payload: dict, model: str) -> None:
    with _db() as con:
        con.execute("INSERT OR REPLACE INTO answers VALUES (?,?,?,?,?,?)",
                    (_key(kind, facts), kind, subject, json.dumps(payload), model,
                     datetime.now().strftime("%d %b %Y %H:%M")))


def _log(kind: str, model: str | None, ok: bool) -> None:
    with _db() as con:
        con.execute("INSERT INTO calls VALUES (?,?,?,?)", (date.today().isoformat(), kind, model or "", int(ok)))


def calls_today() -> int:
    with _db() as con:
        return con.execute("SELECT COUNT(*) FROM calls WHERE day=? AND ok=1", (date.today().isoformat(),)).fetchone()[0]


def ai_configured() -> bool:
    return get_client() is not None


def _generate(kind: str, subject: str, facts: dict, task: str, fallback: dict, force: bool = False,
              use_ai: bool = True) -> dict:
    """Cached AI answer if present; else (if use_ai) ask Gemini; else the rule-based answer.

    use_ai=False never spends quota: it returns a saved AI answer if one exists, otherwise the rule-based one.
    """
    if not force:
        hit = cached(kind, facts)
        if hit:
            return hit
    if not use_ai:
        return {**fallback, "_meta": {"source": "rules", "reason": None}}
    if not ai_configured():
        return {**fallback, "_meta": {"source": "rules", "reason": "No Gemini API key configured."}}
    prompt = f"{task}\n\nFACTS (JSON):\n{json.dumps(facts, indent=1, default=str)}"
    try:
        text = ask(prompt, system=SYSTEM, json_mode=True)
        payload = json.loads(_strip_fences(text))
        if not isinstance(payload, dict):
            raise ValueError("AI reply was not a JSON object")
        model = ask.last_model
        _log(kind, model, True)
        _store(kind, subject, facts, payload, model)
        payload = _escape(payload)
        payload["_meta"] = {"source": "gemini", "model": model, "created": "just now", "cached": False}
        return payload
    except GeminiUnavailable as e:
        _log(kind, None, False)
        return {**fallback, "_meta": {"source": "rules", "reason": e.args[0]}}
    except (json.JSONDecodeError, ValueError):
        _log(kind, ask.last_model, False)
        return {**fallback, "_meta": {"source": "rules", "reason": "The AI reply could not be read; showing the "
                                                                   "rule-based explanation instead."}}
    except Exception as e:  # network / auth problems: never break the page
        _log(kind, None, False)
        return {**fallback, "_meta": {"source": "rules", "reason": f"Gemini error: {str(e)[:160]}"}}


def _escape(obj):
    """HTML-escape every string in an AI reply, since the page renders it as HTML."""
    if isinstance(obj, str):
        return html.escape(obj)
    if isinstance(obj, list):
        return [_escape(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _escape(v) for k, v in obj.items()}
    return obj


def _strip_fences(text: str) -> str:
    t = (text or "").strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else t
        t = t.rsplit("```", 1)[0]
    return t.strip()


# ------------------------------------------------------------------ 1. explain a claim
def claim_facts(row: pd.Series, avg_error_rate: float) -> dict:
    return {
        "claim_id": row["claim_id"],
        "claim_type": row["claim_type"],
        "provider": {"name": row["provider_name"], "type": row["provider_type"], "specialty": row["specialty"],
                     "network": row["network_status"],
                     "past_error_rate": round(float(row["provider_past_error_rate"]), 3),
                     "plan_average_error_rate": round(float(avg_error_rate), 3)},
        "patient": {"age": int(row["age"]), "sex": row["gender"], "plan_type": row["plan_type"]},
        "service": {"code": row["procedure_code"], "description": row["procedure_desc"],
                    "category": row["procedure_category"], "units": int(row["units"])},
        "diagnosis": {"code": row["diagnosis_code"], "description": row["diagnosis_desc"]},
        "money": {"billed": round(float(row["billed_amount"]), 2), "allowed": round(float(row["allowed_amount"]), 2)},
        "dates": {"service": str(row["service_date"].date()), "submitted": str(row["submission_date"].date()),
                  "days_to_bill": int(row["submission_lag_days"])},
        "prior_authorization": {"required": bool(row["prior_auth_required"]),
                                "on_file": bool(row["prior_auth_on_file"])},
        "claim_frequency": row["claim_frequency"], "modifier": row["modifier"] or "none",
        "review_team": row["review_team"],
        "failed_rule_checks": [{"rule": RULE_BY_ID[c.split("_")[1]].name, "meaning": RULE_BY_ID[c.split("_")[1]].plain}
                               for c in RULE_COLS if row[c]],
        "other_warning_signs": risk_signals(row, avg_error_rate),
        "risk_score_0_to_100": int(row["risk_score"]),
        "risk_tier": row["risk_tier"],
        "expected_loss_if_paid_as_billed": round(float(row["expected_loss"]), 2),
    }


CLAIM_TASK = (
    "Explain to a claims reviewer why PayGuard flagged this US health-insurance claim. Return JSON with keys:\n"
    '"summary": 2 sentences in plain English: what was billed and the main concern.\n'
    '"why_flagged": list of 2-4 short bullet strings, each tied to a specific fact.\n'
    '"innocent_explanations": list of 1-3 plausible non-problem explanations.\n'
    '"next_steps": list of 2-4 concrete review steps (e.g. compare with the earlier claim, request operative notes).\n'
    '"documents_to_request": list of 0-3 specific records to ask the provider for.\n'
    '"what_would_clear_it": one sentence: what evidence would show the claim is fine.'
)


def claim_fallback(facts: dict) -> dict:
    rules = facts["failed_rule_checks"]
    first = rules[0]["rule"] if rules else "An unusual overall pattern spotted by the risk model"
    steps, docs = [], []
    for r in rules:
        rule = next(x for x in RULE_BY_ID.values() if x.name == r["rule"])
        steps.append(rule.action)
        docs += {"R1": ["Itemised bill for both claims"], "R2": ["Treatment log showing units given"],
                 "R3": ["Prior authorization number or approval letter"], "R4": ["Patient registration details"],
                 "R5": ["Operative or procedure report"],
                 "R6": ["Visit notes showing the complexity of the visit"]}[rule.rule_id]
    if not steps:
        steps = ["Review the medical records for this visit", "Compare with the provider's usual billing"]
    return {
        "summary": (f"{facts['provider']['name']} billed {fmt_currency(facts['money']['billed'])} for "
                    f"\"{facts['service']['description']}\" for a {facts['patient']['age']}-year-old "
                    f"{facts['patient']['plan_type']} member. Main concern: {first}."),
        "why_flagged": [f"{r['rule']}: {r['meaning']}" for r in rules] + facts["other_warning_signs"][:2]
                       or ["The risk model scored this claim higher than usual based on its overall pattern."],
        "innocent_explanations": ["A corrected or resubmitted claim can look like a duplicate.",
                                  "Paperwork may exist but not yet be attached to the claim."],
        "next_steps": steps[:4],
        "documents_to_request": docs[:3],
        "what_would_clear_it": "Records showing the service was performed as billed and not paid before.",
    }


def explain_claim(row: pd.Series, avg_error_rate: float, use_ai: bool = False, force: bool = False) -> dict:
    facts = claim_facts(row, avg_error_rate)
    return _generate("claim", row["claim_id"], facts, CLAIM_TASK, claim_fallback(facts), force, use_ai)


# ------------------------------------------------------------------ 2. patterns across the queue
def pattern_facts(scored: pd.DataFrame) -> dict:
    hist = scored[~scored["is_pending"]].copy()
    queue = scored[scored["is_pending"]]
    held = queue[queue["risk_tier"].isin(["Critical", "High"])]
    hist["imp_dollars"] = hist["allowed_amount"] * hist["is_improper"]

    months = sorted(hist["submission_month"].unique())
    recent, prior = months[-3:], months[-15:-3]
    bad = hist[hist["is_improper"] == 1]
    trend = []
    for issue in ISSUE_EXPLAINED:
        r = bad[(bad["issue_type"] == issue) & bad["submission_month"].isin(recent)]["allowed_amount"].sum() / 3
        p = bad[(bad["issue_type"] == issue) & bad["submission_month"].isin(prior)]["allowed_amount"].sum() / max(len(prior), 1)
        trend.append({"issue": issue, "meaning": ISSUE_EXPLAINED[issue], "avg_monthly_$_recent_3m": round(r),
                      "avg_monthly_$_prior_12m": round(p), "change_pct": round((r / p - 1) * 100) if p else None})

    prov = (held.groupby(["provider_name", "provider_type"])
            .agg(held_claims=("claim_id", "count"), held_dollars=("allowed_amount", "sum"))
            .reset_index().sort_values("held_dollars", ascending=False).head(6))
    prov_hist = hist.groupby("provider_name")["is_improper"].mean()
    prov["past_error_rate"] = prov["provider_name"].map(prov_hist).round(3)

    by_type = (hist.groupby("provider_type").agg(rate=("is_improper", "mean"), dollars=("imp_dollars", "sum"))
               .round(3).reset_index().sort_values("rate", ascending=False))
    by_net = hist.groupby("network_status")["is_improper"].mean().round(3).to_dict()
    late = hist.assign(late=hist["submission_lag_days"] > 30).groupby("late")["is_improper"].mean().round(3)

    top_n = max(1, int(hist["provider_id"].nunique() * 0.1))
    prov_dollars = hist.groupby("provider_id")["imp_dollars"].sum().sort_values(ascending=False)
    return {
        "plan_improper_rate": round(float(hist["is_improper"].mean()), 4),
        "pending_queue": {"claims": len(queue), "dollars": round(float(queue["allowed_amount"].sum())),
                          "held_claims": len(held), "held_dollars": round(float(held["allowed_amount"].sum()))},
        "issue_trend_recent_vs_prior": trend,
        "providers_with_most_held_dollars": prov.to_dict("records"),
        "improper_rate_by_provider_type": by_type.to_dict("records"),
        "improper_rate_by_network_status": by_net,
        "improper_rate_late_vs_on_time_claims": {"billed_over_30_days_late": float(late.get(True, 0)),
                                                 "billed_within_30_days": float(late.get(False, 0))},
        "share_of_improper_dollars_from_top_10pct_providers":
            round(float(prov_dollars.head(top_n).sum() / max(prov_dollars.sum(), 1)), 3),
    }


PATTERN_TASK = (
    "You are briefing the head of payment integrity at a US health plan. From these facts, identify the most "
    "important patterns. Return JSON with keys:\n"
    '"headline": one sentence, the single most important takeaway.\n'
    '"patterns": list of 3-5 objects, each {"title": short, "evidence": one sentence quoting the numbers, '
    '"why_it_matters": one sentence, "suggested_action": one sentence}.\n'
    '"watchlist": list of up to 3 provider names worth a closer look, each as {"provider": name, "reason": short}.\n'
    '"caveat": one sentence on the limits of this analysis.'
)


def pattern_fallback(f: dict) -> dict:
    growing = sorted([t for t in f["issue_trend_recent_vs_prior"] if t["change_pct"] is not None],
                     key=lambda t: t["change_pct"], reverse=True)
    top_type = f["improper_rate_by_provider_type"][0]
    late = f["improper_rate_late_vs_on_time_claims"]
    patterns = [
        {"title": "A few providers drive most of the problem",
         "evidence": f"The top 10% of providers account for {f['share_of_improper_dollars_from_top_10pct_providers']:.0%} "
                     "of improper dollars.",
         "why_it_matters": "Focused reviews on a short list give the biggest return.",
         "suggested_action": "Put the top providers on targeted pre-payment review and send billing education."},
        {"title": f"{top_type['provider_type']} has the highest error rate",
         "evidence": f"{top_type['rate']:.1%} of their claims were improper vs {f['plan_improper_rate']:.1%} plan-wide.",
         "why_it_matters": "Billing rules for this provider type may be misunderstood.",
         "suggested_action": "Review the most common errors for this group and share guidance."},
        {"title": "Late claims are riskier",
         "evidence": f"Claims billed over 30 days late were improper {late['billed_over_30_days_late']:.1%} of the time "
                     f"vs {late['billed_within_30_days']:.1%} for on-time claims.",
         "why_it_matters": "Late re-billing is a common source of duplicates.",
         "suggested_action": "Run a duplicate check on every claim billed more than 30 days after treatment."},
    ]
    if growing:
        g = growing[0]
        patterns.insert(1, {"title": f"{g['issue']} is changing fastest",
                            "evidence": f"Average monthly improper dollars moved {g['change_pct']:+d}% in the last 3 "
                                        "months vs the prior 12.",
                            "why_it_matters": g["meaning"] + ".",
                            "suggested_action": "Check whether a rule or provider change explains the shift."})
    return {
        "headline": (f"{f['pending_queue']['held_claims']} pending claims worth "
                     f"{fmt_currency(f['pending_queue']['held_dollars'])} need review, and a small group of "
                     "providers explains most of the risk."),
        "patterns": patterns,
        "watchlist": [{"provider": p["provider_name"],
                       "reason": f"{p['held_claims']} held claims worth {fmt_currency(p['held_dollars'])}"}
                      for p in f["providers_with_most_held_dollars"][:3]],
        "caveat": "Based on synthetic data and past review outcomes; patterns show where to look, not who is at fault.",
    }


def explain_patterns(scored: pd.DataFrame, use_ai: bool = False, force: bool = False) -> dict:
    facts = pattern_facts(scored)
    return _generate("patterns", "queue", facts, PATTERN_TASK, pattern_fallback(facts), force, use_ai)


# ------------------------------------------------------------------ 3. provider briefing
def provider_facts(scored: pd.DataFrame, provider_id: str) -> dict:
    p = scored[scored["provider_id"] == provider_id]
    hist, queue = p[~p["is_pending"]], p[p["is_pending"]]
    all_hist = scored[~scored["is_pending"]]
    peers = all_hist[all_hist["provider_type"] == p["provider_type"].iloc[0]]
    issues = hist[hist["is_improper"] == 1]["issue_type"].value_counts().to_dict()
    em = hist[hist["procedure_category"] == "E&M"]
    peer_em = peers[peers["procedure_category"] == "E&M"]
    return {
        "provider": {"name": p["provider_name"].iloc[0], "type": p["provider_type"].iloc[0],
                     "specialty": p["specialty"].iloc[0], "state": p["state"].iloc[0],
                     "network": p["network_status"].iloc[0], "years_in_network": int(p["years_in_network"].iloc[0])},
        "history": {"claims_reviewed": len(hist), "improper_rate": round(float(hist["is_improper"].mean()), 3),
                    "peer_improper_rate": round(float(peers["is_improper"].mean()), 3),
                    "plan_improper_rate": round(float(all_hist["is_improper"].mean()), 3),
                    "improper_dollars": round(float((hist["allowed_amount"] * hist["is_improper"]).sum())),
                    "issues_found": issues,
                    "top_level_visit_share": round(float((em["procedure_code"] == "99215").mean()), 3) if len(em) else None,
                    "peer_top_level_visit_share": round(float((peer_em["procedure_code"] == "99215").mean()), 3)
                    if len(peer_em) else None},
        "pending_queue": {"claims": len(queue), "dollars": round(float(queue["allowed_amount"].sum())),
                          "held_claims": int(queue["risk_tier"].isin(["Critical", "High"]).sum()),
                          "top_services": queue["procedure_desc"].value_counts().head(3).to_dict()},
    }


PROVIDER_TASK = (
    "Prepare a short briefing for a reviewer about this US healthcare provider's billing. Return JSON with keys:\n"
    '"summary": 2 sentences: how this provider compares with peers.\n'
    '"concerns": list of 1-4 specific concerns, each tied to a number in the facts (empty list if none).\n'
    '"strengths": list of 0-2 things that look normal or good.\n'
    '"questions_for_provider": list of 2-3 neutral, non-accusatory questions the plan could ask.\n'
    '"recommended_actions": list of 1-3 proportionate actions, chosen from: monitor only, billing education '
    'letter, targeted pre-payment review of specific services, records audit of a sample of past claims.'
)


def provider_fallback(f: dict) -> dict:
    h = f["history"]
    ratio = h["improper_rate"] / h["peer_improper_rate"] if h["peer_improper_rate"] else 1
    concerns = []
    if ratio >= 1.5:
        concerns.append(f"Improper rate {h['improper_rate']:.1%} is {ratio:.1f}× the peer average "
                        f"({h['peer_improper_rate']:.1%}).")
    if h["issues_found"]:
        top = max(h["issues_found"], key=h["issues_found"].get)
        concerns.append(f"Most common issue: {top.lower()} ({h['issues_found'][top]} claims).")
    if h["top_level_visit_share"] and h["peer_top_level_visit_share"] and \
            h["top_level_visit_share"] > 1.5 * h["peer_top_level_visit_share"]:
        concerns.append(f"{h['top_level_visit_share']:.0%} of office visits billed at the top level vs "
                        f"{h['peer_top_level_visit_share']:.0%} for peers.")
    actions = (["Targeted pre-payment review of the services with the most errors",
                "Billing education letter explaining the common errors"] if ratio >= 1.5
               else ["Monitor only: no unusual pattern compared with peers"])
    return {
        "summary": (f"{f['provider']['name']} ({f['provider']['type'].lower()}) had {h['improper_rate']:.1%} of "
                    f"{h['claims_reviewed']} reviewed claims found improper, vs {h['peer_improper_rate']:.1%} for "
                    "similar providers."),
        "concerns": concerns,
        "strengths": ["Most claims are paid without issue."] if h["improper_rate"] < 0.5 else [],
        "questions_for_provider": ["Can you walk us through how claims are checked before submission?",
                                   "Are corrected claims marked as replacements rather than sent as new bills?"],
        "recommended_actions": actions,
    }


def explain_provider(scored: pd.DataFrame, provider_id: str, use_ai: bool = False, force: bool = False) -> dict:
    facts = provider_facts(scored, provider_id)
    return _generate("provider", provider_id, facts, PROVIDER_TASK, provider_fallback(facts), force, use_ai)


# ------------------------------------------------------------------ 4. hospital value briefing
def hospital_value_facts(card: pd.DataFrame, by_type: pd.DataFrame, provider_id: str) -> dict:
    h = card[card.provider_id == provider_id].iloc[0]
    return {
        "hospital": h["provider_name"], "state": h["state"], "network": h["network_status"],
        "episodes": int(h["episodes"]), "value_group": h["quadrant"],
        "quality_percentile": int(h["quality_pct"]),
        "spend_vs_benchmark_pct": round(float((h["cost_index"] - 1) * 100), 1),
        "readmissions_30d": {"rate": round(float(h["readmit"]), 3), "expected_for_case_mix": round(float(h["exp_readmit"]), 3)},
        "complications": {"rate": round(float(h["complication"]), 3), "expected": round(float(h["exp_complication"]), 3)},
        "follow_up_within_7_days": {"rate": round(float(h["followup"]), 3), "expected": round(float(h["exp_followup"]), 3)},
        "avg_length_of_stay_days": {"value": round(float(h["los"]), 1), "expected": round(float(h["exp_los"]), 1)},
        "patient_satisfaction_out_of_5": round(float(h["satisfaction"]), 2),
        "network_hospitals": len(card),
        "episode_mix": by_type.to_dict("records"),
    }


HOSPITAL_TASK = (
    "Write a value-based-care briefing about this US hospital for a health plan's network manager. "
    "'Expected' rates are adjusted for the hospital's mix of patients. Return JSON with keys:\n"
    '"summary": 2 sentences: how this hospital compares on cost and quality.\n'
    '"strengths": list of 0-3 items, each citing a number.\n'
    '"improvement_areas": list of 0-3 items, each citing a number.\n'
    '"likely_drivers": list of 1-3 plausible operational reasons (phrased as possibilities, e.g. discharge planning).\n'
    '"collaboration_ideas": list of 2-3 constructive, partnership-style actions the plan and hospital could take '
    "(e.g. share readmission data, care-transition programme, bundled-payment pilot)."
)


def hospital_value_fallback(f: dict) -> dict:
    r, c, fu = f["readmissions_30d"], f["complications"], f["follow_up_within_7_days"]
    strengths, gaps = [], []
    (strengths if r["rate"] <= r["expected_for_case_mix"] else gaps).append(
        f"30-day readmissions {r['rate']:.0%} vs {r['expected_for_case_mix']:.0%} expected.")
    (strengths if c["rate"] <= c["expected"] else gaps).append(
        f"Complications {c['rate']:.0%} vs {c['expected']:.0%} expected.")
    (strengths if fu["rate"] >= fu["expected"] else gaps).append(
        f"Follow-up within 7 days {fu['rate']:.0%} vs {fu['expected']:.0%} expected.")
    return {
        "summary": (f"{f['hospital']} spends {f['spend_vs_benchmark_pct']:+.1f}% vs benchmark for the same types of stay "
                    f"and scores better than {f['quality_percentile']}% of network hospitals on quality. "
                    f"It falls in the '{f['value_group']}' group."),
        "strengths": strengths, "improvement_areas": gaps,
        "likely_drivers": ["Discharge planning and follow-up appointments after leaving hospital",
                           "Complication prevention during the stay"],
        "collaboration_ideas": ["Share monthly readmission reports with the hospital's quality team",
                                "Pilot a care-transition programme (follow-up call within 48 hours of discharge)",
                                "Discuss a bundled-payment pilot for its most common type of stay"],
    }


def explain_hospital_value(card: pd.DataFrame, outcomes: pd.DataFrame, provider_id: str,
                           use_ai: bool = False, force: bool = False) -> dict:
    mix = (outcomes[outcomes.provider_id == provider_id].groupby("episode_type")
           .agg(episodes=("episode_id", "count"), avg_cost=("episode_cost", "mean"),
                readmit_rate=("readmitted_30d", "mean")).round(3).reset_index())
    facts = hospital_value_facts(card, mix, provider_id)
    return _generate("hospital_value", provider_id, facts, HOSPITAL_TASK, hospital_value_fallback(facts), force, use_ai)
