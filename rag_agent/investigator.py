import json
import os
from pathlib import Path
from typing import Any
import requests

POLICY_DIR = Path(__file__).resolve().parent.parent / "policies"


def _format_drivers_readable(top_drivers: list[dict[str, Any]] | None) -> str:
    if not top_drivers:
        return "- None recorded"

    lines: list[str] = []
    for d in top_drivers:
        if isinstance(d, dict):
            feat = d.get("feature", "unknown")
            val = d.get("value", "N/A")
            contrib = d.get("contribution", "N/A")
            if isinstance(contrib, (int, float)):
                lines.append(f"- {feat}: value={val}, contribution={contrib:.4f}")
            else:
                lines.append(f"- {feat}: value={val}, contribution={contrib}")
        else:
            lines.append(f"- {d}")
    return "\n".join(lines)


def _load_policy_docs() -> list[dict[str, str]]:
    docs: list[dict[str, str]] = []
    if not POLICY_DIR.exists():
        return docs

    for path in sorted(POLICY_DIR.glob("*.md")):
        content = path.read_text(encoding="utf-8", errors="ignore").strip()
        first_line = next((line.lstrip("#").strip() for line in content.splitlines() if line.strip()), path.stem)
        docs.append(
            {
                "id": path.stem,
                "source": path.name,
                "title": first_line,
                "excerpt": content[:450],
            }
        )
    return docs


def _match_policies(tx_data: dict[str, Any], scored_tx: dict[str, Any]) -> list[dict[str, str]]:
    docs = _load_policy_docs()
    if not docs:
        return [
            {
                "id": "account_drain_and_velocity",
                "source": "account_drain_and_velocity.md",
                "title": "Account Drain & High-Value Transfer Policy",
                "excerpt": "High-value or full-balance drain transactions require heightened scrutiny.",
            },
            {
                "id": "sar_filing_guidelines",
                "source": "sar_filing_guidelines.md",
                "title": "Suspicious Activity Report (SAR) Drafting Guidelines",
                "excerpt": "Summarize amount, balances, risk drivers, and matching policies.",
            },
        ]

    # Prefer core compliance policies if present, up to 3
    preferred_order = [
        "account_drain_and_velocity",
        "transaction_types_and_hours",
        "sar_filing_guidelines",
    ]
    by_id = {doc["id"]: doc for doc in docs}
    selected: list[dict[str, str]] = []
    for pid in preferred_order:
        if pid in by_id:
            selected.append(by_id[pid])
    for doc in docs:
        if len(selected) >= 3:
            break
        if doc not in selected:
            selected.append(doc)
    return selected[:3]


def _generate_llm_narrative(prompt: str) -> str:
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    if not groq_key:
        return ""

    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b").strip()
    try:
        resp = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {groq_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "messages": [
                    {
                        "role": "system",
                        "content": "You are a concise financial fraud compliance analyst drafting clear SAR narratives.",
                    },
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.2,
            },
            timeout=45,
        )
        resp.raise_for_status()
        data = resp.json()
        choices = data.get("choices") or []
        if choices:
            content = (choices[0].get("message") or {}).get("content") or ""
            return content.strip()
    except Exception:
        return ""
    return ""


def investigate_transaction(
    tx_id: int | str,
    tx_data: dict[str, Any],
    scored_tx: dict[str, Any],
    top_drivers: list[dict[str, Any]] | None = None,
    investigation_id: int | str | None = None,
) -> dict[str, Any]:
    risk_score = float(scored_tx.get("risk_score", 0.0))
    is_flagged = bool(scored_tx.get("is_flagged", False))
    drivers_list = list(top_drivers or [])
    matched_policies = _match_policies(tx_data, scored_tx)

    policy_titles = ", ".join(p["title"] for p in matched_policies) or "None"
    drivers_readable = _format_drivers_readable(drivers_list)
    recommended_action = "FREEZE_PENDING_REVIEW" if is_flagged else "MONITOR_NO_ESCALATION"

    inv_label = f" (Investigation #{investigation_id})" if investigation_id is not None else ""
    amount = float(tx_data.get("amount", 0.0))
    old_orig = float(tx_data.get("oldbalanceOrg", 0.0))
    new_orig = float(tx_data.get("newbalanceOrig", 0.0))
    old_dest = float(tx_data.get("oldbalanceDest", 0.0))
    new_dest = float(tx_data.get("newbalanceDest", 0.0))

    base_report = (
        f"SAR DRAFT — Transaction ID: {tx_id}{inv_label}\n"
        f"Risk Score: {risk_score:.4f} | Flagged: {'YES' if is_flagged else 'NO'}\n"
        f"Recommended Action: {recommended_action}\n"
        f"Transaction Details: Amount={amount:.2f}, Origin={old_orig:.2f} -> {new_orig:.2f}, "
        f"Destination={old_dest:.2f} -> {new_dest:.2f}\n"
        f"Referenced Policies: {policy_titles}\n\n"
        f"Top Risk Drivers:\n{drivers_readable}"
    )

    llm_prompt = (
        f"Write a concise AI Analyst Narrative for Transaction ID {tx_id} "
        f"(Risk Score: {risk_score:.4f}, Flagged: {'YES' if is_flagged else 'NO'}, "
        f"Amount: {amount:.2f}, Origin: {old_orig:.2f} -> {new_orig:.2f}, "
        f"Destination: {old_dest:.2f} -> {new_dest:.2f}, Action: {recommended_action}).\n"
        f"Matched Policies: {policy_titles}\n"
        f"Top Risk Drivers:\n{drivers_readable}"
    )
    narrative = _generate_llm_narrative(llm_prompt)

    if narrative:
        sar_report = f"{base_report}\n\nAI Analyst Narrative:\n{narrative}"
    else:
        sar_report = (
            f"{base_report}\n\nAI Analyst Narrative:\n"
            f"Transaction {tx_id} of amount {amount:.2f} was scored at {risk_score:.4f} "
            f"({'flagged for review' if is_flagged else 'within normal thresholds'}). "
            f"Recommended disposition: {recommended_action}."
        )

    return {
        "tx_id": tx_id,
        "investigation_id": investigation_id,
        "risk_score": risk_score,
        "is_flagged": is_flagged,
        "top_drivers": drivers_list,
        "matched_policies": matched_policies,
        "sar_report": sar_report,
        "raw_context": json.dumps({"tx_data": tx_data, "scored_tx": scored_tx}),
    }