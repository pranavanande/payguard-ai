"""AI Healthcare Analyst: plain-English question → safe SQL → result → plain-English answer.

Safety layers (each one alone would block a harmful query):
1. Gemini is told to write a single read-only SELECT over a fixed list of tables.
2. validate_sql() rejects anything that is not one SELECT/WITH statement, uses a write/admin keyword,
   or touches a table outside the allowlist; it also caps the number of rows returned.
3. The database is opened read-only (SQLite mode=ro) with a time limit, so even a query that slipped
   through could not change data or run forever.
"""
from __future__ import annotations

import html
import json
import re
import sqlite3

import pandas as pd

from modules import ai_insights as ai
from modules.ai_assistant import GeminiUnavailable, ask
from utils.helpers import DB_PATH

ALLOWED_TABLES = {"claims", "providers", "members", "outcomes", "claim_scores"}
FORBIDDEN = re.compile(r"\b(insert|update|delete|drop|alter|create|replace|attach|detach|pragma|vacuum|reindex|"
                       r"truncate|grant|load_extension|writefile|readfile)\b", re.I)
MAX_ROWS = 200

SCHEMA = """
SQLite database of a US health plan's claims (synthetic). Tables and columns:

claims — one row per claim (bill) from a provider
  claim_id, member_id, provider_id, episode_id (links to outcomes, may be NULL),
  claim_type ('Professional','Institutional - Inpatient','Institutional - Outpatient'),
  service_date, submission_date (TEXT 'YYYY-MM-DD HH:MM:SS'; use strftime('%Y-%m', submission_date) for months),
  claim_frequency ('1-Original','7-Replacement'), procedure_code, procedure_desc,
  procedure_category ('E&M','Lab','Imaging','Surgery','Cardiology','Pulmonary','Therapy','DME','Drug','Maternity','Inpatient'),
  modifier, diagnosis_code, diagnosis_desc, units, los_days,
  billed_amount (provider's list price), allowed_amount (what the plan owes under contract — use for money),
  paid_amount (NULL for pending), prior_auth_required (0/1), prior_auth_on_file (0/1),
  plan_type ('Commercial','Medicare Advantage','Medicaid'), age, gender ('F','M'),
  review_outcome ('Paid','Adjusted','Denied','Pending'),
  issue_type ('None', 'Unknown' for pending, or one of: 'Duplicate claim','Upcoding','Unbundling',
              'Excessive units','Missing documentation','No prior authorization','Demographic mismatch'),
  is_improper (1 = found improper on review, 0 = proper, NULL for pending claims)
providers — provider_id, provider_name, npi, provider_type ('Physician Group','Hospital','Outpatient Clinic',
  'Laboratory','DME Supplier'), specialty, state, network_status ('In-Network','Out-of-Network'), years_in_network
members — member_id, age, gender, plan_type, state, chronic_conditions
outcomes — one row per hospital episode: episode_id, member_id, provider_id (hospital), episode_type
  ('Joint Replacement','Heart Failure','COPD','Cardiac Stent','Maternity','Sepsis'), drg_code, episode_start,
  episode_end, length_of_stay, episode_cost, readmitted_30d (0/1), er_visits_90d, complication (0/1),
  followup_within_7d (0/1), patient_satisfaction (1-5)
claim_scores — PayGuard's pre-payment scores, one row per claim: claim_id, risk_score (0-100),
  risk_tier ('Critical','High','Medium','Low'), expected_loss ($), review_team ('Coder','Nurse (clinical)'),
  rules_hit, failed_rules (text), recommended_action

Conventions: "improper rate" = AVG(is_improper) over resolved claims (review_outcome <> 'Pending').
"Improper dollars" = SUM(allowed_amount) WHERE is_improper = 1. The pending queue = review_outcome = 'Pending'.
"""

SQL_SYSTEM = (
    "You translate questions about US health-plan claims into ONE SQLite SELECT query. Rules:\n"
    "- Read-only: a single SELECT (WITH ... SELECT allowed). Never modify data.\n"
    "- Use only the tables and columns in the schema. Join providers to show provider_name instead of IDs.\n"
    "- Round money to 0 decimals and rates to 4 decimals; give columns short readable aliases.\n"
    "- Return at most 50 rows; ORDER results meaningfully.\n"
    "- If the question cannot be answered from this data, set sql to null and explain why.\n"
    "Reply with JSON only: {\"sql\": string|null, \"title\": short chart title, "
    "\"chart\": \"bar\"|\"line\"|\"none\", \"note\": one sentence on any assumption you made}."
)

ANSWER_SYSTEM = (
    "You are a healthcare data analyst explaining a query result to a non-expert manager at a US health plan. "
    "Use only the numbers in the result. Plain English, at most 3 sentences, lead with the direct answer. "
    "Never recommend paying or denying a specific claim, and never accuse anyone of fraud. "
    'Reply with JSON only: {"answer": string, "caveat": one short sentence or empty string}.'
)


