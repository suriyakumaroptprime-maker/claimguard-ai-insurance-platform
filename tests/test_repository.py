import json
from datetime import date
from unittest.mock import MagicMock
from uuid import uuid4

from app.services.repository import (
    INSERT_SQL,
    RECORD_DECISION_SQL,
    UPDATE_STATE_SQL,
    WorkflowRepository,
    to_json,
)

STATE = {"customer_id": "CUS-M001", "policy_no": "MOTOR-001", "workflow_status": "RUNNING",
         "policy": {"policy_start_date": date(2026, 1, 1)}}


def repository_with(rowcount: int = 1) -> tuple[WorkflowRepository, MagicMock]:
    connection = MagicMock()
    connection.__enter__.return_value = connection
    connection.execute.return_value.rowcount = rowcount
    return WorkflowRepository(connect=lambda: connection), connection


def test_state_dates_are_serialized() -> None:
    payload = to_json(STATE)

    assert json.loads(payload.dumps(payload.obj))["policy"]["policy_start_date"] == "2026-01-01"


def test_create_inserts_claim() -> None:
    repository, connection = repository_with()
    claim_id = uuid4()

    repository.create(claim_id, STATE)

    sql, params = connection.execute.call_args.args
    assert sql == INSERT_SQL
    assert params[:4] == (claim_id, "CUS-M001", "MOTOR-001", "RUNNING")


def test_save_state_updates_status_and_state() -> None:
    repository, connection = repository_with()
    claim_id = uuid4()

    repository.save_state(claim_id, STATE | {"workflow_status": "AWAITING_HUMAN_REVIEW"})

    sql, params = connection.execute.call_args.args
    assert sql == UPDATE_STATE_SQL
    assert params[0] == "AWAITING_HUMAN_REVIEW" and params[2] == claim_id


def test_record_decision_only_when_awaiting_review() -> None:
    approval = {"decision": "REJECTED", "approved_amount": None, "reviewer": "P", "comments": "c"}

    repository, connection = repository_with(rowcount=1)
    assert repository.record_decision(uuid4(), approval, "COMPLETED") is True
    assert connection.execute.call_args.args[0] == RECORD_DECISION_SQL
    assert "workflow_status = 'AWAITING_HUMAN_REVIEW'" in RECORD_DECISION_SQL

    repository, _ = repository_with(rowcount=0)
    assert repository.record_decision(uuid4(), approval, "COMPLETED") is False
