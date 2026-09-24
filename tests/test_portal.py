from unittest.mock import patch
from uuid import UUID

from fastapi.testclient import TestClient

import app.main as api
from app.api import auth
from app.api.auth import current_user
from tests.conftest import ADMIN


def submit(client: TestClient, policy_no: str = "MOTOR-001", filename: str = "estimate.pdf"):
    return client.post("/me/claims", data={"policy_no": policy_no},
                       files=[("files", (filename, b"%PDF-1.4", "application/pdf"))])


def test_profile_returns_customer_and_policies(portal_client) -> None:
    body = portal_client.get("/me/profile").json()

    assert body["customer"]["full_name"] == "Rohit Sharma"
    assert body["policies"][0]["policy_no"] == "MOTOR-001"
    assert body["policies"][0]["policy_start_date"] == "2026-01-01"


def test_staff_cannot_use_policyholder_endpoints(portal_client) -> None:
    api.app.dependency_overrides[current_user] = lambda: ADMIN

    assert portal_client.get("/me/profile").status_code == 403
    assert portal_client.get("/me/claims").status_code == 403


def test_endpoints_require_login(portal_repository) -> None:
    api.app.dependency_overrides.pop(current_user)
    with patch.object(auth, "get_jwt_secret", return_value="x" * 40):
        client = TestClient(api.app)
        assert client.get("/me/profile").status_code == 401


def test_submit_claim_uses_session_customer(portal_client, portal_repository) -> None:
    final = {"customer_id": "CUS-M001", "workflow_status": "AWAITING_HUMAN_REVIEW", "ingestion_status": "SUCCESS"}
    with patch("app.services.claims.workflow_steps", return_value=iter([final])) as steps:
        response = submit(portal_client)

    assert response.status_code == 202
    customer_id, policy_no, _ = steps.call_args.args
    assert (customer_id, policy_no) == ("CUS-M001", "MOTOR-001")
    claim_id = UUID(response.json()["claim_id"])
    assert portal_repository.records[claim_id]["workflow_status"] == "AWAITING_HUMAN_REVIEW"


def test_submit_claim_rejects_policy_not_owned(portal_client) -> None:
    response = submit(portal_client, policy_no="HOME-001")

    assert response.status_code == 400
    assert response.json()["detail"] == "This policy is not linked to your account."


def test_submit_claim_rejects_unsupported_file(portal_client) -> None:
    response = submit(portal_client, filename="notes.docx")

    assert response.status_code == 400
    assert "not supported" in response.json()["detail"]


def test_list_claims_only_returns_own(portal_client, portal_repository) -> None:
    portal_repository.add(UUID(int=1), "CUS-M001", {"workflow_status": "RUNNING"})
    portal_repository.add(UUID(int=2), "CUS-H001", {"workflow_status": "RUNNING"})

    claims_list = portal_client.get("/me/claims").json()

    assert [c["claim_id"] for c in claims_list] == [str(UUID(int=1))]


def test_claim_progress_hides_other_customers_claims(portal_client, portal_repository) -> None:
    portal_repository.add(UUID(int=2), "CUS-H001", {"workflow_status": "RUNNING"})

    assert portal_client.get(f"/me/claims/{UUID(int=2)}").status_code == 404


def test_claim_progress_has_six_agents_without_results(portal_client, portal_repository) -> None:
    state = {"workflow_status": "AWAITING_HUMAN_REVIEW", "ingestion_status": "SUCCESS",
             "extracted_documents": [], "policy_verification": {"status": "COVERED"},
             "fraud_detection": {"status": "INVESTIGATION_REQUIRED", "probability": 0.9}}
    portal_repository.add(UUID(int=1), "CUS-M001", state)

    body = portal_client.get(f"/me/claims/{UUID(int=1)}").json()

    assert [a["key"] for a in body["agents"]] == [
        "ingestion", "document_understanding", "policy_verification",
        "fraud_detection", "claim_evaluation", "human_approval",
    ]
    assert "INVESTIGATION_REQUIRED" not in str(body)
    assert "state" not in body