# ------------------------------------------------------------------ validation + execution
def validate_sql(sql: str) -> str:
    """Return a safe, row-capped version of the query or raise ValueError explaining why it was blocked."""
    if not sql or not sql.strip():
        raise ValueError("Empty query.")
    s = re.sub(r"--[^\n]*|/\*.*?\*/", " ", sql, flags=re.S).strip().rstrip(";").strip()
    if ";" in s:
        raise ValueError("Only one statement is allowed.")
    if not re.match(r"^(select|with)\b", s, re.I):
        raise ValueError("Only SELECT queries are allowed.")
    code_only = re.sub(r"'(?:[^']|'')*'", "''", s)   # ignore words inside quoted text, e.g. LIKE '%Drop%'
    if FORBIDDEN.search(code_only):
        raise ValueError("The query contains a keyword that could change the database.")
    ctes = {m.lower() for m in re.findall(r"(?:with|,)\s*([A-Za-z_]\w*)\s+as\s*\(", code_only, re.I)}
    used = {t.lower() for t in re.findall(r"\b(?:from|join)\s+([A-Za-z_][\w.]*)", code_only, re.I)}
    bad = used - ALLOWED_TABLES - ctes
    if bad:
        raise ValueError(f"Tables not allowed: {', '.join(sorted(bad))}.")
    if "sqlite_" in code_only.lower() or "pragma_" in code_only.lower():
        raise ValueError("System tables and functions are not allowed.")
    return f"SELECT * FROM ({s}) LIMIT {MAX_ROWS}"


def run_safe(sql: str, max_steps: int = 5_000_000) -> pd.DataFrame:
    safe = validate_sql(sql)
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    steps = {"n": 0}

    def guard():  # abort runaway queries
        steps["n"] += 1
        return 1 if steps["n"] > max_steps / 1000 else 0

    con.set_progress_handler(guard, 1000)
    try:
        return pd.read_sql_query(safe, con)
    finally:
        con.close()


# ------------------------------------------------------------------ Gemini steps (cached)
def _cached_call(kind: str, facts: dict, system: str, prompt: str, escape: bool) -> tuple[dict, str, bool]:
    """escape=False for SQL (must stay exact); True for text shown on the page."""
    hit = ai.cached(kind, facts, escape=escape)
    if hit:
        meta = hit.pop("_meta")
        return hit, meta.get("model"), True
    text = ask(prompt, system=system, json_mode=True)
    payload = json.loads(ai._strip_fences(text))
    if not isinstance(payload, dict):
        raise ValueError("Reply was not a JSON object")
    ai._log(kind, ask.last_model, True)
    ai._store(kind, facts.get("question", "")[:80], facts, payload, ask.last_model)
    return (ai._escape(payload) if escape else payload), ask.last_model, False


def write_sql(question: str, error: str | None = None, previous_sql: str | None = None) -> tuple[dict, str, bool]:
    facts = {"question": question.strip(), "error": error, "previous_sql": previous_sql}
    prompt = f"SCHEMA:\n{SCHEMA}\nQUESTION: {question.strip()}"
    if error:
        prompt += f"\n\nYour previous query failed.\nQUERY: {previous_sql}\nERROR: {error}\nFix it."
    return _cached_call("sql", facts, SQL_SYSTEM, prompt, escape=False)


def explain(question: str, sql: str, df: pd.DataFrame) -> tuple[dict, str, bool]:
    preview = df.head(25).to_csv(index=False)
    facts = {"question": question.strip(), "sql": sql, "result": preview}
    prompt = (f"QUESTION: {question}\nSQL USED: {sql}\nRESULT ({len(df)} rows, first 25 shown as CSV):\n{preview}")
    return _cached_call("sql_answer", facts, ANSWER_SYSTEM, prompt, escape=True)


def auto_summary(df: pd.DataFrame) -> str:
    """Rule-based one-line answer when Gemini is unavailable."""
    if df.empty:
        return "The query ran but returned no rows."
    first = df.iloc[0]
    parts = [f"{c}: {_fmt(v)}" for c, v in first.items()][:4]
    return html.escape(f"{len(df)} row{'s' if len(df) != 1 else ''} returned. Top result: " + ", ".join(parts) + ".")


def _fmt(v) -> str:
    if isinstance(v, float):
        return f"{v:.2%}" if 0 < abs(v) < 1 else f"{v:,.0f}"
    if isinstance(v, int):
        return f"{v:,}"
    return str(v)


