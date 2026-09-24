"""FastAPI backend for ClaimGuard claim processing.

Run from the project root:
    uv run uvicorn app.main:app --reload
"""

import logging
import os
import time
from contextlib import asynccontextmanager
from typing import Annotated, Any
from uuid import UUID

from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.services.database import ENV_FILE
from app.agents.human_approval import InvalidDecisionError, validate_decision
from app.ml.prediction import load_model, model_info
from app.agents.human_review_summary import build_review_summary
from app.api.admin import router as admin_router
from app.api.auth import router as auth_router
from app.services.claims import start_claim_processing
from app.observability import metrics, tracing
from app.observability.agents import AGENT_LABELS
from app.api.portal import router as portal_router
from app.api.public import router as public_router
from app.services.repository import Repository, WorkflowRepository

load_dotenv(ENV_FILE)
logger = logging.getLogger(__name__)

REVIEWABLE_STATUSES = {"AWAITING_HUMAN_REVIEW", "MORE_INFORMATION_REQUESTED", "COMPLETED"}


class DecisionRequest(BaseModel):
    decision: str
    approved_amount: float | None = None
    reviewer: str
    comments: str = ""


@asynccontextmanager
async def lifespan(app: FastAPI):
    WorkflowRepository().create_schema()
    load_offline_model_evaluation()
    yield
    tracing.flush()


def load_offline_model_evaluation() -> None:
    try:
        estimator = model_info(load_model())["estimator"]
    except Exception:  # the model is optional for startup; Agent 4 reports its own errors
        logger.warning("Model not loaded; offline ML evaluation metrics unavailable", exc_info=True)
        return
    metrics.load_offline_evaluation(estimator)


app = FastAPI(title="ClaimGuard", lifespan=lifespan)

# The Next.js frontend calls this API from the browser with the session cookie.
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("FRONTEND_ORIGINS", "http://localhost:3000").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(auth_router)
app.include_router(portal_router)
app.include_router(public_router)
app.include_router(admin_router)


@app.middleware("http")
async def record_http_metrics(request: Request, call_next):
    started = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        # Route templates (e.g. /claims/{claim_id}) keep label cardinality bounded.
        route = getattr(request.scope.get("route"), "path", "unmatched")
        metrics.observe_http(request.method, route, status, time.perf_counter() - started)


@app.get("/metrics", include_in_schema=False)
def prometheus_metrics() -> Response:
    if not metrics.enabled():
        raise HTTPException(status_code=404, detail="Metrics are disabled.")
    body, content_type = metrics.render_latest()
    return Response(content=body, media_type=content_type)


def load_claim(claim_id: UUID, repository: WorkflowRepository) -> dict[str, Any]:
    record = repository.get(claim_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Claim not found.")
    return record


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/claims", status_code=202)
def start_claim(
    background_tasks: BackgroundTasks,
    repository: Repository,
    customer_id: Annotated[str, Form()],
    policy_no: Annotated[str, Form()],
    files: Annotated[list[UploadFile], File()],
) -> dict[str, Any]:
    claim_id = start_claim_processing(customer_id, policy_no, files, repository, background_tasks)
    return {"claim_id": str(claim_id), "workflow_status": "RUNNING"}


@app.get("/claims/{claim_id}")
def get_claim(claim_id: UUID, repository: Repository) -> dict[str, Any]:
    record = load_claim(claim_id, repository)
    return {
        "claim_id": str(record["claim_id"]),
        "workflow_status": record["workflow_status"],
        "state": record["state"],
        "created_at": record["created_at"],
        "updated_at": record["updated_at"],
    }


@app.get("/claims/{claim_id}/review")
def get_review(claim_id: UUID, repository: Repository) -> dict[str, Any]:
    record = load_claim(claim_id, repository)
    if record["workflow_status"] not in REVIEWABLE_STATUSES:
        raise HTTPException(
            status_code=409, detail=f"Claim is not ready for review ({record['workflow_status']})."
        )
    return {
        "claim_id": str(record["claim_id"]),
        "workflow_status": record["workflow_status"],
        "review": build_review_summary(record["state"]),
        "human_approval": record["state"].get("human_approval"),
    }


@app.post("/claims/{claim_id}/decision")
def submit_decision(claim_id: UUID, request: DecisionRequest, repository: Repository) -> dict[str, Any]:
    record = load_claim(claim_id, repository)
    if record["workflow_status"] != "AWAITING_HUMAN_REVIEW":
        raise HTTPException(
            status_code=409, detail=f"Claim is not awaiting human review ({record['workflow_status']})."
        )

    recommended = (record["state"].get("claim_evaluation") or {}).get("recommended_payable_amount")
    agent = AGENT_LABELS["human_approval"]
    started = time.perf_counter()
    # Agent 6 joins the claim's LangSmith thread; the reviewer's name and comments are not recorded.
    with tracing.observe(
        agent,
        inputs={"claim_id": str(claim_id), "recommended_payable_amount": recommended},
        metadata={"agent_name": agent, "claim_id": str(claim_id), "thread_id": str(claim_id),
                  "policy_no": record["policy_no"]},
    ) as span:
        try:
            approval = validate_decision(
                request.decision, request.approved_amount, request.reviewer, request.comments, recommended
            )
        except InvalidDecisionError as error:
            metrics.agent_finished(agent, "invalid_input", time.perf_counter() - started)
            span.update(metadata={"agent_status": "invalid_input"})
            raise HTTPException(status_code=422, detail=str(error)) from error

        workflow_status = (
            "MORE_INFORMATION_REQUESTED" if approval["decision"] == "REQUEST_MORE_INFORMATION" else "COMPLETED"
        )
        if not repository.record_decision(claim_id, approval, workflow_status):
            raise HTTPException(status_code=409, detail="Claim is no longer awaiting human review.")
        span.update(outputs={
            "decision": approval["decision"],
            "approved_amount": approval["approved_amount"],
            "recommended_payable_amount": recommended,
            "workflow_status": workflow_status,
        })

    metrics.agent_finished(agent, "success", time.perf_counter() - started)
    metrics.human_decision(approval["decision"])
    return {"claim_id": str(claim_id), "workflow_status": workflow_status, "human_approval": approval}
