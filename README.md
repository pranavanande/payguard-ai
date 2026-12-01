# PayGuard AI

**AI-powered pre-payment analytics and value-based care intelligence for US health plans.**

**Live demo:** https://payguard-ai-99.streamlit.app

PayGuard checks health-insurance claims *before* they are paid, ranks the risky ones for human review, explains every flag in plain English, and measures hospital value (cost vs quality). Built with Streamlit, scikit-learn and Google Gemini on a synthetic dataset of ~24,000 claims.

> All claims, providers, members and hospitals are **synthetic**. US benchmarks (CMS FY 2025 improper payment rates) are real.

## What's inside

| Page | What it does |
|---|---|
| **Home** | Headline impact: projected annual savings, money on hold, hit rate, return per $1 of review |
| **Executive Dashboard** | Spend, improper-payment rate vs the CMS national benchmark, trends, top providers |
| **Pre-Payment Analytics** | 6 US billing rule checks + ML risk score → risk tiers, review work queue, claim inspector, model accuracy |
| **AI Risk Intelligence** | Gemini explains flagged claims, finds patterns, prepares provider briefings — never decides |
| **Value-Based Care** | Case-mix-adjusted hospital cost vs quality, readmissions, price variation, bundled-payment simulator |
| **ROI Simulator** | Set coder/nurse review capacity, compare PayGuard ranking vs rules-only vs random — savings and ROI |
| **AI Analyst** | Ask the data in plain English → safe, read-only SQL → chart + answer |

## How it works

1. **Rules** — duplicate (respecting corrected/replacement claims), unit limits (MUE-style), missing prior authorization, demographic mismatch, unbundling (respecting modifier 59), high-level visit for a simple diagnosis.
2. **Risk model** — gradient-boosted trees trained on reviewed claims with a time-based split and leak-free provider history; tested on later months it never saw (AUC ≈ 0.89).
3. **Human in the loop** — claims are tiered and routed to coders or nurses; AI explains, people decide.
4. **Guardrails** — Gemini sees only listed facts, must offer an innocent explanation, never recommends pay/deny; AI SQL is validated (SELECT-only, table allow-list, row cap) and run on a read-only connection.

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # add your Gemini API key (optional — the app works without it)
python -m streamlit run app.py
```

## Tech
Streamlit · pandas · scikit-learn · Plotly · SQLite · Google Gemini (google-genai)
