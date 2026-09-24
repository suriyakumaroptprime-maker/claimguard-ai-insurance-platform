"""PostgreSQL persistence of workflow results, using the existing database layer."""

import json
from collections.abc import Callable
from typing import Annotated, Any
from uuid import UUID

import psycopg
from fastapi import Depends
from psycopg.types.json import Jsonb

from app.services.database import get_connection
from app.workflow.state import ClaimState, HumanApproval

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS claim_workflows (
    claim_id UUID PRIMARY KEY,
    customer_id VARCHAR(30) NOT NULL,
    policy_no VARCHAR(30) NOT NULL,
    workflow_status VARCHAR(40) NOT NULL,
    state JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
"""

INSERT_SQL = """
    INSERT INTO claim_workflows (claim_id, customer_id, policy_no, workflow_status, state)
    VALUES (%s, %s, %s, %s, %s)
"""

UPDATE_STATE_SQL = """
    UPDATE claim_workflows
    SET workflow_status = %s, state = %s, updated_at = NOW()
    WHERE claim_id = %s
"""

# Only a claim still awaiting review can receive a decision (guards double submits).
RECORD_DECISION_SQL = """
    UPDATE claim_workflows
    SET workflow_status = %s,
        state = state || %s,
        updated_at = NOW()
    WHERE claim_id = %s AND workflow_status = 'AWAITING_HUMAN_REVIEW'
"""

SELECT_SQL = """
    SELECT claim_id, customer_id, policy_no, workflow_status, state, created_at, updated_at
    FROM claim_workflows
    WHERE claim_id = %s
"""

LIST_FOR_CUSTOMER_SQL = """
    SELECT claim_id, policy_no, workflow_status, created_at, updated_at
    FROM claim_workflows
    WHERE customer_id = %s
    ORDER BY created_at DESC
    LIMIT %s
"""

Connect = Callable[[], psycopg.Connection]


def to_json(state: ClaimState | dict[str, Any]) -> Jsonb:
    # Dates, datetimes and Decimals from the database are stored as strings.
    return Jsonb(state, dumps=lambda value: json.dumps(value, default=str))


class WorkflowRepository:
    def __init__(self, connect: Connect = get_connection) -> None:
        self.connect = connect

    def create_schema(self) -> None:
        with self.connect() as connection:
            connection.execute(SCHEMA_SQL)

    def create(self, claim_id: UUID, state: ClaimState) -> None:
        with self.connect() as connection:
            connection.execute(
                INSERT_SQL,
                (claim_id, state["customer_id"], state["policy_no"], state["workflow_status"], to_json(state)),
            )

    def save_state(self, claim_id: UUID, state: ClaimState) -> None:
        with self.connect() as connection:
            connection.execute(UPDATE_STATE_SQL, (state["workflow_status"], to_json(state), claim_id))

    def record_decision(self, claim_id: UUID, approval: HumanApproval, workflow_status: str) -> bool:
        """Return False if the claim was not awaiting human review."""
        update = {"human_approval": approval, "workflow_status": workflow_status}
        with self.connect() as connection:
            cursor = connection.execute(RECORD_DECISION_SQL, (workflow_status, to_json(update), claim_id))
            return cursor.rowcount == 1

    def get(self, claim_id: UUID) -> dict[str, Any] | None:
        with self.connect() as connection:
            return connection.execute(SELECT_SQL, (claim_id,)).fetchone()

    def list_for_customer(self, customer_id: str, limit: int = 20) -> list[dict[str, Any]]:
        with self.connect() as connection:
            return connection.execute(LIST_FOR_CUSTOMER_SQL, (customer_id, limit)).fetchall()


def get_repository() -> WorkflowRepository:
    return WorkflowRepository()


Repository = Annotated[WorkflowRepository, Depends(get_repository)]
