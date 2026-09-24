from unittest.mock import MagicMock, patch

import psycopg

from app.agents.coverage_assessment import CoverageAssessment, assess_coverage
from app.services.database import DatabaseConfigError
from app.services.llm import LlmError
from app.agents.policy_verification import build_claim_summary, policy_verification_agent

POLICY = {"policy_no": "MOTOR-001", "insurance_type_code": "MOTOR"}
CLAIM_DETAILS = {
    "insurance_type": "MOTOR",
    "fields": {
        "incident_description": {"value": "Rear collision at signal", "confidence": 0.9,
                                 "source_file": "fir.pdf", "evidence": "rear collision"},
        "repair_estimate_amount": {"value": "45,000", "confidence": 0.8,
                                   "source_file": "estimate.pdf", "evidence": "Total 45,000"},
    },
}
EXTRACTED_DOCUMENTS = [
    {"document_type": "police_report", "error": None},
    {"document_type": "repair_estimate", "error": None},
    {"document_type": "unknown", "error": "OCR failed."},
]
COVERAGE_CHUNK = {"chunk_id": 11, "policy_no": "MOTOR-001", "document_name": "MOTOR-001.pdf",
                  "section": "2. Coverage Rules", "content": "Own damage from accidents is covered.",
                  "similarity": 0.82}
EXCLUSION_CHUNK = {"chunk_id": 12, "policy_no": "MOTOR-001", "document_name": "MOTOR-001.pdf",
                   "section": "5. Key Exclusions / Conditions",
                   "content": "Mechanical breakdown is excluded.", "similarity": 0.71}
CHUNKS = [COVERAGE_CHUNK, EXCLUSION_CHUNK]

STATE = {"policy": POLICY, "claim_details": CLAIM_DETAILS, "extracted_documents": EXTRACTED_DOCUMENTS}


def assessment(**overrides) -> CoverageAssessment:
    values = {
        "status": "COVERED",
        "coverage_found": True,
        "coverage_type": "Own damage",
        "covered_items": ["Accidental collision damage"],
        "exclusions_triggered": [],
        "coverage_limit": None,
        "evidence_chunk_ids": [11],
    }
    return CoverageAssessment(**(values | overrides))


def run(
    retrieved: list | Exception = CHUNKS,
    llm_result: CoverageAssessment | Exception | None = None,
    state: dict = STATE,
) -> tuple[dict, MagicMock, MagicMock]:
    retriever = MagicMock(
        side_effect=retrieved if isinstance(retrieved, Exception) else None, return_value=retrieved
    )
    assessor = MagicMock(
        side_effect=llm_result if isinstance(llm_result, Exception) else None,
        return_value=llm_result or assessment(),
    )
    result = policy_verification_agent(state, retriever=retriever, assessor=assessor)
    return result, retriever, assessor


def test_covered() -> None:
    result, retriever, assessor = run()

    assert set(result) == {"policy_verification"}
    assert result["policy_verification"] == {
        "status": "COVERED",
        "coverage_found": True,
        "coverage_type": "Own damage",
        "covered_items": ["Accidental collision damage"],
        "exclusions_triggered": [],
        "coverage_limit": None,
        "evidence": [COVERAGE_CHUNK],
        "error": None,
    }
    policy_no, query = retriever.call_args.args
    assert policy_no == "MOTOR-001"
    assert "Rear collision at signal" in query
    assessor.assert_called_once_with(query, CHUNKS)


def test_not_covered() -> None:
    llm_result = assessment(
        status="NOT_COVERED",
        coverage_found=False,
        coverage_type=None,
        covered_items=[],
        exclusions_triggered=["Mechanical breakdown"],
        evidence_chunk_ids=[12],
    )
    result, _, _ = run(llm_result=llm_result)

    verification = result["policy_verification"]
    assert verification["status"] == "NOT_COVERED"
    assert verification["exclusions_triggered"] == ["Mechanical breakdown"]
    assert verification["evidence"] == [EXCLUSION_CHUNK]


