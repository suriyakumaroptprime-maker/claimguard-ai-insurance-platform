"""Public (no login) website data: aggregate counts only, no personal data."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends

from app.services.database import get_connection

TOTAL_CUSTOMERS_SQL = "SELECT count(*) AS total FROM customers"

INSURANCE_TYPES_SQL = """
    SELECT it.insurance_type_code AS code, it.name, it.description,
           count(DISTINCT p.policy_no) AS policy_count,
           count(DISTINCT cp.customer_id) AS customer_count
    FROM insurance_types it
    LEFT JOIN policies p ON p.insurance_type_code = it.insurance_type_code
    LEFT JOIN customer_policies cp ON cp.policy_no = p.policy_no
    GROUP BY it.insurance_type_code, it.name, it.description
    ORDER BY it.insurance_type_code
"""


class OverviewRepository:
    def overview(self) -> dict[str, Any]:
        with get_connection() as connection:
            total = connection.execute(TOTAL_CUSTOMERS_SQL).fetchone()["total"]
            insurance_types = connection.execute(INSURANCE_TYPES_SQL).fetchall()
        return {"total_customers": total, "insurance_types": insurance_types}


def get_overview_repository() -> OverviewRepository:
    return OverviewRepository()


router = APIRouter(prefix="/public", tags=["public website"])


@router.get("/overview")
def get_overview(
    repository: Annotated[OverviewRepository, Depends(get_overview_repository)],
) -> dict[str, Any]:
    return repository.overview()
