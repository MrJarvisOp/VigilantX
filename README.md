# VigilantX — Tier 1 Fraud Risk Scoring & Tier 2 SAR Copilot

VigilantX is a full-stack financial fraud investigation workflow combining a machine learning risk scorer, policy matching from compliance documents, Suspicious Activity Report (SAR) drafting, a FastAPI backend, SQLite persistence, and a Streamlit investigator UI.

## Architecture Overview

```text
Streamlit UI (ui/app.py)
       │
       ▼  POST /investigate | GET /investigations
FastAPI Backend (api/main.py)
       ├── RiskScorer (ml/scorer.py)         ──▶ Risk score, flag decision, top risk drivers
       ├── RAG Investigator (rag_agent/)     ──▶ Matched compliance policies & SAR report draft
       └── SQLite Store (db/database.py)     ──▶ Persists transactions & investigation history