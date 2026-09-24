from app.workflow.progress import claim_progress


def statuses(state: dict) -> dict[str, str]:
    return {agent["key"]: agent["status"] for agent in claim_progress(state)}


def test_just_started() -> None:
    assert statuses({"workflow_status": "RUNNING"}) == {
        "ingestion": "running",
        "document_understanding": "pending",
        "policy_verification": "pending",
        "fraud_detection": "pending",
        "claim_evaluation": "pending",
        "human_approval": "pending",
    }


def test_agents_3_and_4_run_together() -> None:
    state = {"workflow_status": "RUNNING", "ingestion_status": "SUCCESS", "extracted_documents": []}

    result = statuses(state)

    assert result["document_understanding"] == "completed"
    assert result["policy_verification"] == result["fraud_detection"] == "running"


def test_waiting_for_reviewer_after_evaluation() -> None:
    state = {"workflow_status": "AWAITING_HUMAN_REVIEW", "ingestion_status": "SUCCESS",
             "extracted_documents": [], "policy_verification": {}, "fraud_detection": {},
             "claim_evaluation": {}}

    result = statuses(state)

    assert result["claim_evaluation"] == "completed"
    assert result["human_approval"] == "waiting"


def test_older_claim_without_evaluation_shows_skipped() -> None:
    state = {"workflow_status": "AWAITING_HUMAN_REVIEW", "ingestion_status": "SUCCESS",
             "extracted_documents": [], "policy_verification": {}, "fraud_detection": {}}

    assert statuses(state)["claim_evaluation"] == "skipped"


def test_ingestion_failed() -> None:
    result = statuses({"workflow_status": "INGESTION_FAILED", "ingestion_status": "FAILED"})

    assert result["ingestion"] == "failed"
    assert {result[k] for k in result if k != "ingestion"} == {"skipped"}


def test_error_marks_the_step_that_was_running() -> None:
    result = statuses({"workflow_status": "ERROR", "ingestion_status": "SUCCESS"})

    assert result["ingestion"] == "completed"
    assert result["document_understanding"] == "failed"
    assert result["policy_verification"] == "pending"


def test_decision_recorded() -> None:
    state = {"workflow_status": "COMPLETED", "ingestion_status": "SUCCESS", "extracted_documents": [],
             "policy_verification": {}, "fraud_detection": {}, "claim_evaluation": {},
             "human_approval": {"decision": "APPROVED"}}

    assert set(statuses(state).values()) == {"completed"}


def test_claim_evaluation_runs_after_checks_whatever_their_result() -> None:
    state = {"workflow_status": "RUNNING", "ingestion_status": "SUCCESS", "extracted_documents": [],
             "policy_verification": {"status": "COVERED"}, "fraud_detection": {"status": "INVESTIGATION_REQUIRED"}}

    assert statuses(state)["claim_evaluation"] == "running"
