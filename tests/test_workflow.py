import threading
import time

import pytest

from app.workflow.claim_workflow import build_workflow, run_workflow, workflow_steps


def fake_nodes(coverage: str = "COVERED", screening: str = "CLEAR", ingestion: str = "SUCCESS",
               calls: list[str] | None = None) -> dict:
    calls = calls if calls is not None else []

    def node(name: str, output: dict):
        def run(state: dict) -> dict:
            calls.append(name)
            return output
        return run

    return {
        "ingestion": node("ingestion", {"customer": {"customer_id": "C"}, "policy": {"policy_no": "P"},
                                        "ingestion_status": ingestion, "errors": []}),
        "document_understanding": node("document_understanding",
                                       {"extracted_documents": [], "claim_details": {"fields": {}}}),
        "policy_verification": node("policy_verification", {"policy_verification": {"status": coverage}}),
        "fraud_detection": node("fraud_detection", {"fraud_features": {},
                                                    "fraud_detection": {"status": screening}}),
        "claim_evaluation": node("claim_evaluation", {"claim_evaluation": {"evaluation_status": "CALCULATED"}}),
    }


def run(**kwargs) -> tuple[dict, list[str]]:
    calls: list[str] = []
    workflow = build_workflow(fake_nodes(calls=calls, **kwargs))
    return run_workflow("C", "P", ["a.pdf"], workflow=workflow), calls


def test_covered_and_clear_runs_claim_evaluation() -> None:
    state, calls = run()

    assert calls[:2] == ["ingestion", "document_understanding"]
    assert set(calls[2:4]) == {"policy_verification", "fraud_detection"}
    assert calls[4] == "claim_evaluation"
    assert state["workflow_status"] == "AWAITING_HUMAN_REVIEW"
    assert state["claim_evaluation"] == {"evaluation_status": "CALCULATED"}
    assert state["documents"] == ["a.pdf"]


@pytest.mark.parametrize(
    ("coverage", "screening"),
    [
        ("NOT_COVERED", "CLEAR"),
        ("INSUFFICIENT_EVIDENCE", "CLEAR"),
        ("COVERED", "INVESTIGATION_REQUIRED"),
    ],
)
def test_claim_evaluation_runs_for_every_verified_claim(coverage: str, screening: str) -> None:
    state, calls = run(coverage=coverage, screening=screening)

    assert calls[-1] == "claim_evaluation"
    assert state["claim_evaluation"] == {"evaluation_status": "CALCULATED"}
    assert state["workflow_status"] == "AWAITING_HUMAN_REVIEW"


def test_ingestion_failure_stops_workflow() -> None:
    state, calls = run(ingestion="FAILED")

    assert calls == ["ingestion"]
    assert state["workflow_status"] == "INGESTION_FAILED"


def test_policy_verification_and_fraud_detection_run_in_parallel() -> None:
    running = []
    overlap = threading.Event()
    lock = threading.Lock()

    def slow(name: str, output: dict):
        def run_node(state: dict) -> dict:
            with lock:
                running.append(name)
                if len(running) == 2:
                    overlap.set()
            time.sleep(0.2)
            with lock:
                running.remove(name)
            return output
        return run_node

    nodes = fake_nodes()
    nodes["policy_verification"] = slow("policy_verification", {"policy_verification": {"status": "COVERED"}})
    nodes["fraud_detection"] = slow("fraud_detection", {"fraud_detection": {"status": "CLEAR"}})

    run_workflow("C", "P", [], workflow=build_workflow(nodes))

    assert overlap.is_set()


def test_workflow_steps_yield_state_after_each_step() -> None:
    steps = list(workflow_steps("C", "P", ["a.pdf"], workflow=build_workflow(fake_nodes())))

    assert steps[0]["workflow_status"] == "RUNNING"
    assert "ingestion_status" in steps[1]
    assert "extracted_documents" in steps[2]
    assert "policy_verification" in steps[3] and "fraud_detection" in steps[3]  # same step
    assert "claim_evaluation" in steps[4] and steps[4]["workflow_status"] == "RUNNING"
    assert steps[-1]["workflow_status"] == "AWAITING_HUMAN_REVIEW"
