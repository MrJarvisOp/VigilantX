# 🛡️ VigilantX

**Tier 1 Fraud Risk Scoring & Tier 2 SAR Copilot**

VigilantX is an end-to-end financial fraud investigation assistant. It pairs machine learning risk scoring with compliance policy matching, Suspicious Activity Report (SAR) drafting, SQLite persistence, a FastAPI backend and an interactive Streamlit UI.

---

## 📑 Table of Contents

- [UI Demo](#-ui-demo)
- [Core Capabilities](#-core-capabilities)
- [System Architecture](#-system-architecture)
- [Tech Stack](#-tech-stack)
- [Project Structure](#-project-structure)
- [Setup & Local Execution](#-setup--local-execution)
- [API Endpoints](#-api-endpoints)
- [Testing Scenarios](#-testing-scenarios)

---

## 🖥️ UI Demo

### 1. Transaction Input
Load a sample row from the CSV or fill in the custom transaction form.

![Transaction input screen](assets/01-transaction-input.png)

### 2. Risk Score & Matched Policies
View the risk score, flag status, matched policies and top risk drivers, with expandable policy excerpts.

![Risk score and matched policies](assets/02-risk-results.png)

### 3. Investigation History
Browse recent investigations stored in SQLite, with amount, risk score, flag status, matched policies and timestamp.

![Recent investigations history](assets/03-investigation-history.png)

---

## ✨ Core Capabilities

### Tier 1: ML Risk Scoring
- Scores incoming transactions with `RiskScorer` (`artifacts/vigilantx_lgb_model.joblib`).
- Computes `risk_score` and `is_flagged`.
- Surfaces the top contributing features (value and contribution).

### Policy Matching & Excerpt Inspection
- Matches relevant Markdown compliance policies from `policies/`, such as account drain/velocity rules, channel/hour rules and SAR drafting guidelines.
- Displays readable policy labels with expandable excerpts.

### Tier 2: SAR Drafting & Analyst Narrative
- Generates a structured SAR draft with bulleted risk drivers.
- Recommends an action: `FREEZE_PENDING_REVIEW` or `MONITOR_NO_ESCALATION`.
- Adds an AI analyst narrative through the Groq API when `GROQ_API_KEY` is set, with a deterministic fallback otherwise.

### SQLite Audit Trail
- Persists every scored transaction and generated investigation.
- Exposes recent runs through `GET /investigations` and the UI history table.

---

## 🏗️ System Architecture

```mermaid
flowchart TD
    UI["Streamlit UI<br/>ui/app.py"]
    API["FastAPI Backend<br/>api/main.py"]
    ML["RiskScorer<br/>ml/scorer.py"]
    RAG["Investigator<br/>rag_agent/investigator.py"]
    DB[("SQLite<br/>db/database.py")]

    UI -->|"POST /investigate<br/>GET /investigations<br/>GET /health"| API
    API --> ML
    API --> RAG
    ML --> DB
    RAG --> DB
```

| Layer | Responsibilities |
|---|---|
| **Streamlit UI** | Sample CSV loader, transaction form, results, SAR draft and history viewer |
| **FastAPI Backend** | Payload validation, integer transaction ID resolution, non-blocking execution via `asyncio.to_thread` |
| **RiskScorer** | LightGBM risk scoring, flag threshold evaluation, feature risk contributions |
| **Investigator** | Policy document matching, readable risk drivers, SAR draft and AI narrative |
| **SQLite** | Persistence of transactions and investigations |

### Database Schema

| Table | Columns |
|---|---|
| `transactions` | `id`, `amount`, `risk_score`, `is_flagged` |
| `investigations` | `id`, `transaction_id`, `top_drivers`, `matched_policies`, `sar_report`, `created_at` |

---

## 🧰 Tech Stack

| Area | Technology |
|---|---|
| Machine Learning | LightGBM |
| Backend | FastAPI, Uvicorn |
| Frontend | Streamlit |
| Database | SQLite |
| LLM (optional) | Groq API |

---

## 📂 Project Structure

```text
VigilantX/
├── api/
│   └── main.py                      # FastAPI app, request schema, DB persistence & endpoints
├── artifacts/
│   ├── vigilantx_lgb_model.joblib   # Trained LightGBM model
│   └── vigilantx_sample.csv         # Sample transactions
├── db/
│   └── database.py                  # SQLite initialization & table definitions
├── docs/
│   └── images/                      # UI demo screenshots
├── ml/
│   └── scorer.py                    # RiskScorer class & feature attribution
├── policies/                        # Markdown compliance & SAR guidelines
├── rag_agent/
│   └── investigator.py              # Policy lookup, driver formatting & SAR builder
├── ui/
│   └── app.py                       # Streamlit fraud investigator dashboard
├── .gitignore
└── README.md
```

---

## ⚙️ Setup & Local Execution

### 1. Activate the virtual environment

```powershell
cd D:\VigilantX
.\myenv\Scripts\Activate.ps1
```

### 2. Set environment variables (optional)

For LLM-generated SAR narratives, set these before starting the backend:

```powershell
$env:GROQ_API_KEY="your_groq_api_key_here"
$env:GROQ_MODEL="openai/gpt-oss-20b"
```

### 3. Start the FastAPI backend (Terminal 1)

```powershell
python -m uvicorn api.main:app --reload --port 8000
```

### 4. Start the Streamlit UI (Terminal 2)

```powershell
python -m streamlit run ui/app.py --server.port 8501
```

Then open **http://localhost:8501**.

---

## 🔌 API Endpoints

Base URL: `http://127.0.0.1:8000`

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Health check |
| `POST` | `/investigate` | Run an investigation |
| `GET` | `/investigations?limit=15` | List recent investigations |
| `GET` | `/docs` | Interactive Swagger docs |

---

## 🧪 Testing Scenarios

| Scenario | Input | Expected result |
|---|---|---|
| **High risk / account drain** | Load sample row 0, or enter a high amount that drains `oldbalanceOrg` to `newbalanceOrig = 0.0` | High `risk_score`, `Flagged: YES`, `FREEZE_PENDING_REVIEW`, matched policies and a full SAR draft |
| **Low risk / normal** | Small amount, minor origin balance change and `type_encoded = 0` | Low `risk_score`, `Flagged: NO` |