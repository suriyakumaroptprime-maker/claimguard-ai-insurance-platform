"""Shared test fixtures: isolation from live services, and the policyholder portal fakes."""

from datetime import date, datetime, timezone
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

import app.main as api
from app.services import claims
from app.api.auth import CurrentUser, current_user
from app.api.portal import get_customer_repository
from app.observability import tracing
from app.services.repository import get_repository



@pytest.fixture(autouse=True)
def no_live_tracing(monkeypatch):
    """Tests never send traces to the real LangSmith project configured in .env.

    Tests that check tracing install their own recording client over this.
    """
    monkeypatch.setenv("LANGSMITH_TRACING", "false")
    monkeypatch.setattr(tracing, "get_client", lambda: None)


NOW = datetime(2026, 9, 23, tzinfo=timezone.utc)
POLICYHOLDER = CurrentUser(username="rohit.sharma@example.com", role="policyholder",
                           full_name="Rohit Sharma", customer_id="CUS-M001")
ADMIN = CurrentUser(username="AD-901-CLAIMGUARD", role="admin", full_name="Admin", customer_id=None)
PROFILE = {
    "customer": {"customer_id": "CUS-M001", "full_name": "Rohit Sharma", "email": "rohit.sharma@example.com",
                 "phone": "9000000000", "city": "Chennai", "state": "Tamil Nadu"},
    "policies": [{"policy_no": "MOTOR-001", "policy_name": "Motor Secure Comprehensive",
                  "insurance_type_code": "MOTOR", "sum_insured": "₹8 lakh", "premium": "₹14,500",
                  "coverage_summary": "Own damage", "policy_status": "ACTIVE",
                  "policy_start_date": date(2026, 1, 1), "policy_end_date": date(2026, 12, 31)}],
}


class FakeCustomers:
    def profile(self, customer_id):
        return PROFILE if customer_id == "CUS-M001" else None


class FakeRepository:
    def __init__(self) -> None:
        self.records: dict[UUID, dict] = {}

    def add(self, claim_id: UUID, customer_id: str, state: dict) -> None:
        self.records[claim_id] = {"claim_id": claim_id, "customer_id": customer_id, "policy_no": "MOTOR-001",
                                  "workflow_status": state["workflow_status"], "state": state,
                                  "created_at": NOW, "updated_at": NOW}

    def create(self, claim_id, state):
        self.add(claim_id, state["customer_id"], dict(state))

    def save_state(self, claim_id, state):
        self.records[claim_id].update(workflow_status=state["workflow_status"], state=dict(state))

    def get(self, claim_id):
        return self.records.get(claim_id)

    def list_for_customer(self, customer_id, limit=20):
        return [r for r in self.records.values() if r["customer_id"] == customer_id][:limit]


@pytest.fixture
def portal_repository(tmp_path: Path, monkeypatch) -> FakeRepository:
    repository = FakeRepository()
    api.app.dependency_overrides[get_repository] = lambda: repository
    api.app.dependency_overrides[get_customer_repository] = FakeCustomers
    api.app.dependency_overrides[current_user] = lambda: POLICYHOLDER
    monkeypatch.setattr(claims, "UPLOAD_ROOT", tmp_path)
    yield repository
    api.app.dependency_overrides.clear()


@pytest.fixture
def portal_client(portal_repository) -> TestClient:
    return TestClient(api.app)
