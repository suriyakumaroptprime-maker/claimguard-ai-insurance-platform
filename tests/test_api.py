from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

import app.main as api
from app.services import claims
from app.services.repository import get_repository

NOW = datetime(2026, 9, 23, tzinfo=timezone.utc)
REVIEW_STATE = {
    "customer_id": "CUS-M001",
    "policy_no": "MOTOR-001",
    "workflow_status": "AWAITING_HUMAN_REVIEW",
    "customer": {"customer_id": "CUS-M001", "full_name": "Test User"},
    "policy": {"policy_no": "MOTOR-001", "insurance_type_code": "MOTOR"},
    "claim_details": {"insurance_type": "MOTOR", "fields": {}},
    "policy_verification": {"status": "COVERED", "evidence": []},
    "fraud_detection": {"status": "CLEAR", "probability": 0.2},
    "claim_evaluation": {"recommended_payable_amount": 45000.0, "evaluation_status": "CALCULATED"},
}


class FakeRepository:
    def __init__(self) -> None:
        self.records: dict[UUID, dict] = {}

    def create(self, claim_id, state):
        self.records[claim_id] = {"claim_id": claim_id, "customer_id": state["customer_id"],
                                  "policy_no": state["policy_no"], "workflow_status": state["workflow_status"],
                                  "state": dict(state), "created_at": NOW, "updated_at": NOW}

    def save_state(self, claim_id, state):
        self.records[claim_id].update(workflow_status=state["workflow_status"], state=dict(state))

    def record_decision(self, claim_id, approval, workflow_status):
        record = self.records[claim_id]
        if record["workflow_status"] != "AWAITING_HUMAN_REVIEW":
            return False
        record["workflow_status"] = workflow_status
        record["state"] |= {"human_approval": approval, "workflow_status": workflow_status}
        return True

    def get(self, claim_id):
        return self.records.get(claim_id)


@pytest.fixture
def repository(tmp_path: Path, monkeypatch) -> FakeRepository:
    repository = FakeRepository()
    api.app.dependency_overrides[get_repository] = lambda: repository
    monkeypatch.setattr(claims, "UPLOAD_ROOT", tmp_path)
    yield repository
    api.app.dependency_overrides.clear()


@pytest.fixture
def client(repository) -> TestClient:
    return TestClient(api.app)


def add_claim(repository: FakeRepository, state: dict) -> UUID:
    claim_id = UUID("11111111-1111-1111-1111-111111111111")
    repository.create(claim_id, state)
    return claim_id


def test_start_claim_runs_workflow_and_persists_result(client, repository, tmp_path) -> None:
    final_state = REVIEW_STATE | {"documents": ["x"]}
    with patch("app.services.claims.workflow_steps", return_value=iter([final_state])) as run_workflow:
        response = client.post(
            "/claims",
            data={"customer_id": "CUS-M001", "policy_no": "MOTOR-001"},
            files=[("files", ("../estimate.pdf", b"%PDF-1.4 test", "application/pdf"))],
        )

    assert response.status_code == 202
    claim_id = UUID(response.json()["claim_id"])
    customer_id, policy_no, documents = run_workflow.call_args.args
    assert (customer_id, policy_no) == ("CUS-M001", "MOTOR-001")
    assert documents == [str(tmp_path / str(claim_id) / "estimate.pdf")]
    assert Path(documents[0]).read_bytes() == b"%PDF-1.4 test"
    assert repository.records[claim_id]["workflow_status"] == "AWAITING_HUMAN_REVIEW"


def test_workflow_exception_is_persisted_as_error(client, repository) -> None:
    with patch("app.services.claims.workflow_steps", side_effect=RuntimeError("boom")):
        response = client.post(
            "/claims",
            data={"customer_id": "CUS-M001", "policy_no": "MOTOR-001"},
            files=[("files", ("a.pdf", b"x", "application/pdf"))],
        )

    claim_id = UUID(response.json()["claim_id"])
    assert repository.records[claim_id]["workflow_status"] == "ERROR"


def test_get_claim_returns_state(client, repository) -> None:
    claim_id = add_claim(repository, REVIEW_STATE)

    body = client.get(f"/claims/{claim_id}").json()

    assert body["workflow_status"] == "AWAITING_HUMAN_REVIEW"
    assert body["state"]["fraud_detection"]["status"] == "CLEAR"


def test_unknown_claim_returns_404(client) -> None:
    assert client.get("/claims/22222222-2222-2222-2222-222222222222").status_code == 404


def test_review_exposes_agent6_summary(client, repository) -> None:
    claim_id = add_claim(repository, REVIEW_STATE)

    body = client.get(f"/claims/{claim_id}/review").json()

    assert body["review"]["customer"]["full_name"] == "Test User"
    assert body["review"]["evaluation"]["recommended_payable_amount"] == 45000.0
    assert body["human_approval"] is None


def test_review_not_available_while_running(client, repository) -> None:
    claim_id = add_claim(repository, REVIEW_STATE | {"workflow_status": "RUNNING"})

    assert client.get(f"/claims/{claim_id}/review").status_code == 409


@pytest.mark.parametrize(
    ("payload", "workflow_status"),
    [
        ({"decision": "APPROVED", "approved_amount": 45000, "reviewer": "Priya"}, "COMPLETED"),
        ({"decision": "REJECTED", "reviewer": "Priya", "comments": "Excluded damage"}, "COMPLETED"),
        ({"decision": "REQUEST_MORE_INFORMATION", "reviewer": "Priya", "comments": "Need FIR"},
         "MORE_INFORMATION_REQUESTED"),
    ],
)
def test_decision_is_recorded(client, repository, payload, workflow_status) -> None:
    claim_id = add_claim(repository, REVIEW_STATE)

    response = client.post(f"/claims/{claim_id}/decision", json=payload)

    assert response.status_code == 200
    assert response.json()["workflow_status"] == workflow_status
    stored = repository.records[claim_id]["state"]["human_approval"]
    assert stored["decision"] == payload["decision"]
    assert stored["reviewer"] == "Priya"


def test_invalid_decision_returns_422(client, repository) -> None:
    claim_id = add_claim(repository, REVIEW_STATE)

    response = client.post(f"/claims/{claim_id}/decision",
                           json={"decision": "APPROVED", "approved_amount": 99999, "reviewer": "Priya"})

    assert response.status_code == 422
    assert "exceeds the evaluated payable amount" in response.json()["detail"]
    assert repository.records[claim_id]["workflow_status"] == "AWAITING_HUMAN_REVIEW"


def test_second_decision_is_rejected(client, repository) -> None:
    claim_id = add_claim(repository, REVIEW_STATE)
    payload = {"decision": "REJECTED", "reviewer": "Priya", "comments": "Excluded"}

    assert client.post(f"/claims/{claim_id}/decision", json=payload).status_code == 200
    assert client.post(f"/claims/{claim_id}/decision", json=payload).status_code == 409


def test_decision_not_allowed_after_ingestion_failure(client, repository) -> None:
    claim_id = add_claim(repository, REVIEW_STATE | {"workflow_status": "INGESTION_FAILED"})

    response = client.post(f"/claims/{claim_id}/decision",
                           json={"decision": "REJECTED", "reviewer": "Priya", "comments": "x"})

    assert response.status_code == 409
