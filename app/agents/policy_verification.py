"""Agent 3: Policy Verification Agent.

Retrieves the customer's policy wording from pgvector and uses the LLM to
check whether the claim is supported by it. Does not detect fraud, calculate
payout, approve/reject the claim, or set the workflow status.
"""

import logging
from collections.abc import Callable

import psycopg

from app.agents.coverage_assessment import CoverageAssessment, assess_coverage
from app.services.database import DatabaseConfigError
from app.services.llm import LlmError
from app.workflow.state import ClaimDetails, ClaimState, ExtractedDocument, PolicyVerification
from app.rag.retrieval import retrieve_policy_chunks
from app.rag.vector_store import PolicyChunk

logger = logging.getLogger(__name__)

Retriever = Callable[[str, str], list[PolicyChunk]]
Assessor = Callable[[str, list[PolicyChunk]], CoverageAssessment]


def policy_verification_agent(
    state: ClaimState,
    retriever: Retriever = retrieve_policy_chunks,
    assessor: Assessor = assess_coverage,
) -> ClaimState:
    """Return policy_verification for the shared state."""
    return {"policy_verification": verify_policy(state, retriever, assessor)}


def verify_policy(state: ClaimState, retriever: Retriever, assessor: Assessor) -> PolicyVerification:
    policy_no = (state.get("policy") or {}).get("policy_no")
    if not policy_no:
        return insufficient_evidence("Policy context is missing.")

    claim_summary = build_claim_summary(state.get("claim_details"), state.get("extracted_documents"))
    if not claim_summary:
        return insufficient_evidence("No claim details to verify.")

    try:
        chunks = retriever(policy_no, claim_summary)
    except (psycopg.Error, DatabaseConfigError, OSError):
        logger.exception("Policy evidence retrieval failed")
        return insufficient_evidence("Policy evidence retrieval failed.")

    if not chunks:
        return insufficient_evidence("No indexed policy evidence found for this policy.")

    try:
        assessment = assessor(claim_summary, chunks)
    except LlmError as error:
        return insufficient_evidence(str(error))

    return to_policy_verification(assessment, chunks)


def build_claim_summary(
    claim_details: ClaimDetails | None, extracted_documents: list[ExtractedDocument] | None
) -> str:
    """Describe the claim as plain text; used as the retrieval query and LLM input."""
    fields = (claim_details or {}).get("fields") or {}
    if not fields:
        return ""

    lines = [f"Insurance type: {claim_details.get('insurance_type')}"]
    lines += [f"{name}: {field['value']}" for name, field in fields.items()]

    document_types = sorted(
        {doc["document_type"] for doc in extracted_documents or [] if not doc["error"]}
    )
    if document_types:
        lines.append(f"Submitted documents: {', '.join(document_types)}")
    return "\n".join(lines)


def to_policy_verification(
    assessment: CoverageAssessment, chunks: list[PolicyChunk]
) -> PolicyVerification:
    cited_ids = set(assessment.evidence_chunk_ids)
    evidence = [dict(chunk) for chunk in chunks if chunk["chunk_id"] in cited_ids]

    if assessment.status == "INSUFFICIENT_EVIDENCE":
        return insufficient_evidence(None, evidence)
    if not evidence:
        # A decision that cites no retrieved policy wording is not grounded.
        return insufficient_evidence("LLM result did not cite retrieved policy evidence.")

    return {
        "status": assessment.status,
        "coverage_found": assessment.coverage_found,
        "coverage_type": assessment.coverage_type,
        "covered_items": assessment.covered_items,
        "exclusions_triggered": assessment.exclusions_triggered,
        "coverage_limit": assessment.coverage_limit,
        "evidence": evidence,
        "error": None,
    }


def insufficient_evidence(
    error: str | None, evidence: list[dict] | None = None
) -> PolicyVerification:
    return {
        "status": "INSUFFICIENT_EVIDENCE",
        "coverage_found": False,
        "coverage_type": None,
        "covered_items": [],
        "exclusions_triggered": [],
        "coverage_limit": None,
        "evidence": evidence or [],
        "error": error,
    }
