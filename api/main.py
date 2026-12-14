import asyncio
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
    tx_id: int | str | None = None
    step: int = 1
    amount: float
    oldbalanceOrg: float
    newbalanceOrig: float
    oldbalanceDest: float = 0.0
    newbalanceDest: float = 0.0
    type_encoded: int = 1
    hour_of_day: int | None = None
    isFraud: int | None = None


def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    conn.row_factory = sqlite3.Row
    return conn


def _resolve_int_tx_id(conn: sqlite3.Connection, raw_tx_id: Any) -> int:
    if raw_tx_id is not None and str(raw_tx_id).strip() != "":
        try:
            return int(raw_tx_id)
        except (ValueError, TypeError):
            pass

    row = conn.execute(
        "SELECT COALESCE(MAX(id), 0) + 1 AS next_id FROM transactions"
    ).fetchone()
    return int(row["next_id"])


def _run_investigation_sync(tx_data: dict[str, Any]) -> dict[str, Any]:
    init_db()

    scored_output = scorer.score_transaction(tx_data)
    scored_tx = {
        "risk_score": float(scored_output["risk_score"]),
        "is_flagged": bool(scored_output["is_flagged"]),
    }
    top_drivers = list(scored_output.get("top_drivers") or [])

    with _get_conn() as conn:
        tx_id = _resolve_int_tx_id(conn, tx_data.get("tx_id"))
        next_inv_row = conn.execute(
            "SELECT COALESCE(MAX(id), 0) + 1 AS next_inv_id FROM investigations"
        ).fetchone()
        predicted_inv_id = int(next_inv_row["next_inv_id"])

    result = investigate_transaction(
        tx_id=tx_id,
        tx_data=tx_data,
        scored_tx=scored_tx,
        top_drivers=top_drivers,
        investigation_id=predicted_inv_id,
    )

    matched_policies = result.get("matched_policies", [])
    sar_report = result.get("sar_report", "")

    with _get_conn() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO transactions (id, amount, risk_score, is_flagged)
            VALUES (?, ?, ?, ?)
            """,
            (
                tx_id,
                float(tx_data["amount"]),
                float(scored_tx["risk_score"]),
                1 if scored_tx["is_flagged"] else 0,
            ),
        )
        cursor = conn.execute(
            """
            INSERT INTO investigations (transaction_id, top_drivers, matched_policies, sar_report)
            VALUES (?, ?, ?, ?)
            """,
            (
                tx_id,
                json.dumps(top_drivers),
                json.dumps(matched_policies),
                sar_report,
            ),
        )
        conn.commit()
        investigation_id = int(cursor.lastrowid)

    return {
        "investigation_id": investigation_id,
        "transaction_id": tx_id,
        "risk_score": scored_tx["risk_score"],
        "is_flagged": scored_tx["is_flagged"],
        "top_drivers": top_drivers,
        "matched_policies": matched_policies,
        "sar_report": sar_report,
    }


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/investigate")
async def investigate(payload: TransactionPayload) -> dict[str, Any]:
    try:
        tx_data = payload.model_dump()
        return await asyncio.to_thread(_run_investigation_sync, tx_data)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"{type(exc).__name__}: {exc}") from exc


@app.get("/investigations")
def list_investigations(limit: int = 20) -> list[dict[str, Any]]:
    init_db()
    with _get_conn() as conn:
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