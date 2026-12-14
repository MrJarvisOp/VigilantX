from pathlib import Path
from typing import Any
import pandas as pd
import requests
import streamlit as st

API_BASE_URL = "http://127.0.0.1:8000"
SAMPLE_CSV_PATH = Path(__file__).resolve().parent.parent / "artifacts" / "vigilantx_sample.csv"

st.set_page_config(page_title="VigilantX Fraud Investigator", layout="wide")
st.title("VigilantX — Tier 1 Scoring & Tier 2 SAR Copilot")
st.caption("Lightweight fraud risk scoring, policy matching, and SAR drafting backed by SQLite.")


def _policy_item_to_str(item: Any) -> str:
    if isinstance(item, dict):
        title = item.get("title")
        source = item.get("source")
        if title and source:
            return f"{title} ({source})"
        return str(
            source
            or title
            or item.get("policy")
            or item.get("name")
            or item.get("id")
            or item
        )
    return str(item)


def _format_policies(raw_policies: Any) -> str:
    if not raw_policies:
        return "None"
    if isinstance(raw_policies, str):
        return raw_policies
    if isinstance(raw_policies, dict):
        return _policy_item_to_str(raw_policies)
    if isinstance(raw_policies, list):
        items = [_policy_item_to_str(p) for p in raw_policies if p is not None]
        return ", ".join(items) if items else "None"
    return str(raw_policies)


def _load_sample_row(index: int) -> dict[str, Any]:
    if SAMPLE_CSV_PATH.exists():
        df = pd.read_csv(SAMPLE_CSV_PATH)
        if not df.empty:
            safe_idx = max(0, min(index, len(df) - 1))
            return df.iloc[safe_idx].to_dict()
    return {
        "step": 1,
        "type_encoded": 1,
        "amount": 1338487.47,
        "oldbalanceOrg": 1338487.47,
        "newbalanceOrig": 0.0,
        "oldbalanceDest": 0.0,
        "newbalanceDest": 1338487.47,
    }


def _fetch_history(limit: int = 15) -> list[dict[str, Any]]:
    try:
        resp = requests.get(f"{API_BASE_URL}/investigations", params={"limit": limit}, timeout=20)
        resp.raise_for_status()
        data = resp.json()
        return data if isinstance(data, list) else []
    except Exception as exc:
        st.warning(f"Could not fetch investigations from API: {exc}")
        return []


if "tx_inputs" not in st.session_state:
    st.session_state.tx_inputs = _load_sample_row(0)

if "last_result" not in st.session_state:
    st.session_state.last_result = None

left_col, right_col = st.columns([1, 1.25], gap="large")

with left_col:
    st.subheader("1. Transaction Input")

    sample_idx = st.number_input("Sample CSV Row Index", min_value=0, step=1, value=0)
    if st.button("Load Sample Row"):
        st.session_state.tx_inputs = _load_sample_row(int(sample_idx))
        st.rerun()

    defaults = st.session_state.tx_inputs

    step_val = st.number_input("Step", min_value=0, step=1, value=int(defaults.get("step", 1)))
    type_encoded_val = st.number_input(
        "Type Encoded", min_value=0, step=1, value=int(defaults.get("type_encoded", 1))
    )
    amount_val = st.number_input(
        "Amount", min_value=0.0, step=100.0, format="%.2f", value=float(defaults.get("amount", 0.0))
    )
    old_orig_val = st.number_input(
        "Old Balance Origin",
        min_value=0.0,
        step=100.0,
        format="%.2f",
        value=float(defaults.get("oldbalanceOrg", 0.0)),
    )
    new_orig_val = st.number_input(
        "New Balance Origin",
        min_value=0.0,
        step=100.0,
        format="%.2f",
        value=float(defaults.get("newbalanceOrig", 0.0)),
    )
    old_dest_val = st.number_input(
        "Old Balance Destination",
        min_value=0.0,
        step=100.0,
        format="%.2f",
        value=float(defaults.get("oldbalanceDest", 0.0)),
    )
    new_dest_val = st.number_input(
        "New Balance Destination",
        min_value=0.0,
        step=100.0,
        format="%.2f",
        value=float(defaults.get("newbalanceDest", 0.0)),
    )

    run_clicked = st.button("Run Investigation", type="primary")

    if run_clicked:
        payload = {
            "step": int(step_val),
            "type_encoded": int(type_encoded_val),
            "amount": float(amount_val),
            "oldbalanceOrg": float(old_orig_val),
            "newbalanceOrig": float(new_orig_val),
            "oldbalanceDest": float(old_dest_val),
            "newbalanceDest": float(new_dest_val),
        }
        try:
            with st.spinner("Running fraud scoring, policy lookup, and SAR drafting..."):
                res = requests.post(f"{API_BASE_URL}/investigate", json=payload, timeout=120)
                res.raise_for_status()
                st.session_state.last_result = res.json()
        except Exception as exc:
            st.error(f"Investigation failed: {exc}")

with right_col:
    st.subheader("2. Investigation Result & SAR Draft")
    result = st.session_state.last_result

    if not result:
        st.info("Select or enter a transaction in the left panel and click **Run Investigation**.")
    else:
        risk_score = result.get("risk_score", "N/A")
        is_flagged = result.get("is_flagged", False)
        tx_id = result.get("transaction_id", "N/A")
        inv_id = result.get("investigation_id", "N/A")

        m1, m2, m3 = st.columns(3)
        m1.metric("Risk Score", risk_score)
        m2.metric("Flagged", "YES" if is_flagged else "NO")
        m3.metric("Investigation / TX ID", f"#{inv_id} / {tx_id}")

        st.markdown("### Matched Policies")
        st.write(_format_policies(result.get("matched_policies", [])))

        matched_list = result.get("matched_policies", [])
        if isinstance(matched_list, list) and any(
            isinstance(p, dict) and p.get("excerpt") for p in matched_list
        ):
            with st.expander("View Matched Policy Excerpts"):
                for p in matched_list:
                    if isinstance(p, dict):
                        st.markdown(f"**{_policy_item_to_str(p)}**")
                        if p.get("excerpt"):
                            st.caption(str(p["excerpt"]))

        top_drivers = result.get("top_drivers", [])
        if top_drivers:
            st.markdown("### Top Risk Drivers")
            st.dataframe(pd.DataFrame(top_drivers), width="stretch")

        st.markdown("### SAR Report & AI Analyst Narrative")
        sar_text = result.get("sar_report") or ""
        if sar_text:
            st.markdown(sar_text)
        else:
            st.warning("No SAR report returned.")

st.divider()
st.subheader("3. Recent Investigations (SQLite History)")
history = _fetch_history(limit=15)
if history:
    history_rows = []
    for h in history:
        history_rows.append(
            {
                "inv_id": h.get("investigation_id"),
                "tx_id": h.get("transaction_id"),
                "amount": h.get("amount"),
                "risk_score": h.get("risk_score"),
                "flagged": h.get("is_flagged"),
                "policies": _format_policies(h.get("matched_policies", [])),
                "created_at": h.get("created_at"),
            }
        )
    st.dataframe(pd.DataFrame(history_rows), width="stretch")
else:
    st.caption("No investigation history found yet.")