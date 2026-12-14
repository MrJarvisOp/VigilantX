import json
from pathlib import Path
import sqlite3
import sys
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from db.database import DB_PATH, init_db
from ml.scorer import RiskScorer
from rag_agent.investigator import investigate_transaction

app = FastAPI(title="VigilantX API", version="0.1.0")
scorer = RiskScorer(threshold=0.5)


class TransactionPayload(BaseModel):
    step: int = 1
    amount: float
    oldbalanceOrg: float
    newbalanceOrig: float
    oldbalanceDest: float = 0.0
    newbalanceDest: float = 0.0
    type_encoded: int = 1
    hour_of_day: int | None = None
    isFraud: int | None = None


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/investigate")
def investigate(payload: TransactionPayload) -> dict[str, Any]:
    try:
        return investigate_transaction(payload.model_dump(), scorer=scorer)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/investigations")
def list_investigations(limit: int = 20) -> list[dict[str, Any]]:
    init_db()
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT
                i.id AS investigation_id,
                i.transaction_id,
                i.top_drivers,
                i.matched_policies,
                i.sar_report,
                i.created_at,
                t.amount,
                t.risk_score,
                t.is_flagged
            FROM investigations i
            JOIN transactions t ON t.id = i.transaction_id
            ORDER BY i.id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    results = []
    for r in rows:
        results.append(
            {
                "investigation_id": r["investigation_id"],
                "transaction_id": r["transaction_id"],
                "amount": r["amount"],
                "risk_score": r["risk_score"],
                "is_flagged": r["is_flagged"],
                "top_drivers": json.loads(r["top_drivers"] or "[]"),
                "matched_policies": json.loads(r["matched_policies"] or "[]"),
                "sar_report": r["sar_report"],
                "created_at": r["created_at"],
            }
        )
    return results