import json
from pathlib import Path
import sqlite3
import sys
from typing import Any
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from db.database import DB_PATH, init_db
from ml.scorer import DEFAULT_SAMPLE_PATH, RiskScorer

BASE_DIR = ROOT_DIR
POLICIES_DIR = BASE_DIR / "data" / "policies"


def _to_safe_int(val: Any, default: int = 0) -> int:
    if val is None or pd.isna(val):
        return default
    return int(val)


def _to_safe_float(val: Any, default: float = 0.0) -> float:
    if val is None or pd.isna(val):
        return default
    return float(val)


def _resolve_hour(data: dict[str, Any]) -> int:
    raw_hour = data.get("hour_of_day")
    if raw_hour is not None and not pd.isna(raw_hour):
        return int(raw_hour)
    step_val = _to_safe_int(data.get("step"), 0)
    return step_val % 24


def load_policies(policies_dir: Path = POLICIES_DIR) -> list[dict[str, str]]:
    policies: list[dict[str, str]] = []
    if not policies_dir.exists():
        return policies
    for path in sorted(policies_dir.glob("*.md")):
        content = path.read_text(encoding="utf-8").strip()
        if content:
            policies.append({"filename": path.name, "content": content})
    return policies


def retrieve_relevant_policies(
    tx_data: dict[str, Any],
    top_drivers: list[dict[str, Any]],
    policies: list[dict[str, str]],
    max_policies: int = 2,
) -> list[dict[str, str]]:
    query_terms = set()
    for d in top_drivers:
        query_terms.update(str(d.get("feature", "")).lower().replace("_", " ").split())

    if _to_safe_float(tx_data.get("newbalanceOrig"), 1.0) == 0.0:
        query_terms.update(["drain", "balance", "zero", "account", "takeover"])
    if _to_safe_float(tx_data.get("amount"), 0.0) >= 200000:
        query_terms.update(["high", "value", "transfer", "cash_out", "threshold"])
    if _to_safe_float(tx_data.get("balance_diff_dest"), 1.0) == 0.0:
        query_terms.update(["destination", "zero", "ledger", "anomaly"])

    hour = _resolve_hour(tx_data)
    if 0 <= hour <= 5:
        query_terms.update(["hours", "off", "night", "channel"])

    scored: list[tuple[int, dict[str, str]]] = []
    for pol in policies:
        text_lower = pol["content"].lower()
        score = sum(1 for term in query_terms if term and term in text_lower)
        scored.append((score, pol))

    scored.sort(key=lambda item: item[0], reverse=True)
    selected = [pol for score, pol in scored[:max_policies] if score > 0]
    if not selected and policies:
        selected = policies[:max_policies]
    return selected


def save_transaction_and_investigation(
    scored_tx: dict[str, Any],
    matched_policies: list[dict[str, str]],
    sar_report: str,
    actual_fraud: int | None = None,
    db_path: Path = DB_PATH,
) -> tuple[int, int]:
    init_db()
    safe_hour = _resolve_hour(scored_tx)

    with sqlite3.connect(db_path, timeout=30.0, check_same_thread=False) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO transactions (
                step, hour_of_day, type_encoded, amount,
                oldbalance_orig, newbalance_orig, balance_diff_orig,
                oldbalance_dest, newbalance_dest, balance_diff_dest,
                risk_score, is_flagged, actual_fraud
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                _to_safe_int(scored_tx.get("step"), 0),
                safe_hour,
                _to_safe_int(scored_tx.get("type_encoded"), 0),
                _to_safe_float(scored_tx.get("amount"), 0.0),
                _to_safe_float(scored_tx.get("oldbalanceOrg"), 0.0),
                _to_safe_float(scored_tx.get("newbalanceOrig"), 0.0),
                _to_safe_float(scored_tx.get("balance_diff_orig"), 0.0),
                _to_safe_float(scored_tx.get("oldbalanceDest"), 0.0),
                _to_safe_float(scored_tx.get("newbalanceDest"), 0.0),
                _to_safe_float(scored_tx.get("balance_diff_dest"), 0.0),
                _to_safe_float(scored_tx.get("risk_score"), 0.0),
                _to_safe_int(scored_tx.get("is_flagged"), 0),
                actual_fraud,
            ),
        )
        tx_id = int(cur.lastrowid)

        cur.execute(
            """
            INSERT INTO investigations (
                transaction_id, top_drivers, matched_policies, sar_report
            ) VALUES (?, ?, ?, ?)
            """,
            (
                tx_id,
                json.dumps(scored_tx.get("top_drivers", [])),
                json.dumps([p["filename"] for p in matched_policies]),
                sar_report,
            ),
        )
        inv_id = int(cur.lastrowid)
        conn.commit()
    return tx_id, inv_id


