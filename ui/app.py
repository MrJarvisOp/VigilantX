from pathlib import Path
import sys
import pandas as pd
import requests
import streamlit as st

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ml.scorer import DEFAULT_SAMPLE_PATH

API_BASE_URL = "http://127.0.0.1:8000"

st.set_page_config(page_title="VigilantX Fraud Investigator", layout="wide")
st.title("VigilantX — Tier 1 Scoring & Tier 2 SAR Copilot")
st.caption("Lightweight fraud risk scoring, policy matching, and SAR drafting backed by SQLite.")


@st.cache_data
def load_sample_rows(path: Path) -> pd.DataFrame:
    if path.exists():
        return pd.read_csv(path)
    return pd.DataFrame()


def fetch_investigations(limit: int = 15) -> list[dict]:
    try:
        resp = requests.get(f"{API_BASE_URL}/investigations", params={"limit": limit}, timeout=5)
        resp.raise_for_status()
        return resp.json()
    except Exception as exc:
        st.warning(f"Could not fetch investigations from API: {exc}")
        return []


sample_df = load_sample_rows(DEFAULT_SAMPLE_PATH)

col_left, col_right = st.columns([1, 1.2], gap="large")

with col_left:
    st.subheader("1. Transaction Input")
    default_row = {
        "step": 1,
        "amount": 1338487.47,
        "oldbalanceOrg": 1338487.47,
        "newbalanceOrig": 0.0,
        "oldbalanceDest": 0.0,
        "newbalanceDest": 1338487.47,
        "type_encoded": 1,
    }

    if not sample_df.empty:
        max_idx = len(sample_df) - 1
        row_idx = st.number_input("Sample CSV Row Index", min_value=0, max_value=max_idx, value=0, step=1)
        if st.button("Load Sample Row"):
            selected = sample_df.iloc[int(row_idx)].to_dict()
            for k in default_row:
                if k in selected and pd.notna(selected[k]):
                    default_row[k] = selected[k]

    step = st.number_input("Step", min_value=1, value=int(default_row["step"]), step=1)
    type_encoded = st.number_input("Type Encoded", min_value=0, max_value=10, value=int(default_row["type_encoded"]), step=1)
    amount = st.number_input("Amount", min_value=0.0, value=float(default_row["amount"]), format="%.2f")
    oldbalance_org = st.number_input("Old Balance Origin", min_value=0.0, value=float(default_row["oldbalanceOrg"]), format="%.2f")
    newbalance_orig = st.number_input("New Balance Origin", min_value=0.0, value=float(default_row["newbalanceOrig"]), format="%.2f")
    oldbalance_dest = st.number_input("Old Balance Destination", min_value=0.0, value=float(default_row["oldbalanceDest"]), format="%.2f")
    newbalance_dest = st.number_input("New Balance Destination", min_value=0.0, value=float(default_row["newbalanceDest"]), format="%.2f")

    if st.button("Run Investigation", type="primary"):
        payload = {
            "step": int(step),
            "type_encoded": int(type_encoded),
            "amount": float(amount),
            "oldbalanceOrg": float(oldbalance_org),
            "newbalanceOrig": float(newbalance_orig),
            "oldbalanceDest": float(oldbalance_dest),
            "newbalanceDest": float(newbalance_dest),
        }
        try:
            resp = requests.post(f"{API_BASE_URL}/investigate", json=payload, timeout=10)
            resp.raise_for_status()
            st.session_state["last_result"] = resp.json()
        except Exception as exc:
            st.error(f"Investigation failed: {exc}")

with col_right:
    st.subheader("2. Investigation Result & SAR Draft")
    result = st.session_state.get("last_result")
    if result:
        m1, m2, m3 = st.columns(3)
        m1.metric("Risk Score", result.get("risk_score", 0.0))
        m2.metric("Flagged", "YES" if result.get("is_flagged") else "NO")
        m3.metric("Investigation ID", f"#{result.get('investigation_id', '-')}")

        st.markdown("**Top Risk Drivers**")
        st.json(result.get("top_drivers", []))

        st.markdown("**Matched Policies**")
        st.write(", ".join(result.get("matched_policies", [])) or "None")

        st.markdown("**SAR Draft**")
        st.code(result.get("sar_report", ""), language="text")
    else:
        st.info("Select or enter a transaction in the left panel and click **Run Investigation**.")

st.divider()
st.subheader("3. Recent Investigations (SQLite History)")
history = fetch_investigations(limit=15)
if history:
    history_df = pd.DataFrame(
        [
            {
                "inv_id": h["investigation_id"],
                "tx_id": h["transaction_id"],
                "amount": h["amount"],
                "risk_score": h["risk_score"],
                "flagged": h["is_flagged"],
                "policies": ", ".join(h["matched_policies"]),
                "created_at": h["created_at"],
            }
            for h in history
        ]
    )
    st.dataframe(history_df, use_container_width=True, hide_index=True)
else:
    st.caption("No investigation records found yet.")