def answer(question: str, use_ai: bool = True) -> dict:
    """Full pipeline for a free-text question. Never raises: returns a dict with what happened."""
    out = {"question": question, "sql": None, "df": None, "answer": None, "caveat": "", "title": question,
           "chart": "bar", "note": "", "source": "gemini", "error": None, "model": None, "cached": False}
    if not ai.ai_configured() or not use_ai:
        out.update(source="none", error="Gemini isn't available, so free-text questions are off. Try one of the "
                                        "example questions above; they work without AI.")
        return out
    try:
        spec, model, was_cached = write_sql(question)
        out.update(model=model, cached=was_cached, title=spec.get("title") or question,
                   chart=spec.get("chart", "bar"), note=spec.get("note", ""))
        if not spec.get("sql"):
            out.update(error=spec.get("note") or "This question can't be answered from the available data.")
            return out
        sql = spec["sql"]
        try:
            df = run_safe(sql)
        except ValueError:
            raise
        except Exception as e:  # SQL error: one repair attempt
            spec, model, _ = write_sql(question, error=str(e)[:300], previous_sql=sql)
            sql = spec.get("sql")
            if not sql:
                raise ValueError(spec.get("note") or "Could not build a working query.")
            df = run_safe(sql)
        out.update(sql=sql, df=df)
        try:
            exp, _, _ = explain(question, sql, df)
            out.update(answer=exp.get("answer"), caveat=exp.get("caveat", ""))
        except Exception:
            out.update(answer=auto_summary(df))
    except GeminiUnavailable as e:
        out.update(source="none", error=e.args[0] + " Try an example question; they work without AI.")
    except ValueError as e:
        out.update(error=f"Blocked or failed safely: {e}")
    except Exception as e:
        out.update(error=f"Something went wrong: {str(e)[:200]}")
    return out


# ------------------------------------------------------------------ vetted examples (work without Gemini)
def _m(v: float) -> str:
    return f"${v / 1e6:.1f}M" if v >= 1e6 else f"${v / 1e3:.0f}K" if v >= 1e3 else f"${v:,.0f}"


def _sum_providers(d):
    share = d.improper_dollars.head(3).sum() / d.improper_dollars.sum()
    return (f"{d.provider.iloc[0]} has the most improper dollars ({_m(d.improper_dollars.iloc[0])} across "
            f"{d.improper_claims.iloc[0]} claims). The top 3 account for {share:.0%} of the top-10 total.")


def _sum_plan(d):
    return (f"{d.plan_type.iloc[0]} has the highest improper rate at {d.improper_rate.iloc[0]:.1%}, and "
            f"{d.plan_type.iloc[-1]} the lowest at {d.improper_rate.iloc[-1]:.1%}.")


def _sum_tiers(d):
    held = d[d.risk_tier.isin(["Critical", "High"])]
    return (f"{int(held.claims.sum())} pending claims worth {_m(held.pending_dollars.sum())} are Critical or High risk "
            f"and should be checked before payment; {_m(d[d.risk_tier == 'Low'].pending_dollars.sum())} is Low risk.")


def _sum_month(d):
    hi = d.loc[d.improper_dollars.idxmax()]
    return (f"Improper dollars averaged {_m(d.improper_dollars.mean())} a month, peaking at "
            f"{_m(hi.improper_dollars)} in {hi.month}.")


def _sum_readmit(d):
    return (f"{d.hospital.iloc[0]} has the highest 30-day readmission rate ({d.readmission_rate.iloc[0]:.0%} of "
            f"{d.episodes.iloc[0]} episodes).")


def _sum_dups(d):
    return (f"{d.service.iloc[0]} costs the most in duplicate billing ({_m(d.duplicate_dollars.iloc[0])} across "
            f"{d.duplicate_claims.iloc[0]} claims), because each duplicate of an expensive service is costly.")


def _sum_cost(d):
    return (f"{d.episode_type.iloc[0]} is the most expensive type of stay ({_m(d.avg_cost.iloc[0])} on average) and "
            f"{d.episode_type.iloc[-1]} the cheapest ({_m(d.avg_cost.iloc[-1])}).")


def _sum_team(d):
    parts = [f"{r.review_team}: {r.held_claims} claims ({_m(r.held_dollars)})" for r in d.itertuples()]
    return "Held claims split as " + "; ".join(parts) + ". Nurse reviews are fewer but higher-value."