def test_insufficient_evidence_from_llm() -> None:
    llm_result = assessment(
        status="INSUFFICIENT_EVIDENCE", coverage_found=True, covered_items=["x"], evidence_chunk_ids=[11]
    )
    result, _, _ = run(llm_result=llm_result)

    verification = result["policy_verification"]
    assert verification["status"] == "INSUFFICIENT_EVIDENCE"
    assert verification["coverage_found"] is False
    assert verification["covered_items"] == []
    assert verification["evidence"] == [COVERAGE_CHUNK]
    assert verification["error"] is None


def test_empty_retrieval_skips_llm() -> None:
    result, _, assessor = run(retrieved=[])

    verification = result["policy_verification"]
    assert verification["status"] == "INSUFFICIENT_EVIDENCE"
    assert verification["error"] == "No indexed policy evidence found for this policy."
    assert verification["evidence"] == []
    assessor.assert_not_called()


def test_database_retrieval_failure() -> None:
    result, _, assessor = run(retrieved=psycopg.OperationalError("password=secret"))

    verification = result["policy_verification"]
    assert verification["status"] == "INSUFFICIENT_EVIDENCE"
    assert verification["error"] == "Policy evidence retrieval failed."
    assert "secret" not in str(result)
    assessor.assert_not_called()


def test_missing_vector_table_is_retrieval_failure() -> None:
    result, _, _ = run(retrieved=psycopg.errors.UndefinedTable("policy_chunks"))

    assert result["policy_verification"]["error"] == "Policy evidence retrieval failed."


def test_database_not_configured_is_retrieval_failure() -> None:
    result, _, _ = run(retrieved=DatabaseConfigError("DATABASE_URL is not set in .env"))

    assert result["policy_verification"]["error"] == "Policy evidence retrieval failed."


def test_embedding_model_unavailable_is_retrieval_failure() -> None:
    result, _, _ = run(retrieved=OSError("cannot download model"))

    assert result["policy_verification"]["error"] == "Policy evidence retrieval failed."


def test_llm_failure() -> None:
    result, _, _ = run(llm_result=LlmError("LLM request failed."))

    verification = result["policy_verification"]
    assert verification["status"] == "INSUFFICIENT_EVIDENCE"
    assert verification["error"] == "LLM request failed."


def test_decision_without_cited_evidence_is_not_trusted() -> None:
    result, _, _ = run(llm_result=assessment(evidence_chunk_ids=[999]))

    verification = result["policy_verification"]
    assert verification["status"] == "INSUFFICIENT_EVIDENCE"
    assert verification["error"] == "LLM result did not cite retrieved policy evidence."
    assert verification["covered_items"] == []


def test_missing_policy() -> None:
    result, retriever, _ = run(state={"policy": None, "claim_details": CLAIM_DETAILS})

    assert result["policy_verification"]["error"] == "Policy context is missing."
    retriever.assert_not_called()


def test_no_claim_details() -> None:
    state = {"policy": POLICY, "claim_details": {"insurance_type": "MOTOR", "fields": {}}}
    result, retriever, _ = run(state=state)

    assert result["policy_verification"]["error"] == "No claim details to verify."
    retriever.assert_not_called()


def test_claim_summary_lists_fields_and_successful_document_types() -> None:
    summary = build_claim_summary(CLAIM_DETAILS, EXTRACTED_DOCUMENTS)

    assert summary == (
        "Insurance type: MOTOR\n"
        "incident_description: Rear collision at signal\n"
        "repair_estimate_amount: 45,000\n"
        "Submitted documents: police_report, repair_estimate"
    )


def test_assess_coverage_sends_claim_and_excerpts() -> None:
    with patch("app.agents.coverage_assessment.parse_structured", return_value=assessment()) as parse:
        assess_coverage("claim summary text", CHUNKS)

    system, user_content, output_format = parse.call_args.args
    assert "Use ONLY the policy excerpts" in system
    assert "claim summary text" in user_content
    assert '<excerpt chunk_id="11" section="2. Coverage Rules">' in user_content
    assert "Mechanical breakdown is excluded." in user_content
    assert output_format is CoverageAssessment