def build_sar_draft(
    tx_id: int,
    scored_tx: dict[str, Any],
    matched_policies: list[dict[str, str]],
) -> str:
    drivers_text = ", ".join(
        f"{d['feature']}={d['value']}" for d in scored_tx.get("top_drivers", [])
    )
    policy_names = ", ".join(p["filename"] for p in matched_policies) or "None"
    risk_score = _to_safe_float(scored_tx.get("risk_score"), 0.0)
    amount = _to_safe_float(scored_tx.get("amount"), 0.0)
    old_orig = _to_safe_float(scored_tx.get("oldbalanceOrg"), 0.0)
    new_orig = _to_safe_float(scored_tx.get("newbalanceOrig"), 0.0)
    diff_dest = _to_safe_float(scored_tx.get("balance_diff_dest"), 0.0)
    is_flagged = _to_safe_int(scored_tx.get("is_flagged"), 0)

    disposition = (
        "FREEZE_PENDING_REVIEW"
        if risk_score >= 0.8 and new_orig == 0.0
        else ("HOLD_AND_VERIFY" if is_flagged else "CLEAR_FALSE_POSITIVE")
    )

    return (
        f"SAR DRAFT | Transaction #{tx_id}\n"
        f"- Risk Score: {risk_score} | Flagged: {is_flagged}\n"
        f"- Amount: {amount:,.2f} | Origin Balance: {old_orig:,.2f} -> {new_orig:,.2f} | Dest Diff: {diff_dest:,.2f}\n"
        f"- Top ML Drivers: {drivers_text}\n"
        f"- Matched Policies: {policy_names}\n"
        f"- Recommended Action: {disposition}"
    )


def investigate_transaction(tx: dict[str, Any], scorer: RiskScorer | None = None) -> dict[str, Any]:
    active_scorer = scorer or RiskScorer(threshold=0.5)
    scored = active_scorer.score_transaction(tx)
    policies = load_policies()
    matched = retrieve_relevant_policies(scored, scored["top_drivers"], policies)

    actual_fraud = int(tx["isFraud"]) if "isFraud" in tx and pd.notna(tx["isFraud"]) else None
    preview_sar = build_sar_draft(0, scored, matched)
    tx_id, inv_id = save_transaction_and_investigation(
        scored_tx=scored,
        matched_policies=matched,
        sar_report=preview_sar,
        actual_fraud=actual_fraud,
    )
    final_sar = build_sar_draft(tx_id, scored, matched)
    with sqlite3.connect(DB_PATH, timeout=30.0, check_same_thread=False) as conn:
        conn.execute(
            "UPDATE investigations SET sar_report = ? WHERE id = ?",
            (final_sar, inv_id),
        )
        conn.commit()

    return {
        "transaction_id": tx_id,
        "investigation_id": inv_id,
        "risk_score": scored["risk_score"],
        "is_flagged": scored["is_flagged"],
        "top_drivers": scored["top_drivers"],
        "matched_policies": [p["filename"] for p in matched],
        "sar_report": final_sar,
    }


if __name__ == "__main__":
    sample_df = pd.read_csv(DEFAULT_SAMPLE_PATH)
    first_row = sample_df.iloc[0].to_dict()
    output = investigate_transaction(first_row)
    print(output["sar_report"])
    print("Saved IDs -> tx_id:", output["transaction_id"], "| inv_id:", output["investigation_id"])