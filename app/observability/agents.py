"""Per-agent instrumentation: a LangSmith run and Prometheus metrics around each workflow node.

The agents themselves are unchanged; the workflow wraps each node with `instrument_agent`.
Recorded output is a summary (statuses, counts, amounts), never document content.
"""

import time
from collections.abc import Callable
from typing import Any

from app.workflow.state import ClaimState
from app.observability import metrics, tracing

Node = Callable[[ClaimState], ClaimState]

AGENT_LABELS = {
    "ingestion": "agent_1_ingestion",
    "document_understanding": "agent_2_document_understanding",
    "policy_verification": "agent_3_policy_verification",
    "fraud_detection": "agent_4_fraud_detection",
    "claim_evaluation": "agent_5_claim_evaluation",
    "human_approval": "agent_6_human_approval",
}


def summarize_output(agent: str, output: ClaimState) -> tuple[str, dict[str, Any]]:
    """Return (status, metadata) for an agent's output. Status is 'success' or a failure reason."""
    if agent == "ingestion":
        ok = output.get("ingestion_status") == "SUCCESS"
        policy = output.get("policy") or {}
        return ("success" if ok else "failed"), {
            "ingestion_status": output.get("ingestion_status"),
            "error_count": len(output.get("errors") or []),
            "insurance_type": policy.get("insurance_type_code"),
        }

    if agent == "document_understanding":
        documents = output.get("extracted_documents") or []
        verified = [doc for doc in documents if doc.get("error") is None]
        status = "success" if documents and len(verified) == len(documents) else ("partial" if verified else "failed")
        return status, {
            "documents": len(documents),
            "documents_verified": len(verified),
            "fields_extracted": sum(len(doc.get("fields") or {}) for doc in documents),
            "read_methods": sorted({doc.get("extraction_method") or "none" for doc in documents}),
        }

    if agent == "policy_verification":
        verification = output.get("policy_verification") or {}
        return ("failed" if verification.get("error") else "success"), {
            "coverage_status": verification.get("status"),
            "evidence_chunks": len(verification.get("evidence") or []),
            "error": verification.get("error"),
        }

    if agent == "fraud_detection":
        detection = output.get("fraud_detection") or {}
        features = output.get("fraud_features") or {}
        return ("failed" if detection.get("error") else "success"), {
            "screening_status": detection.get("status"),
            "probability": detection.get("probability"),
            "model": (detection.get("model") or {}).get("estimator"),
            "imputed_features": len(features.get("imputed_features") or []),
            "error": detection.get("error"),
        }

    if agent == "claim_evaluation":
        evaluation = output.get("claim_evaluation") or {}
        status = evaluation.get("evaluation_status")
        return ("success" if status in ("CALCULATED", "NOT_COVERED") else "incomplete"), {
            "evaluation_status": status,
            "recommended_payable_amount": evaluation.get("recommended_payable_amount"),
        }

    return "success", {}


def record_ml_outcome(output: ClaimState) -> None:
    detection = output.get("fraud_detection") or {}
    missing = bool((output.get("fraud_features") or {}).get("missing_required_features"))
    metrics.ml_screening(detection.get("status"), detection.get("probability"), missing)


def instrument_agent(agent: str, node: Node) -> Node:
    label = AGENT_LABELS.get(agent, agent)

    def run(state: ClaimState) -> ClaimState:
        policy = state.get("policy") or {}
        started = time.perf_counter()
        with tracing.observe(
            label,
            inputs={"policy_no": state.get("policy_no"), "workflow_status": state.get("workflow_status")},
            metadata={
                "agent_name": label,
                "policy_no": state.get("policy_no"),
                "insurance_type": policy.get("insurance_type_code"),
                "workflow_status": state.get("workflow_status"),
            },
        ) as span:
            try:
                output = node(state)
            except Exception:
                metrics.agent_finished(label, "exception", time.perf_counter() - started)
                raise
            status, summary = summarize_output(agent, output)
            span.update(outputs=summary, metadata={"agent_status": status})
        metrics.agent_finished(label, status, time.perf_counter() - started)
        if agent == "fraud_detection":
            record_ml_outcome(output)
        return output

    run.__name__ = f"instrumented_{agent}"
    return run
