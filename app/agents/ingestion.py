"""Agent 1: Ingestion Agent.

Retrieves and validates customer + policy context from PostgreSQL and
verifies that the policy belongs to the customer. Read-only.
"""

import logging
from collections.abc import Callable
from typing import Any

import psycopg

from app.services.database import DatabaseConfigError, get_connection
from app.workflow.state import ClaimState

logger = logging.getLogger(__name__)

MAX_ID_LENGTH = 30  # customer_id / policy_no are VARCHAR(30)

CUSTOMER_QUERY = """
    SELECT customer_id, full_name, email, phone, city, state, created_at
    FROM customers
    WHERE customer_id = %s
"""

POLICY_QUERY = """
    SELECT policy_no, insurance_type_code, policy_name, sum_insured, premium,
           coverage_summary, status, created_at
    FROM policies
    WHERE policy_no = %s
"""

OWNERSHIP_QUERY = """
    SELECT policy_start_date, policy_end_date, policy_status
    FROM customer_policies
    WHERE customer_id = %s AND policy_no = %s
"""

Row = dict[str, Any]


def validate_input(customer_id: Any, policy_no: Any) -> list[str]:
    errors = []
    for field, value in (("customer_id", customer_id), ("policy_no", policy_no)):
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{field} must be a non-empty string.")
        elif len(value.strip()) > MAX_ID_LENGTH:
            errors.append(f"{field} must be at most {MAX_ID_LENGTH} characters.")
    return errors


def fetch_one(connection: psycopg.Connection, query: str, params: tuple[str, ...]) -> Row | None:
    with connection.cursor() as cursor:
        cursor.execute(query, params)
        return cursor.fetchone()


def load_context(
    connection: psycopg.Connection, customer_id: str, policy_no: str
) -> tuple[Row | None, Row | None, list[str]]:
    customer = fetch_one(connection, CUSTOMER_QUERY, (customer_id,))
    policy = fetch_one(connection, POLICY_QUERY, (policy_no,))

    errors = []
    if customer is None:
        errors.append(f"Customer '{customer_id}' not found.")
    if policy is None:
        errors.append(f"Policy '{policy_no}' not found.")
    if errors:
        return None, None, errors

    ownership = fetch_one(connection, OWNERSHIP_QUERY, (customer_id, policy_no))
    if ownership is None:
        return None, None, [f"Policy '{policy_no}' does not belong to customer '{customer_id}'."]

    return customer, {**policy, **ownership}, []


def failed(errors: list[str]) -> ClaimState:
    return {"customer": None, "policy": None, "ingestion_status": "FAILED", "errors": errors}


def ingestion_agent(
    state: ClaimState,
    connect: Callable[[], psycopg.Connection] = get_connection,
) -> ClaimState:
    """Return customer, policy, ingestion_status and errors for the shared state."""
    customer_id = state.get("customer_id")
    policy_no = state.get("policy_no")

    input_errors = validate_input(customer_id, policy_no)
    if input_errors:
        return failed(input_errors)

    try:
        with connect() as connection:
            customer, policy, errors = load_context(
                connection, customer_id.strip(), policy_no.strip()
            )
    except DatabaseConfigError:
        logger.exception("Ingestion failed: database is not configured")
        return failed(["Database is not configured."])
    except psycopg.Error:
        logger.exception("Ingestion failed: database error")
        return failed(["Database error while retrieving customer and policy."])

    if errors:
        return failed(errors)

    return {"customer": customer, "policy": policy, "ingestion_status": "SUCCESS", "errors": []}
