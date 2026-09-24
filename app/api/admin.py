"""Admin-only API for the observability dashboards (Prometheus, LangSmith, Ragas)."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException

from app.api.auth import CurrentUser, current_user
from app.observability import dashboards


def current_admin(user: Annotated[CurrentUser, Depends(current_user)]) -> CurrentUser:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Only administrators can view the dashboards.")
    return user


router = APIRouter(prefix="/admin/dashboards", tags=["admin dashboards"], dependencies=[Depends(current_admin)])


@router.get("/prometheus")
def prometheus_dashboard() -> dict[str, Any]:
    if not dashboards.prometheus_enabled():
        raise HTTPException(status_code=404, detail="Prometheus metrics are disabled (PROMETHEUS_ENABLED=false).")
    return dashboards.prometheus_overview()


@router.get("/langsmith")
def langsmith_dashboard() -> dict[str, Any]:
    return dashboards.langsmith_overview()


@router.get("/ragas")
def ragas_dashboard() -> dict[str, Any]:
    return dashboards.ragas_overview()
