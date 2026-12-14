# VigilantX — Tier 1 Risk Scoring & Tier 2 SAR Copilot

A modular, local-first financial fraud investigation pipeline combining a **LightGBM** risk scorer, **policy-grounded RAG retrieval**, **Suspicious Activity Report (SAR) drafting**, **FastAPI**, **Streamlit**, and **SQLite**.

## Architecture Overview

1. **Tier 1 Risk Scorer (`ml/scorer.py`)**
   - Computes engineered balance/amount features and scores transactions using a LightGBM booster (`vigilantx_lgb_booster.txt`).
   - Extracts top risk feature drivers and threshold-based flag decisions.
2. **Tier 2 Investigator & SAR Copilot (`rag_agent/investigator.py`)**
   - Retrieves relevant compliance policy documents from `data/policies/*.md`.
   - Generates structured SAR drafts and recommended actions (`FREEZE_PENDING_REVIEW`, `HOLD_AND_VERIFY`, `CLEAR_FALSE_POSITIVE`).
   - Persists transactions and investigations into SQLite (`db/vigilantx.db`).
3. **REST API (`api/main.py`)**
   - `GET /health` — Health check endpoint.
   - `POST /investigate` — Runs end-to-end scoring, policy matching, SAR generation, and DB logging.
   - `GET /investigations` — Fetches recent investigation history.
4. **Interactive Dashboard (`ui/app.py`)**
   - Loads sample CSV rows or custom transaction inputs.
   - Displays risk score, flag status, top ML drivers, matched policies, SAR draft, and SQLite history.

## Project Structure

```text
VigilantX/
├── api/
│   └── main.py
├── data/
│   ├── policies/
│   └── vigilantx_sample.csv
├── db/
│   ├── database.py
│   └── vigilantx.db
├── ml/
│   ├── scorer.py
│   └── vigilantx_lgb_booster.txt
├── rag_agent/
│   └── investigator.py
├── ui/
│   └── app.py
├── .gitignore
├── README.md
└── requirements.txt