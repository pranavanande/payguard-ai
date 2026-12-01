"""Load PayGuard data from CSV, mirror it into SQLite, and expose cached accessors."""
from __future__ import annotations

import sqlite3

import pandas as pd
import streamlit as st

from utils.helpers import DATA_DIR, DB_PATH

TABLES = ["claims", "providers", "members", "outcomes"]
DATE_COLS = {
    "claims": ["service_date", "submission_date"],
    "outcomes": ["episode_start", "episode_end"],
}


def ensure_data() -> None:
    """Generate the synthetic CSVs on first run (e.g. a fresh Streamlit Cloud deploy)."""
    if not all((DATA_DIR / f"{t}.csv").exists() for t in TABLES):
        from modules.data_generator import generate
        generate()


def _read(table: str) -> pd.DataFrame:
    ensure_data()
    # keep_default_na=False: the text "None" (no issue found) must stay a label, not become missing
    return pd.read_csv(DATA_DIR / f"{table}.csv", parse_dates=DATE_COLS.get(table, []),
                       keep_default_na=False, na_values=[""],
                       dtype={"procedure_code": str, "drg_code": str, "npi": str, "modifier": str})


@st.cache_data(show_spinner="Loading claims data…")
def load_all() -> dict[str, pd.DataFrame]:
    data = {t: _read(t) for t in TABLES}
    data["claims"]["modifier"] = data["claims"]["modifier"].fillna("")
    build_database(data)
    return data


def load_claims() -> pd.DataFrame:
    return load_all()["claims"]


def load_providers() -> pd.DataFrame:
    return load_all()["providers"]


def load_members() -> pd.DataFrame:
    return load_all()["members"]


def load_outcomes() -> pd.DataFrame:
    return load_all()["outcomes"]


def build_database(data: dict[str, pd.DataFrame]) -> None:
    """Write every table into SQLite so the AI analyst and rules can run SQL."""
    with sqlite3.connect(DB_PATH) as con:
        for name, df in data.items():
            if name == "claims":
                # records completeness is only known after review, so it is not exposed to queries
                df = df.drop(columns=["documentation_complete"], errors="ignore")
            df.to_sql(name, con, if_exists="replace", index=False)
        con.execute("CREATE INDEX IF NOT EXISTS ix_claims_provider ON claims(provider_id)")
        con.execute("CREATE INDEX IF NOT EXISTS ix_claims_member ON claims(member_id)")


def run_query(sql: str) -> pd.DataFrame:
    """Run a read-only SELECT against the PayGuard database."""
    if not sql.strip().lower().startswith(("select", "with")):
        raise ValueError("Only SELECT queries are allowed.")
    load_all()  # make sure the database exists
    with sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True) as con:
        return pd.read_sql_query(sql, con)