EXAMPLES = [
    {"q": "Which 10 providers have the most improper dollars?", "label": "Top providers by improper $", "summary": _sum_providers, "chart": "bar",
     "title": "Top 10 providers by improper dollars",
     "sql": """SELECT p.provider_name AS provider, ROUND(SUM(c.allowed_amount), 0) AS improper_dollars,
       COUNT(*) AS improper_claims
FROM claims c JOIN providers p ON p.provider_id = c.provider_id
WHERE c.is_improper = 1
GROUP BY p.provider_name ORDER BY improper_dollars DESC LIMIT 10"""},
    {"q": "What is the improper payment rate by plan type?", "label": "Improper rate by plan type", "summary": _sum_plan, "chart": "bar",
     "title": "Improper payment rate by plan type",
     "sql": """SELECT plan_type, ROUND(AVG(is_improper), 4) AS improper_rate, COUNT(*) AS resolved_claims
FROM claims WHERE review_outcome <> 'Pending'
GROUP BY plan_type ORDER BY improper_rate DESC"""},
    {"q": "How much money is waiting in the pending queue by risk tier?", "label": "Pending $ by risk tier", "summary": _sum_tiers, "chart": "bar",
     "title": "Pending dollars by risk tier",
     "sql": """SELECT s.risk_tier, COUNT(*) AS claims, ROUND(SUM(c.allowed_amount), 0) AS pending_dollars
FROM claims c JOIN claim_scores s ON s.claim_id = c.claim_id
WHERE c.review_outcome = 'Pending'
GROUP BY s.risk_tier
ORDER BY CASE s.risk_tier WHEN 'Critical' THEN 1 WHEN 'High' THEN 2 WHEN 'Medium' THEN 3 ELSE 4 END"""},
    {"q": "How have improper dollars changed month by month?", "label": "Improper $ by month", "summary": _sum_month, "chart": "line",
     "title": "Improper dollars by month",
     "sql": """SELECT strftime('%Y-%m', submission_date) AS month,
       ROUND(SUM(CASE WHEN is_improper = 1 THEN allowed_amount ELSE 0 END), 0) AS improper_dollars
FROM claims WHERE review_outcome <> 'Pending'
GROUP BY month ORDER BY month"""},
    {"q": "Which hospitals have the highest 30-day readmission rate?", "label": "Readmissions by hospital", "summary": _sum_readmit, "chart": "bar",
     "title": "30-day readmission rate by hospital (top 10)",
     "sql": """SELECT p.provider_name AS hospital, ROUND(AVG(o.readmitted_30d), 4) AS readmission_rate,
       COUNT(*) AS episodes
FROM outcomes o JOIN providers p ON p.provider_id = o.provider_id
GROUP BY p.provider_name ORDER BY readmission_rate DESC LIMIT 10"""},
    {"q": "Which services are most often billed as duplicates?", "label": "Most duplicated services", "summary": _sum_dups, "chart": "bar",
     "title": "Duplicate claims by service",
     "sql": """SELECT procedure_desc AS service, COUNT(*) AS duplicate_claims,
       ROUND(SUM(allowed_amount), 0) AS duplicate_dollars
FROM claims WHERE issue_type = 'Duplicate claim'
GROUP BY procedure_desc ORDER BY duplicate_dollars DESC LIMIT 10"""},
    {"q": "What does each type of hospital stay cost on average?", "label": "Cost by type of stay", "summary": _sum_cost, "chart": "bar",
     "title": "Average episode cost by type of stay",
     "sql": """SELECT episode_type, ROUND(AVG(episode_cost), 0) AS avg_cost, COUNT(*) AS episodes,
       ROUND(AVG(readmitted_30d), 4) AS readmission_rate
FROM outcomes GROUP BY episode_type ORDER BY avg_cost DESC"""},
    {"q": "How many held claims go to coders vs nurses?", "label": "Held claims: coders vs nurses", "summary": _sum_team, "chart": "bar",
     "title": "Held claims by review team",
     "sql": """SELECT s.review_team, COUNT(*) AS held_claims, ROUND(SUM(c.allowed_amount), 0) AS held_dollars
FROM claim_scores s JOIN claims c ON c.claim_id = s.claim_id
WHERE c.review_outcome = 'Pending' AND s.risk_tier IN ('Critical', 'High')
GROUP BY s.review_team"""},
]


def run_example(ex: dict, use_ai: bool = False) -> dict:
    df = run_safe(ex["sql"])
    out = {"question": ex["q"], "sql": ex["sql"], "df": df, "title": ex["title"], "chart": ex["chart"],
           "note": "", "caveat": "", "error": None, "model": None, "cached": False, "source": "example",
           "answer": html.escape(ex["summary"](df)) if not df.empty else auto_summary(df)}
    hit = ai.cached("sql_answer", {"question": ex["q"].strip(), "sql": ex["sql"], "result": df.head(25).to_csv(index=False)})
    if hit:
        out.update(answer=hit.get("answer"), caveat=hit.get("caveat", ""), source="example+ai",
                   model=hit["_meta"].get("model"), cached=True)
    elif use_ai and ai.ai_configured():
        try:
            exp, model, was_cached = explain(ex["q"], ex["sql"], df)
            out.update(answer=exp.get("answer"), caveat=exp.get("caveat", ""), source="example+ai", model=model,
                       cached=was_cached)
        except Exception:
            pass
    return out
