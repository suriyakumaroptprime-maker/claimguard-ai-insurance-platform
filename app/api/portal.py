"""Policyholder portal API: the signed-in customer's details, policies and claims."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile

from app.services.database import get_connection
from app.api.auth import CurrentUser, current_user
from app.services.claims import start_claim_processing
from app.workflow.progress import claim_progress
from app.services.report import build_claim_report
from app.services.repository import Repository, WorkflowRepository

CUSTOMER_SQL = """
    SELECT customer_id, full_name, email, phone, city, state
    FROM customers
    WHERE customer_id = %s
"""

POLICIES_SQL = """
    SELECT p.policy_no, p.policy_name, p.insurance_type_code, p.sum_insured, p.premium,
           p.coverage_summary, cp.policy_status, cp.policy_start_date, cp.policy_end_date
    FROM customer_policies cp
    JOIN policies p ON p.policy_no = cp.policy_no
    WHERE cp.customer_id = %s
    ORDER BY p.policy_no
"""


def current_policyholder(user: Annotated[CurrentUser, Depends(current_user)]) -> CurrentUser:
    if user.role != "policyholder" or not user.customer_id:
        raise HTTPException(status_code=403, detail="Only policyholders can use this page.")
    return user


Policyholder = Annotated[CurrentUser, Depends(current_policyholder)]


class CustomerRepository:
    def profile(self, customer_id: str) -> dict[str, Any] | None:
        with get_connection() as connection:
            customer = connection.execute(CUSTOMER_SQL, (customer_id,)).fetchone()
            if customer is None:
                return None
            policies = connection.execute(POLICIES_SQL, (customer_id,)).fetchall()
        return {"customer": customer, "policies": policies}


def get_customer_repository() -> CustomerRepository:
    return CustomerRepository()


Customers = Annotated[CustomerRepository, Depends(get_customer_repository)]

router = APIRouter(prefix="/me", tags=["policyholder portal"])


def claim_summary(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "claim_id": str(record["claim_id"]),
        "policy_no": record["policy_no"],
        "workflow_status": record["workflow_status"],
        "created_at": record["created_at"],
        "updated_at": record["updated_at"],
    }


@router.get("/profile")
def get_profile(user: Policyholder, customers: Customers) -> dict[str, Any]:
    profile = customers.profile(user.customer_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Customer record not found.")
    return profile


@router.get("/claims")
def list_claims(user: Policyholder, repository: Repository) -> list[dict[str, Any]]:
    return [claim_summary(record) for record in repository.list_for_customer(user.customer_id)]


@router.post("/claims", status_code=202)
def submit_claim(
    user: Policyholder,
    customers: Customers,
    repository: Repository,
    background_tasks: BackgroundTasks,
    policy_no: Annotated[str, Form()],
    files: Annotated[list[UploadFile], File()],
) -> dict[str, Any]:
    profile = customers.profile(user.customer_id) or {"policies": []}
    if policy_no not in {policy["policy_no"] for policy in profile["policies"]}:
        raise HTTPException(status_code=400, detail="This policy is not linked to your account.")

    claim_id = start_claim_processing(user.customer_id, policy_no, files, repository, background_tasks)
    return {"claim_id": str(claim_id), "workflow_status": "RUNNING"}


def load_own_claim(claim_id: UUID, user: CurrentUser, repository: WorkflowRepository) -> dict[str, Any]:
    record = repository.get(claim_id)
    if record is None or record["customer_id"] != user.customer_id:
        raise HTTPException(status_code=404, detail="Claim not found.")
    return record


@router.get("/claims/{claim_id}")
def get_claim_progress(claim_id: UUID, user: Policyholder, repository: Repository) -> dict[str, Any]:
    record = load_own_claim(claim_id, user, repository)
    return claim_summary(record) | {"agents": claim_progress(record["state"])}


@router.get("/claims/{claim_id}/report")
def get_claim_report(claim_id: UUID, user: Policyholder, repository: Repository) -> dict[str, Any]:
    record = load_own_claim(claim_id, user, repository)
    if record["workflow_status"] == "RUNNING":
        raise HTTPException(status_code=409, detail="The report is available once all agents have finished.")
    return claim_summary(record) | {"report": build_claim_report(record["state"])}
