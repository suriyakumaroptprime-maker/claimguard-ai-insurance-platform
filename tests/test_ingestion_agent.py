from typing import Any
from unittest.mock import MagicMock

import psycopg
import pytest

from app.services.database import DatabaseConfigError
from app.agents.ingestion import (
    CUSTOMER_QUERY,
    OWNERSHIP_QUERY,
    POLICY_QUERY,
    ingestion_agent,
)

CUSTOMER = {"customer_id": "CUS-H001", "full_name": "Test User", "email": "t@example.com"}
POLICY = {"policy_no": "HOME-001", "insurance_type_code": "HOME", "status": "ACTIVE"}
OWNERSHIP = {"policy_start_date": "2026-01-01", "policy_end_date": "2026-12-31", "policy_status": "ACTIVE"}

OUTPUT_KEYS = {"customer", "policy", "ingestion_status", "errors"}


def make_connect(results: dict[str, Any]) -> tuple[MagicMock, MagicMock]:
    """Build a mocked connect() whose cursor returns rows keyed by query."""
    cursor = MagicMock()
    cursor.__enter__.return_value = cursor
    cursor.execute.side_effect = lambda query, params: setattr(
        cursor, "_last_query", query
    )
    cursor.fetchone.side_effect = lambda: results.get(cursor._last_query)

    connection = MagicMock()
    connection.__enter__.return_value = connection
    connection.cursor.return_value = cursor

    return MagicMock(return_value=connection), cursor


def run(results: dict[str, Any], customer_id: Any = "CUS-H001", policy_no: Any = "HOME-001"):
    connect, cursor = make_connect(results)
    state = {"customer_id": customer_id, "policy_no": policy_no}
    return ingestion_agent(state, connect=connect), connect, cursor


def test_success_returns_customer_and_policy() -> None:
    result, _, cursor = run(
        {CUSTOMER_QUERY: CUSTOMER, POLICY_QUERY: POLICY, OWNERSHIP_QUERY: OWNERSHIP}
    )

    assert set(result) == OUTPUT_KEYS
    assert result["ingestion_status"] == "SUCCESS"
    assert result["errors"] == []
    assert result["customer"] == CUSTOMER
    assert result["policy"] == {**POLICY, **OWNERSHIP}
    cursor.execute.assert_any_call(OWNERSHIP_QUERY, ("CUS-H001", "HOME-001"))


def test_uses_parameterized_queries_with_stripped_input() -> None:
    _, _, cursor = run(
        {CUSTOMER_QUERY: CUSTOMER, POLICY_QUERY: POLICY, OWNERSHIP_QUERY: OWNERSHIP},
        customer_id="  CUS-H001 ",
        policy_no=" HOME-001",
    )

    cursor.execute.assert_any_call(CUSTOMER_QUERY, ("CUS-H001",))
    cursor.execute.assert_any_call(POLICY_QUERY, ("HOME-001",))
    for call in cursor.execute.call_args_list:
        assert "CUS-H001" not in call.args[0]


def test_missing_customer() -> None:
    result, _, _ = run({POLICY_QUERY: POLICY})

    assert result["ingestion_status"] == "FAILED"
    assert result["errors"] == ["Customer 'CUS-H001' not found."]
    assert result["customer"] is None and result["policy"] is None


def test_missing_policy() -> None:
    result, _, _ = run({CUSTOMER_QUERY: CUSTOMER})

    assert result["ingestion_status"] == "FAILED"
    assert result["errors"] == ["Policy 'HOME-001' not found."]


def test_missing_customer_and_policy_reports_both() -> None:
    result, _, cursor = run({})

    assert result["errors"] == [
        "Customer 'CUS-H001' not found.",
        "Policy 'HOME-001' not found.",
    ]
    assert cursor.execute.call_count == 2  # ownership not checked


def test_ownership_mismatch() -> None:
    result, _, _ = run(
        {CUSTOMER_QUERY: CUSTOMER, POLICY_QUERY: POLICY},
        policy_no="HOME-001",
    )

    assert result["ingestion_status"] == "FAILED"
    assert result["errors"] == ["Policy 'HOME-001' does not belong to customer 'CUS-H001'."]
    assert result["customer"] is None and result["policy"] is None


@pytest.mark.parametrize(
    ("customer_id", "policy_no", "expected_error"),
    [
        (None, "HOME-001", "customer_id must be a non-empty string."),
        ("CUS-H001", "", "policy_no must be a non-empty string."),
        ("   ", "HOME-001", "customer_id must be a non-empty string."),
        (123, "HOME-001", "customer_id must be a non-empty string."),
        ("C" * 31, "HOME-001", "customer_id must be at most 30 characters."),
    ],
)
def test_invalid_input_skips_database(customer_id: Any, policy_no: Any, expected_error: str) -> None:
    result, connect, _ = run({}, customer_id=customer_id, policy_no=policy_no)

    assert result["ingestion_status"] == "FAILED"
    assert expected_error in result["errors"]
    connect.assert_not_called()


def test_missing_state_keys() -> None:
    connect, _ = make_connect({})
    result = ingestion_agent({}, connect=connect)

    assert result["ingestion_status"] == "FAILED"
    assert len(result["errors"]) == 2
    connect.assert_not_called()


def test_database_error_is_not_leaked() -> None:
    connect = MagicMock(side_effect=psycopg.OperationalError("password=secret host=db"))
    result = ingestion_agent({"customer_id": "CUS-H001", "policy_no": "HOME-001"}, connect=connect)

    assert set(result) == OUTPUT_KEYS
    assert result["ingestion_status"] == "FAILED"
    assert result["errors"] == ["Database error while retrieving customer and policy."]
    assert "secret" not in str(result)


def test_query_error() -> None:
    connect, cursor = make_connect({})
    cursor.execute.side_effect = psycopg.errors.UndefinedTable("relation missing")
    result = ingestion_agent({"customer_id": "CUS-H001", "policy_no": "HOME-001"}, connect=connect)

    assert result["ingestion_status"] == "FAILED"
    assert result["errors"] == ["Database error while retrieving customer and policy."]


def test_missing_database_url() -> None:
    connect = MagicMock(side_effect=DatabaseConfigError("DATABASE_URL is not set in .env"))
    result = ingestion_agent({"customer_id": "CUS-H001", "policy_no": "HOME-001"}, connect=connect)

    assert result["ingestion_status"] == "FAILED"
    assert result["errors"] == ["Database is not configured."]
