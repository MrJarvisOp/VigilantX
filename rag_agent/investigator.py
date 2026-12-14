from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

try:
    from groq import Groq
except ImportError:
    Groq = None


BASE_DIR = Path(__file__).resolve().parent.parent
POLICIES_DIR = BASE_DIR / "data" / "policies"

load_dotenv(BASE_DIR / ".env")


def load_policies(policies_dir: Path = POLICIES_DIR) -> list[dict[str, str]]:
    """Load markdown compliance policy documents from data/policies."""
    policies: list[dict[str, str]] = []
    if not policies_dir.exists():
        return policies

    for md_file in sorted(policies_dir.glob("*.md")):
        try:
            content = md_file.read_text(encoding="utf-8")
        except OSError:
            continue

        title_match = re.search(r"^#\s+(.+)$", content, flags=re.MULTILINE)
        title = title_match.group(1).strip() if title_match else md_file.stem.replace("_", " ").title()
        policies.append(
            {
                "id": md_file.stem,
                "source": md_file.name,
                "title": title,
                "content": content,
            }
        )
    return policies


def retrieve_relevant_policies(
    tx_data: dict[str, Any],
    top_drivers: list[Any] | None = None,
    policies: list[dict[str, str]] | None = None,
    top_k: int = 3,
) -> list[dict[str, str]]:
    """Retrieve matching policy documents using keyword and driver overlap."""
    policy_docs = policies if policies is not None else load_policies()
    if not policy_docs:
        return []

    query_parts = [f"{k} {v}" for k, v in tx_data.items() if v is not None]
    if top_drivers:
        query_parts.extend(str(d) for d in top_drivers)

    query_text = " ".join(query_parts).lower()
    tokens = {tok for tok in re.findall(r"[a-z0-9_]+", query_text) if len(tok) > 2}

    scored_docs: list[tuple[int, dict[str, str]]] = []
    for doc in policy_docs:
        haystack = f"{doc['title']} {doc['content']}".lower()
        score = sum(1 for tok in tokens if tok in haystack)

        if any(w in query_text for w in ("velocity", "drain", "burst", "rapid", "frequency")):
            if "drain" in doc["id"] or "velocity" in haystack:
                score += 4
        if any(w in query_text for w in ("night", "hour", "time", "channel", "wire", "crypto", "atm")):
            if "transaction_types" in doc["id"] or "hour" in haystack:
                score += 4
        if "sar" in haystack or "suspicious" in haystack:
            score += 1

        scored_docs.append((score, doc))

    scored_docs.sort(key=lambda item: item[0], reverse=True)
    selected = [doc for score, doc in scored_docs[:top_k] if score > 0]
    if not selected:
        selected = [doc for _, doc in scored_docs[: min(top_k, len(scored_docs))]]

    results: list[dict[str, str]] = []
    for doc in selected:
        excerpt = " ".join(doc["content"].split())[:350]
        results.append(
            {
                "id": doc["id"],
                "source": doc["source"],
                "title": doc["title"],
                "excerpt": excerpt,
            }
        )
    return results


def build_sar_draft(
    tx_id: str,
    scored_tx: dict[str, Any],
    top_drivers: list[Any],
    matched_policies: list[dict[str, str]],
) -> str:
    """Create a deterministic Suspicious Activity Report (SAR) draft."""
    risk_score = scored_tx.get("risk_score", 0.0)
    is_flagged = bool(scored_tx.get("is_flagged", False))

    try:
        numeric_score = float(risk_score)
    except (TypeError, ValueError):
        numeric_score = 0.0

    if is_flagged and numeric_score >= 0.75:
        recommended_action = "FREEZE_PENDING_REVIEW"
    elif is_flagged or numeric_score >= 0.50:
        recommended_action = "HOLD_AND_VERIFY"
    else:
        recommended_action = "CLEAR_FALSE_POSITIVE"

    drivers_str = ", ".join(str(d) for d in top_drivers) if top_drivers else "No dominant feature drivers reported"
    policy_titles = ", ".join(p.get("title", p.get("source", "Policy")) for p in matched_policies) or "Standard Compliance Review"

    lines = [
        f"SAR DRAFT — Transaction ID: {tx_id}",
        f"Risk Score: {numeric_score:.4f} | Flagged: {'YES' if is_flagged else 'NO'}",
        f"Recommended Action: {recommended_action}",
        f"Top Risk Drivers: {drivers_str}",
        f"Referenced Policies: {policy_titles}",
        (
            f"Summary: Transaction {tx_id} was evaluated by the Tier 1 risk scorer with score "
            f"{numeric_score:.4f}. Key contributing signals: {drivers_str}. "
            f"Aligned against compliance guidance ({policy_titles}); recommended disposition is {recommended_action}."
        ),
    ]
    return "\n".join(lines)


