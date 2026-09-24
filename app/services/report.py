"""Claim report for the policyholder, built from the agents' results."""

from typing import Any, Literal

Result = Literal["SUCCESS", "FAILURE", "NOT_RUN"]

EXCERPT_CHARS = 240


def documents_report(state: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "file_name": doc.get("file_name"),
            "document_type": doc.get("document_type"),
            "read_method": doc.get("extraction_method"),
            "verified": doc.get("error") is None,
            "fields_extracted": len(doc.get("fields") or {}),
            "error": doc.get("error"),
        }
        for doc in state.get("extracted_documents") or []
    ]


def policy_verification_report(state: dict[str, Any]) -> dict[str, Any]:
    verification = state.get("policy_verification")
    if not verification:
        return {"result": "NOT_RUN"}
    return {
        "result": "SUCCESS" if verification.get("status") == "COVERED" else "FAILURE",
        "status": verification.get("status"),
        "coverage_type": verification.get("coverage_type"),
        "covered_items": verification.get("covered_items") or [],
        "exclusions_triggered": verification.get("exclusions_triggered") or [],
        "coverage_limit": verification.get("coverage_limit"),
        "policy_evidence": [
            {"section": chunk.get("section"), "excerpt": (chunk.get("content") or "")[:EXCERPT_CHARS]}
            for chunk in verification.get("evidence") or []
        ],
        "note": verification.get("error"),
    }


def ml_verification_report(state: dict[str, Any]) -> dict[str, Any]:
    detection = state.get("fraud_detection")
    if not detection:
        return {"result": "NOT_RUN"}
    return {
        "result": "SUCCESS" if detection.get("status") == "CLEAR" else "FAILURE",
        "status": detection.get("status"),
        "model": (detection.get("model") or {}).get("estimator"),
        "note": detection.get("error"),
    }


def evaluation_report(state: dict[str, Any]) -> dict[str, Any]:
    evaluation = state.get("claim_evaluation")
    claimed = ((state.get("claim_details") or {}).get("fields") or {}).get("claimed_amount", {}).get("value")
    if not evaluation:
        return {"result": "NOT_RUN", "claimed_amount": claimed}
    return {
        "result": "SUCCESS" if evaluation.get("recommended_payable_amount") is not None else "FAILURE",
        "evaluation_status": evaluation.get("evaluation_status"),
        "claimed_amount": claimed,
        "estimated_damage_amount": evaluation.get("estimated_damage_amount"),
        "covered_damage_amount": evaluation.get("covered_damage_amount"),
        "deductions": evaluation.get("deductions") or [],
        "predicted_payable_amount": evaluation.get("recommended_payable_amount"),
        "coverage_limit": evaluation.get("coverage_limit"),
    }


def human_review_report(state: dict[str, Any]) -> dict[str, Any]:
    approval = state.get("human_approval")
    if not approval:
        return {"status": "PENDING"}
    return {
        "status": "DECIDED",
        "decision": approval.get("decision"),
        "approved_amount": approval.get("approved_amount"),
        "comments": approval.get("comments"),
    }


def build_claim_report(state: dict[str, Any]) -> dict[str, Any]:
    fields = (state.get("claim_details") or {}).get("fields") or {}
    return {
        "workflow_status": state.get("workflow_status"),
        "claim_details": {name: field.get("value") for name, field in fields.items()},
        "documents": documents_report(state),
        "policy_verification": policy_verification_report(state),
        "ml_verification": ml_verification_report(state),
        "claim_evaluation": evaluation_report(state),
        "human_review": human_review_report(state),
    }
