"""Read-only summary of the claim assessment for the human reviewer."""

from typing import Any

from app.workflow.state import ClaimState

EVIDENCE_PREVIEW_CHARS = 300


def build_review_summary(state: ClaimState) -> dict[str, Any]:
    customer = state.get("customer") or {}
    policy = state.get("policy") or {}
    claim_details = state.get("claim_details") or {}
    verification = state.get("policy_verification") or {}
    fraud = state.get("fraud_detection") or {}
    evaluation = state.get("claim_evaluation") or {}

    return {
        "customer": {
            key: customer.get(key) for key in ("customer_id", "full_name", "email", "phone", "city", "state")
        },
        "policy": {
            key: policy.get(key)
            for key in ("policy_no", "insurance_type_code", "policy_name", "sum_insured",
                        "policy_status", "policy_start_date", "policy_end_date")
        },
        "claim": {
            "insurance_type": claim_details.get("insurance_type"),
            "fields": claim_details.get("fields") or {},
        },
        "coverage": {
            key: verification.get(key)
            for key in ("status", "coverage_type", "covered_items", "exclusions_triggered",
                        "coverage_limit", "error")
        },
        "investigation": {
            "status": fraud.get("status"),
            "investigation_required": fraud.get("investigation_required"),
            "probability": fraud.get("probability"),
            "model": (fraud.get("model") or {}).get("estimator"),
            "error": fraud.get("error"),
        },
        "evaluation": {
            key: evaluation.get(key)
            for key in ("evaluation_status", "estimated_damage_amount", "covered_damage_amount",
                        "deductions", "recommended_payable_amount", "coverage_limit")
        },
        "policy_evidence": [
            {
                "chunk_id": chunk.get("chunk_id"),
                "document_name": chunk.get("document_name"),
                "section": chunk.get("section"),
                "content": (chunk.get("content") or "")[:EVIDENCE_PREVIEW_CHARS],
            }
            for chunk in verification.get("evidence") or []
        ],
    }


def format_review_summary(summary: dict[str, Any]) -> str:
    lines: list[str] = []

    def section(title: str, values: dict[str, Any]) -> None:
        lines.append(f"\n== {title} ==")
        lines.extend(f"  {key}: {value}" for key, value in values.items())

    section("Customer", summary["customer"])
    section("Policy", summary["policy"])

    lines.append("\n== Claim ==")
    lines.append(f"  insurance_type: {summary['claim']['insurance_type']}")
    for name, field in summary["claim"]["fields"].items():
        lines.append(
            f"  {name}: {field.get('value')}  "
            f"[source: {field.get('source_file')}; evidence: \"{field.get('evidence')}\"]"
        )

    section("Coverage result", summary["coverage"])
    section("Investigation result (screening signal, not a fraud finding)", summary["investigation"])
    section("Claim evaluation", summary["evaluation"])

    lines.append("\n== Supporting policy evidence ==")
    for chunk in summary["policy_evidence"]:
        lines.append(f"  [chunk {chunk['chunk_id']}] {chunk['document_name']} - {chunk['section']}")
        lines.append(f"    {chunk['content']}")
    if not summary["policy_evidence"]:
        lines.append("  (none)")

    return "\n".join(lines)