def _generate_groq_sar_narrative(
    tx_id: str,
    scored_tx: dict[str, Any],
    top_drivers: list[Any],
    matched_policies: list[dict[str, str]],
    base_sar_draft: str,
) -> str | None:
    """Generate a grounded SAR analyst narrative using the Groq SDK; return None on fallback cases."""
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key or Groq is None:
        return None

    model_name = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b").strip()
    policy_context = (
        "\n".join(
            f"- {p.get('title', p.get('source', 'Policy'))}: {p.get('excerpt', '')[:300]}"
            for p in matched_policies
        )
        or "No specific policy matched."
    )
    drivers_text = ", ".join(str(d) for d in top_drivers) if top_drivers else "None listed"

    system_msg = (
        "You are a financial fraud compliance analyst drafting concise Suspicious Activity Report (SAR) narratives. "
        "Use ONLY the supplied facts and policy context. Never invent amounts, dates, account IDs, or external rules."
    )
    user_msg = (
        f"Transaction ID: {tx_id}\n"
        f"Risk Score: {scored_tx.get('risk_score')}\n"
        f"Is Flagged: {scored_tx.get('is_flagged')}\n"
        f"Top Drivers: {drivers_text}\n"
        f"Matched Policies:\n{policy_context}\n\n"
        f"Deterministic Draft:\n{base_sar_draft}\n\n"
        "Write a factual 4-6 line analyst summary explaining the risk signals, policy relevance, "
        "and next review step."
    )

    try:
        client = Groq(api_key=api_key, timeout=30.0)
        completion = client.chat.completions.create(
            model=model_name,
            messages=[
                {"role": "system", "content": system_msg},
                {"role": "user", "content": user_msg},
            ],
            temperature=0.2,
            max_tokens=800,
        )
        choices = completion.choices or []
        if not choices or not choices[0].message:
            return None
        content = (choices[0].message.content or "").strip()
        return content or None
    except Exception:
        return None


def investigate_transaction(
    tx_id: str,
    tx_data: dict[str, Any],
    scored_tx: dict[str, Any],
    top_drivers: list[Any] | None = None,
    investigation_id: str | None = None,
) -> dict[str, Any]:
    """Run policy retrieval and SAR drafting with optional Groq narrative and safe fallback."""
    drivers = list(top_drivers) if top_drivers else list(scored_tx.get("top_drivers") or [])
    matched_policies = retrieve_relevant_policies(tx_data=tx_data, top_drivers=drivers)
    sar_report = build_sar_draft(
        tx_id=tx_id,
        scored_tx=scored_tx,
        top_drivers=drivers,
        matched_policies=matched_policies,
    )

    llm_narrative = _generate_groq_sar_narrative(
        tx_id=tx_id,
        scored_tx=scored_tx,
        top_drivers=drivers,
        matched_policies=matched_policies,
        base_sar_draft=sar_report,
    )
    if llm_narrative:
        sar_report = f"{sar_report}\n\nAI Analyst Narrative:\n{llm_narrative}"

    return {
        "transaction_id": tx_id,
        "investigation_id": investigation_id,
        "risk_score": scored_tx.get("risk_score"),
        "is_flagged": scored_tx.get("is_flagged"),
        "top_drivers": drivers,
        "matched_policies": matched_policies,
        "sar_report": sar_report,
    }