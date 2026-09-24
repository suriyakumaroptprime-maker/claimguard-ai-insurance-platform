from unittest.mock import MagicMock

from fastapi.testclient import TestClient

import app.main as api
from app.api.public import INSURANCE_TYPES_SQL, TOTAL_CUSTOMERS_SQL, OverviewRepository, get_overview_repository

OVERVIEW = {
    "total_customers": 20,
    "insurance_types": [
        {"code": "HEALTH", "name": "Health Insurance", "description": "Hospitalisation", "policy_count": 5,
         "customer_count": 5},
        {"code": "MOTOR", "name": "Motor Insurance", "description": "Cars", "policy_count": 5,
         "customer_count": 5},
    ],
}


class FakeOverview:
    def overview(self):
        return OVERVIEW


def test_overview_is_public() -> None:
    api.app.dependency_overrides[get_overview_repository] = FakeOverview
    try:
        response = TestClient(api.app).get("/public/overview")  # no session cookie
    finally:
        api.app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == OVERVIEW


def test_repository_returns_counts_only(monkeypatch) -> None:
    connection = MagicMock()
    connection.__enter__.return_value = connection
    connection.execute.side_effect = lambda sql: MagicMock(
        fetchone=lambda: {"total": 20}, fetchall=lambda: OVERVIEW["insurance_types"]
    )
    monkeypatch.setattr("app.api.public.get_connection", lambda: connection)

    assert OverviewRepository().overview() == OVERVIEW
    executed = [call.args[0] for call in connection.execute.call_args_list]
    assert executed == [TOTAL_CUSTOMERS_SQL, INSURANCE_TYPES_SQL]
    for sql in executed:  # aggregates only: no personal columns are selected
        assert "email" not in sql and "full_name" not in sql and "phone" not in sql
