"""Synthetic healthcare claims generator for PayGuard AI.

Creates four linked CSVs in data/:
  providers.csv  - billing providers with specialty, network status, state
  members.csv    - plan members with age, gender, plan type
  claims.csv     - claim lines with known payment-integrity issues injected
  outcomes.csv   - episode-level cost and quality outcomes (value-based care)

Historical claims carry a known review outcome (used to train the ML model);
the most recent month is the pre-payment queue with outcome "Pending".

Run:  python -m modules.data_generator
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

SEED = 42
N_PROVIDERS = 160
N_MEMBERS = 9000
N_CLAIMS = 24000
START, END = pd.Timestamp("2024-11-15"), pd.Timestamp("2026-10-31")
WINDOW_START = pd.Timestamp("2025-01-01")  # first submission date kept (avoids a partial first month)
QUEUE_START = pd.Timestamp("2026-10-01")  # claims from here on are pending pre-payment review

STATES = ["IL", "TX", "OK", "NM", "MT", "CA", "NY", "FL", "OH", "GA"]
PLAN_TYPES = {"Commercial": 0.55, "Medicare Advantage": 0.30, "Medicaid": 0.15}

# Provider types -> specialties they can have
PROVIDER_TYPES = {
    "Physician Group": ["Internal Medicine", "Family Medicine", "Cardiology", "Orthopedics",
                        "Pulmonology", "Endocrinology", "OB/GYN"],
    "Hospital": ["Acute Care Hospital"],
    "Outpatient Clinic": ["Urgent Care", "Physical Therapy", "Imaging Center"],
    "Laboratory": ["Clinical Laboratory"],
    "DME Supplier": ["Durable Medical Equipment"],
}
TYPE_WEIGHTS = {"Physician Group": 0.55, "Hospital": 0.12, "Outpatient Clinic": 0.18,
                "Laboratory": 0.08, "DME Supplier": 0.07}

# Procedure catalogue: code -> (short description, category, base price USD, typical max units, specialties)
PROCEDURES = {
    "99212": ("Office visit, established, low", "E&M", 75, 1, "physician"),
    "99213": ("Office visit, established, moderate-low", "E&M", 110, 1, "physician"),
    "99214": ("Office visit, established, moderate", "E&M", 165, 1, "physician"),
    "99215": ("Office visit, established, high", "E&M", 230, 1, "physician"),
    "99203": ("Office visit, new patient, moderate-low", "E&M", 150, 1, "physician"),
    "99204": ("Office visit, new patient, moderate", "E&M", 235, 1, "physician"),
    "99284": ("ER visit, high severity", "E&M", 420, 1, "urgent"),
    "93000": ("Electrocardiogram, complete", "Cardiology", 45, 1, "Cardiology"),
    "93306": ("Echocardiogram, complete", "Cardiology", 520, 1, "Cardiology"),
    "92928": ("Coronary stent placement", "Cardiology", 6200, 1, "Cardiology"),
    "27447": ("Total knee replacement", "Surgery", 14500, 1, "Orthopedics"),
    "27130": ("Total hip replacement", "Surgery", 15200, 1, "Orthopedics"),
    "29881": ("Knee arthroscopy with meniscectomy", "Surgery", 3100, 1, "Orthopedics"),
    "94010": ("Spirometry", "Pulmonary", 60, 1, "Pulmonology"),
    "94640": ("Inhalation treatment", "Pulmonary", 35, 4, "Pulmonology"),
    "97110": ("Therapeutic exercise, 15 min", "Therapy", 40, 4, "Physical Therapy"),
    "97140": ("Manual therapy, 15 min", "Therapy", 38, 3, "Physical Therapy"),
    "71046": ("Chest X-ray, 2 views", "Imaging", 85, 1, "Imaging Center"),
    "72148": ("MRI lumbar spine", "Imaging", 1150, 1, "Imaging Center"),
    "74177": ("CT abdomen and pelvis with contrast", "Imaging", 980, 1, "Imaging Center"),
    "80053": ("Comprehensive metabolic panel", "Lab", 32, 1, "Clinical Laboratory"),
    "80048": ("Basic metabolic panel", "Lab", 24, 1, "Clinical Laboratory"),
    "83036": ("Hemoglobin A1c", "Lab", 28, 1, "Clinical Laboratory"),
    "85025": ("Complete blood count", "Lab", 18, 1, "Clinical Laboratory"),
    "E0601": ("CPAP device", "DME", 950, 1, "Durable Medical Equipment"),
    "E0114": ("Crutches, pair", "DME", 70, 1, "Durable Medical Equipment"),
    "K0001": ("Standard wheelchair", "DME", 620, 1, "Durable Medical Equipment"),
    "59400": ("Routine obstetric care, vaginal delivery", "Maternity", 4200, 1, "OB/GYN"),
    "J1885": ("Ketorolac injection, 15 mg", "Drug", 12, 4, "urgent"),
    "J3490": ("Unclassified drug injection", "Drug", 150, 2, "physician"),
}
# Inpatient DRGs for hospitals: code -> (description, base price, episode type)
DRGS = {
    "470": ("Major joint replacement w/o MCC", 18500, "Joint Replacement"),
    "291": ("Heart failure & shock w MCC", 14800, "Heart Failure"),
    "293": ("Heart failure & shock w/o CC/MCC", 7200, "Heart Failure"),
    "190": ("COPD w MCC", 10900, "COPD"),
    "192": ("COPD w/o CC/MCC", 6100, "COPD"),
    "247": ("Coronary stent w/o MCC", 21500, "Cardiac Stent"),
    "807": ("Vaginal delivery w/o sterilization", 8900, "Maternity"),
    "871": ("Sepsis w MCC", 19800, "Sepsis"),
    "872": ("Sepsis w/o MCC", 10400, "Sepsis"),
}
DIAGNOSES = {
    "E11.9": "Type 2 diabetes without complications",
    "I10": "Essential hypertension",
    "I50.9": "Heart failure, unspecified",
    "I25.10": "Coronary artery disease",
    "J44.1": "COPD with exacerbation",
    "J06.9": "Acute upper respiratory infection",
    "M17.11": "Primary osteoarthritis, right knee",
    "M16.11": "Primary osteoarthritis, right hip",
    "M54.5": "Low back pain",
    "S83.241A": "Medial meniscus tear",
    "G47.33": "Obstructive sleep apnea",
    "Z34.90": "Supervision of normal pregnancy",
    "A41.9": "Sepsis, unspecified organism",
    "Z00.00": "Routine adult health exam",
    "R07.9": "Chest pain, unspecified",
}
LOW_COMPLEXITY_DX = ["J06.9", "Z00.00", "M54.5", "I10"]

# Codes that should not be billed together on the same day (comprehensive, component)
UNBUNDLE_PAIRS = [("80053", "80048"), ("93306", "93000"), ("27447", "29881")]

ISSUE_TYPES = ["Duplicate claim", "Upcoding", "Unbundling", "Excessive units",
               "Missing documentation", "No prior authorization", "Demographic mismatch"]


def _codes_for(specialty: str) -> list[str]:
    physician_specs = {"Internal Medicine", "Family Medicine", "Cardiology", "Orthopedics",
                       "Pulmonology", "Endocrinology", "OB/GYN"}
    out = []
    for code, (_, _, _, _, who) in PROCEDURES.items():
        if who == specialty:
            out.append(code)
        elif who == "physician" and specialty in physician_specs:
            out.append(code)
        elif who == "urgent" and specialty == "Urgent Care":
            out.append(code)
    if specialty == "Urgent Care":
        out += ["99213", "99214", "71046", "J1885"]
    if specialty in {"Internal Medicine", "Family Medicine", "Endocrinology"}:
        out += ["83036", "80053", "85025", "93000"]
    return sorted(set(out))


DX_FOR_CODE = {
    "93000": ["I10", "R07.9", "I25.10"], "93306": ["I50.9", "I25.10"], "92928": ["I25.10"],
    "27447": ["M17.11"], "27130": ["M16.11"], "29881": ["S83.241A", "M17.11"],
    "94010": ["J44.1"], "94640": ["J44.1"], "97110": ["M54.5", "M17.11"], "97140": ["M54.5"],
    "71046": ["J06.9", "J44.1", "R07.9"], "72148": ["M54.5"], "74177": ["R07.9", "A41.9"],
    "80053": ["E11.9", "I10", "Z00.00"], "80048": ["E11.9", "I10"], "83036": ["E11.9"],
    "85025": ["Z00.00", "A41.9", "J06.9"], "E0601": ["G47.33"], "E0114": ["S83.241A"],
    "K0001": ["M16.11", "M17.11"], "59400": ["Z34.90"], "J1885": ["M54.5", "S83.241A"],
    "J3490": ["M54.5", "J44.1"], "99284": ["R07.9", "J44.1", "A41.9"],
}
DRG_DX = {"470": "M17.11", "291": "I50.9", "293": "I50.9", "190": "J44.1", "192": "J44.1",
          "247": "I25.10", "807": "Z34.90", "871": "A41.9", "872": "A41.9"}
PRIOR_AUTH_CODES = {"27447", "27130", "92928", "72148", "74177", "E0601", "K0001", "29881"}


def generate(n_claims: int = N_CLAIMS, seed: int = SEED, out_dir: Path = DATA_DIR) -> dict[str, pd.DataFrame]:
    from faker import Faker  # only needed when (re)generating data

    rng = np.random.default_rng(seed)
    fake = Faker("en_US")
    Faker.seed(seed)
    out_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ providers
    ptypes = rng.choice(list(TYPE_WEIGHTS), size=N_PROVIDERS, p=list(TYPE_WEIGHTS.values()))
    providers = []
    for i, ptype in enumerate(ptypes):
        spec = rng.choice(PROVIDER_TYPES[ptype])
        if ptype == "Hospital":
            name = f"{fake.city()} {rng.choice(['General Hospital', 'Medical Center', 'Regional Health'])}"
        elif ptype == "Physician Group":
            name = f"{fake.last_name()} {spec} Associates"
        elif ptype == "Laboratory":
            name = f"{fake.last_name()} Diagnostics Lab"
        elif ptype == "DME Supplier":
            name = f"{fake.last_name()} Medical Supply"
        else:
            name = f"{fake.city()} {spec}"
        providers.append({
            "provider_id": f"PRV{i + 1:04d}",
            "provider_name": name,
            "npi": str(1_000_000_000 + rng.integers(0, 899_999_999)),
            "provider_type": ptype,
            "specialty": spec,
            "state": rng.choice(STATES),
            "network_status": rng.choice(["In-Network", "Out-of-Network"], p=[0.85, 0.15]),
            "years_in_network": int(rng.integers(0, 25)),
        })
    providers = pd.DataFrame(providers)
    # hidden behaviour profile drives issue rates and quality (not written to CSV)
    behaviour = rng.choice(["clean", "average", "aggressive"], size=N_PROVIDERS, p=[0.45, 0.43, 0.12])
    quality = rng.normal(0, 1, N_PROVIDERS)  # higher = better outcomes
    issue_rate = np.select([behaviour == "clean", behaviour == "average"], [0.03, 0.07], 0.24)
    pidx = {pid: k for k, pid in enumerate(providers.provider_id)}

    # ------------------------------------------------------------------ members
    plan = rng.choice(list(PLAN_TYPES), size=N_MEMBERS, p=list(PLAN_TYPES.values()))
    age = np.where(plan == "Medicare Advantage", rng.integers(65, 92, N_MEMBERS),
                   np.where(plan == "Medicaid", rng.integers(0, 64, N_MEMBERS), rng.integers(18, 64, N_MEMBERS)))
    members = pd.DataFrame({
        "member_id": [f"MBR{i + 1:05d}" for i in range(N_MEMBERS)],
        "age": age,
        "gender": rng.choice(["F", "M"], size=N_MEMBERS),
        "plan_type": plan,
        "state": rng.choice(STATES, size=N_MEMBERS),
        "chronic_conditions": rng.poisson(np.clip((age - 20) / 25, 0.2, 3)),
    })

    # ------------------------------------------------------------------ episodes (value-based care)
    episode_types = {
        "Joint Replacement": (["470"], ["27447", "27130"], "Orthopedics"),
        "Heart Failure": (["291", "293"], ["93306", "99214"], "Cardiology"),
        "COPD": (["190", "192"], ["94010", "94640"], "Pulmonology"),
        "Cardiac Stent": (["247"], ["92928"], "Cardiology"),
        "Maternity": (["807"], ["59400"], "OB/GYN"),
        "Sepsis": (["871", "872"], ["85025"], "Internal Medicine"),
    }
    hospitals = providers[providers.provider_type == "Hospital"].provider_id.to_numpy()
    episodes, claim_rows = [], []
    n_episodes = 1400
    for e in range(n_episodes):
        etype = rng.choice(list(episode_types), p=[0.22, 0.2, 0.17, 0.12, 0.17, 0.12])
        drg_opts, pro_codes, spec = episode_types[etype]
        hosp = rng.choice(hospitals)
        q = quality[pidx[hosp]]
        if etype == "Maternity":
            elig = members[(members.gender == "F") & members.age.between(18, 44)]
        else:
            elig = members[members.age >= 40]
        m = elig.sample(1, random_state=int(rng.integers(1e9))).iloc[0]
        start = START + pd.Timedelta(days=int(rng.integers(0, (END - START).days - 20)))
        drg = rng.choice(drg_opts)
        base = DRGS[drg][1]
        los = max(1, int(rng.normal({"470": 2.5, "807": 2.2, "247": 2.0}.get(drg, 5), 1.3) - 0.6 * q))
        readmit_p = np.clip(0.12 - 0.04 * q + 0.02 * m.chronic_conditions, 0.02, 0.4)
        readmitted = rng.random() < readmit_p
        complication = rng.random() < np.clip(0.07 - 0.025 * q, 0.01, 0.25)
        cost_mult = rng.lognormal(0, 0.12) * (1 - 0.06 * q) + 0.35 * readmitted + 0.25 * complication
        episode_cost = round(base * cost_mult + 900 * los, 2)
        episodes.append({
            "episode_id": f"EPI{e + 1:05d}",
            "member_id": m.member_id,
            "provider_id": hosp,
            "episode_type": etype,
            "drg_code": drg,
            "episode_start": start.date(),
            "episode_end": (start + pd.Timedelta(days=los)).date(),
            "length_of_stay": los,
            "episode_cost": episode_cost,
            "benchmark_cost": round(base * 1.0 + 900 * {"470": 2.5, "807": 2.2, "247": 2.0}.get(drg, 5), 2),
            "readmitted_30d": int(readmitted),
            "er_visits_90d": int(rng.poisson(np.clip(0.5 - 0.15 * q, 0.05, 2))),
            "complication": int(complication),
            "followup_within_7d": int(rng.random() < np.clip(0.72 + 0.1 * q, 0.3, 0.97)),
            "patient_satisfaction": round(float(np.clip(rng.normal(4.0 + 0.3 * q, 0.5), 1, 5)), 1),
        })
        # the inpatient facility claim for this episode
        claim_rows.append(dict(member_id=m.member_id, provider_id=hosp, claim_type="Institutional - Inpatient",
                               service_date=start, procedure_code=f"DRG {drg}", diagnosis_code=DRG_DX[drg],
                               units=1, base_price=episode_cost * 0.8, episode_id=f"EPI{e + 1:05d}",
                               los_days=los))
    outcomes = pd.DataFrame(episodes)

    # ------------------------------------------------------------------ professional / outpatient claims
    non_hosp = providers[providers.provider_type != "Hospital"].reset_index(drop=True)
    codes_by_prov = {r.provider_id: _codes_for(r.specialty) for r in non_hosp.itertuples()}
    # busier providers get more claims
    weights = rng.lognormal(0, 0.6, len(non_hosp))
    weights /= weights.sum()
    n_prof = n_claims - len(claim_rows)
    prov_draw = rng.choice(non_hosp.provider_id, size=n_prof, p=weights)
    days = (END - START).days
    for pid in prov_draw:
        codes = codes_by_prov[pid]
        code = rng.choice(codes)
        dx_opts = DX_FOR_CODE.get(code, ["I10", "E11.9", "J06.9", "Z00.00", "M54.5", "I50.9"])
        dx = rng.choice(dx_opts)
        if code == "59400" or dx == "Z34.90":
            m = members[(members.gender == "F") & members.age.between(18, 44)].sample(
                1, random_state=int(rng.integers(1e9))).iloc[0]
        else:
            m = members.iloc[int(rng.integers(N_MEMBERS))]
        units = 1 if PROCEDURES[code][3] == 1 else int(rng.integers(1, PROCEDURES[code][3] + 1))
        claim_rows.append(dict(member_id=m.member_id, provider_id=pid,
                               claim_type="Professional" if PROCEDURES[code][1] not in {"Lab", "DME", "Imaging"}
                               else "Institutional - Outpatient",
                               service_date=START + pd.Timedelta(days=int(rng.integers(0, days))),
                               procedure_code=code, diagnosis_code=dx, units=units,
                               base_price=PROCEDURES[code][2] * units, episode_id=None, los_days=0))

    claims = pd.DataFrame(claim_rows)
    claims = claims.merge(members[["member_id", "age", "gender", "plan_type"]], on="member_id", how="left")
    claims = claims.merge(providers[["provider_id", "network_status"]], on="provider_id", how="left")

    # pricing: billed = charge-master markup, allowed = contracted rate
    plan_factor = claims.plan_type.map({"Commercial": 1.0, "Medicare Advantage": 0.82, "Medicaid": 0.65})
    net_factor = np.where(claims.network_status == "In-Network", 1.0, 1.25)
    claims["allowed_amount"] = (claims.base_price * plan_factor * rng.lognormal(0, 0.08, len(claims))).round(2)
    claims["billed_amount"] = (claims.allowed_amount * net_factor * rng.uniform(1.6, 2.6, len(claims))).round(2)
    claims["prior_auth_required"] = claims.procedure_code.isin(PRIOR_AUTH_CODES | {f"DRG {d}" for d in ["470", "247"]})
    claims["prior_auth_on_file"] = claims.prior_auth_required & (rng.random(len(claims)) < 0.97)
    claims["documentation_complete"] = rng.random(len(claims)) < 0.97
    claims["modifier"] = np.where(rng.random(len(claims)) < 0.08, rng.choice(["25", "RT", "LT"], len(claims)), "")
    claims["claim_frequency"] = "1-Original"   # UB-04/837 frequency code: 1 = original, 7 = replacement
    claims["issue_type"] = "None"

    # ------------------------------------------------------------------ inject payment-integrity issues
    prov_rate = claims.provider_id.map(lambda p: issue_rate[pidx[p]])
    hit = rng.random(len(claims)) < prov_rate
    extra_rows = []
    for i in np.flatnonzero(hit):
        row = claims.loc[i]
        code = row.procedure_code
        options = ["Missing documentation"]
        if code in {"99212", "99213", "99214"}:
            options += ["Upcoding"] * 3
        if code.startswith("DRG") and code.split()[1] in {"293", "192", "872"}:
            options += ["Upcoding"] * 3
        if PROCEDURES.get(code, (0, 0, 0, 1))[3] > 1 or code in {"97110", "J1885", "94640", "85025", "80053"}:
            options += ["Excessive units"] * 2
        if row.prior_auth_required:
            options += ["No prior authorization"] * 2
        if any(code == a for a, _ in UNBUNDLE_PAIRS):
            options += ["Unbundling"] * 3
        options += ["Duplicate claim"] * 2
        if code in {"80053", "83036", "85025", "93000"}:
            options += ["Demographic mismatch"] * 0  # handled separately below
        issue = rng.choice(options)
        claims.at[i, "issue_type"] = issue
        if issue == "Upcoding":
            if code.startswith("DRG"):
                new = {"293": "291", "192": "190", "872": "871"}[code.split()[1]]
                claims.at[i, "procedure_code"] = f"DRG {new}"
                claims.at[i, "allowed_amount"] = round(row.allowed_amount * DRGS[new][1] / DRGS[code.split()[1]][1], 2)
            else:
                claims.at[i, "procedure_code"] = "99215"
                claims.at[i, "diagnosis_code"] = rng.choice(LOW_COMPLEXITY_DX)
                claims.at[i, "allowed_amount"] = round(row.allowed_amount * 230 / PROCEDURES[code][2], 2)
            claims.at[i, "billed_amount"] = round(claims.at[i, "allowed_amount"] * rng.uniform(1.8, 2.8), 2)
        elif issue == "Excessive units":
            u = int(rng.integers(5, 13))
            claims.at[i, "units"] = u
            claims.at[i, "allowed_amount"] = round(row.allowed_amount / max(row.units, 1) * u, 2)
            claims.at[i, "billed_amount"] = round(claims.at[i, "allowed_amount"] * rng.uniform(1.8, 2.6), 2)
        elif issue == "Missing documentation":
            claims.at[i, "documentation_complete"] = False
        elif issue == "No prior authorization":
            claims.at[i, "prior_auth_on_file"] = False
        elif issue == "Duplicate claim":
            dup = row.copy()
            dup["issue_type"] = "Duplicate claim"
            extra_rows.append(dup)
            claims.at[i, "issue_type"] = "None"  # the original is legitimate; the copy is the problem
        elif issue == "Unbundling":
            comp = dict(UNBUNDLE_PAIRS)[code]
            add = row.copy()
            add["procedure_code"] = comp
            add["allowed_amount"] = round(PROCEDURES[comp][2] * rng.uniform(0.9, 1.1), 2)
            add["billed_amount"] = round(add["allowed_amount"] * rng.uniform(1.8, 2.6), 2)
            add["issue_type"] = "Unbundling"
            extra_rows.append(add)
            claims.at[i, "issue_type"] = "None"

    # demographic mismatch: maternity / female-only services billed for male members
    males = claims[(claims.gender == "M") & (claims.claim_type == "Professional")].sample(
        frac=0.004, random_state=seed)
    claims.loc[males.index, ["procedure_code", "diagnosis_code", "issue_type"]] = ["59400", "Z34.90", "Demographic mismatch"]
    claims.loc[males.index, "allowed_amount"] = 4200.0
    claims.loc[males.index, "billed_amount"] = round(4200 * 2.1, 2)

    # legitimate look-alikes, so the rules must be smarter than "same claim twice = duplicate":
    # (a) corrected claims resubmitted with frequency code 7 (replacement) — NOT duplicates
    clean = claims[claims.issue_type == "None"]
    for _, row in clean.sample(frac=0.025, random_state=seed + 1).iterrows():
        rep = row.copy()
        rep["claim_frequency"] = "7-Replacement"
        rep["billed_amount"] = round(rep["billed_amount"] * rng.uniform(0.9, 1.05), 2)
        extra_rows.append(rep)
    # (b) a separate, distinct procedure on the same day, flagged with modifier 59 — NOT unbundling
    for comprehensive, component in UNBUNDLE_PAIRS:
        base = clean[clean.procedure_code == comprehensive]
        for _, row in base.sample(frac=0.15, random_state=seed + 2).iterrows():
            add = row.copy()
            add["procedure_code"] = component
            add["modifier"] = "59"
            add["allowed_amount"] = round(PROCEDURES[component][2] * rng.uniform(0.9, 1.1), 2)
            add["billed_amount"] = round(add["allowed_amount"] * rng.uniform(1.8, 2.6), 2)
            extra_rows.append(add)

    claims = pd.concat([claims, pd.DataFrame(extra_rows)], ignore_index=True)
    claims = claims.sample(frac=1, random_state=seed).reset_index(drop=True)

    # ------------------------------------------------------------------ dates, ids, descriptions, outcomes
    claims["service_date"] = pd.to_datetime(claims.service_date)
    lag = rng.gamma(2.0, 6.0, len(claims)).astype(int) + 1
    resubmitted = (claims.issue_type == "Duplicate claim") | (claims.claim_frequency == "7-Replacement")
    lag = np.where(resubmitted, lag + rng.integers(7, 40, len(claims)), lag)
    claims["submission_date"] = claims.service_date + pd.to_timedelta(lag, unit="D")
    claims = claims[claims.submission_date.between(WINDOW_START, END)].copy()
    claims = claims.sort_values("submission_date").reset_index(drop=True)
    claims["claim_id"] = [f"CLM{i + 1:07d}" for i in range(len(claims))]

    def describe(code: str) -> str:
        if code.startswith("DRG"):
            return DRGS[code.split()[1]][0]
        return PROCEDURES[code][0]

    claims["procedure_desc"] = claims.procedure_code.map(describe)
    claims["procedure_category"] = claims.procedure_code.map(
        lambda c: "Inpatient" if c.startswith("DRG") else PROCEDURES[c][1])
    claims["diagnosis_desc"] = claims.diagnosis_code.map(DIAGNOSES)
    claims["is_improper"] = (claims.issue_type != "None").astype(int)

    # review outcome: historical claims are resolved, recent ones sit in the pre-payment queue
    pending = claims.submission_date >= QUEUE_START
    outcome = np.where(claims.is_improper == 1,
                       rng.choice(["Denied", "Adjusted"], len(claims), p=[0.6, 0.4]), "Paid")
    claims["review_outcome"] = np.where(pending, "Pending", outcome)
    claims["paid_amount"] = np.select(
        [pending, claims.review_outcome == "Denied", claims.review_outcome == "Adjusted"],
        [np.nan, 0.0, (claims.allowed_amount * rng.uniform(0.3, 0.7, len(claims))).round(2)],
        claims.allowed_amount)
    # ground truth is unknown for pending claims (kept separately for evaluation only)
    claims["true_issue_type"] = claims.issue_type
    claims.loc[pending, ["issue_type"]] = "Unknown"
    claims["is_improper"] = claims.is_improper.where(~pending)

    cols = ["claim_id", "member_id", "provider_id", "episode_id", "claim_type", "service_date",
            "submission_date", "claim_frequency", "procedure_code", "procedure_desc", "procedure_category", "modifier",
            "diagnosis_code", "diagnosis_desc", "units", "los_days", "billed_amount", "allowed_amount",
            "paid_amount", "prior_auth_required", "prior_auth_on_file", "documentation_complete",
            "plan_type", "age", "gender", "review_outcome", "issue_type", "is_improper"]
    # hidden answer key for the pending queue - used only to evaluate the model, never shown in the app
    claims[pending.values][["claim_id", "true_issue_type"]].to_csv(out_dir / "queue_answer_key.csv", index=False)
    claims = claims[cols]
    claims["service_date"] = claims.service_date.dt.date
    claims["submission_date"] = claims.submission_date.dt.date

    providers.to_csv(out_dir / "providers.csv", index=False)
    members.to_csv(out_dir / "members.csv", index=False)
    claims.to_csv(out_dir / "claims.csv", index=False)
    outcomes.to_csv(out_dir / "outcomes.csv", index=False)
    return {"providers": providers, "members": members, "claims": claims, "outcomes": outcomes}


if __name__ == "__main__":
    d = generate()
    c = d["claims"]
    print(f"providers {len(d['providers']):,} | members {len(d['members']):,} | "
          f"claims {len(c):,} | episodes {len(d['outcomes']):,}")
    print(f"pending pre-payment queue: {(c.review_outcome == 'Pending').sum():,} claims")
    print("historical improper rate:", round(c.is_improper.mean() * 100, 1), "%")
    print(c[c.review_outcome != "Pending"].issue_type.value_counts().to_string())
