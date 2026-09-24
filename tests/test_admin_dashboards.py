"""Admin dashboard API: access control and the Prometheus / LangSmith / Ragas summaries."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

import app.main as api
from app.api.auth import current_user
from app.observability import dashboards, metrics
from tests.conftest import ADMIN, POLICYHOLDER


@pytest.fixture
def admin_client():
    api.app.dependency_overrides[current_user] = lambda: ADMIN
    yield TestClient(api.app)
    api.app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def empty_langsmith_cache():
    dashboards._cache.update(data=None, fetched=0.0)
    yield
    dashboards._cache.update(data=None, fetched=0.0)


# ------------------------------------------------------------------
# Access control
# ------------------------------------------------------------------

@pytest.mark.parametrize("path", ["/admin/dashboards/prometheus", "/admin/dashboards/langsmith",
                                  "/admin/dashboards/ragas"])
def test_only_admins_can_view_dashboards(path) -> None:
    client = TestClient(api.app)
    with patch("app.api.auth.get_jwt_secret", return_value="x" * 40):
        assert client.get(path).status_code == 401

    api.app.dependency_overrides[current_user] = lambda: POLICYHOLDER
    try:
        assert client.get(path).status_code == 403
    finally:
        api.app.dependency_overrides.clear()


# ------------------------------------------------------------------
# Prometheus
# ------------------------------------------------------------------

def test_prometheus_dashboard_reflects_recorded_metrics(admin_client) -> None:
    before = admin_client.get("/admin/dashboards/prometheus").json()
    metrics.claim_started()
    metrics.agent_finished("agent_3_policy_verification", "success", 1.5)
    metrics.agent_finished("agent_3_policy_verification", "failed", 2.5)
    metrics.ml_screening("CLEAR", 0.2, missing_features=False)

    after = admin_client.get("/admin/dashboards/prometheus").json()

    assert after["workflow"]["processed"] == before["workflow"]["processed"] + 1
    agent = next(a for a in after["agents"] if a["agent"] == "agent_3_policy_verification")
    old = next(a for a in before["agents"] if a["agent"] == "agent_3_policy_verification")
    assert agent["executions"] == old["executions"] + 2
    assert agent["failures"] == old["failures"] + 1
    assert after["ml"]["predictions"]["CLEAR"] == before["ml"]["predictions"].get("CLEAR", 0) + 1
    assert "not production accuracy" in after["ml"]["offline_evaluation"]["note"]


def test_histogram_p95_matches_prometheus_interpolation() -> None:
    samples = [("t_bucket", {"le": "1.0"}, 50.0), ("t_bucket", {"le": "2.0"}, 90.0),
               ("t_bucket", {"le": "4.0"}, 100.0), ("t_bucket", {"le": "+Inf"}, 100.0),
               ("t_count", {}, 100.0), ("t_sum", {}, 150.0)]

    summary = dashboards._histogram(samples, "t")

    assert summary == {"count": 100, "avg": 1.5, "p95": 3.0}  # 95th of 100 falls halfway into (2, 4]
    assert dashboards._histogram([], "t") == {"count": 0, "avg": None, "p95": None}


def test_prometheus_dashboard_disabled(admin_client, monkeypatch) -> None:
    monkeypatch.setenv("PROMETHEUS_ENABLED", "false")

    assert admin_client.get("/admin/dashboards/prometheus").status_code == 404


# ------------------------------------------------------------------
# LangSmith
# ------------------------------------------------------------------

NOW = datetime(2026, 9, 24, 10, 0, tzinfo=timezone.utc)


def run(name: str, seconds: float, status: str = "success", **extra):
    return SimpleNamespace(id=extra.pop("id", "3a710a5f-74b9-4c94-ab8d-570b2d1588ac"), name=name,
                           start_time=NOW, end_time=NOW + timedelta(seconds=seconds), status=status,
                           error=None if status == "success" else "boom", **extra)


def fake_runs() -> dict:
    return {
        "claims": [run("claim_workflow", 36.0, outputs={"workflow_status": "AWAITING_HUMAN_REVIEW"},
                       feedback_stats={"ragas_faithfulness": {"avg": 0.2, "n": 1}})],
        "agents": [run("agent_3_policy_verification", 20.0), run("agent_3_policy_verification", 10.0, "error"),
                   run("agent_1_ingestion", 4.0)],
        "llm": [run("llm_CoverageAssessment", 1.4, prompt_tokens=None, completion_tokens=None, total_tokens=None,
                    extra={"metadata": {"ls_model_name": "openai/gpt-oss-120b",
                                        "usage_metadata": {"input_tokens": 1312, "output_tokens": 410,
                                                           "total_tokens": 1722}}})],
    }


def test_langsmith_summary() -> None:
    data = dashboards.summarize_langsmith(fake_runs(), "claimguard", "https://smith.example/p/1")

    assert data["claims"]["traces"] == 1
    assert data["claims"]["recent"][0]["workflow_status"] == "AWAITING_HUMAN_REVIEW"
    assert data["claims"]["recent"][0]["ragas"] == {"ragas_faithfulness": 0.2}
    agent_3 = next(a for a in data["agents"] if a["agent"] == "agent_3_policy_verification")
    assert agent_3["runs"] == 2 and agent_3["errors"] == 1 and agent_3["latency"]["avg"] == 15.0
    assert data["llm"]["tokens"] == {"input": 1312, "output": 410, "total": 1722}
    assert data["llm"]["models"] == {"openai/gpt-oss-120b": 1}


def test_langsmith_not_configured(admin_client) -> None:
    body = admin_client.get("/admin/dashboards/langsmith").json()  # tests run with tracing off

    assert body["enabled"] is False


def langsmith_client() -> MagicMock:
    client = MagicMock()
    client.read_project.return_value = SimpleNamespace(id="project-1", url="https://smith.example/p/1")
    return client


def test_langsmith_data_is_cached(monkeypatch) -> None:
    monkeypatch.setattr(dashboards.tracing, "get_client", langsmith_client)
    fetch = MagicMock(return_value=fake_runs())
    monkeypatch.setattr(dashboards, "_fetch_langsmith_runs", fetch)

    first = dashboards.langsmith_overview(now=1000.0)
    second = dashboards.langsmith_overview(now=1000.0 + dashboards.LANGSMITH_CACHE_SECONDS - 1)
    dashboards.langsmith_overview(now=1000.0 + dashboards.LANGSMITH_CACHE_SECONDS + 1)

    assert first is second
    assert fetch.call_count == 2
    assert first["project_url"] == "https://smith.example/p/1"


def test_langsmith_failure_returns_last_good_data(monkeypatch) -> None:
    monkeypatch.setattr(dashboards.tracing, "get_client", langsmith_client)
    monkeypatch.setattr(dashboards, "_fetch_langsmith_runs", MagicMock(return_value=fake_runs()))
    dashboards.langsmith_overview(now=0.0)
    monkeypatch.setattr(dashboards, "_fetch_langsmith_runs", MagicMock(side_effect=RuntimeError("429")))

    stale = dashboards.langsmith_overview(now=10_000.0)

    assert stale["stale"] is True and "RuntimeError" in stale["warning"]
    assert stale["claims"]["traces"] == 1


def test_langsmith_failure_without_cache(monkeypatch) -> None:
    monkeypatch.setattr(dashboards.tracing, "get_client", langsmith_client)
    monkeypatch.setattr(dashboards, "_fetch_langsmith_runs", MagicMock(side_effect=ConnectionError("down")))

    assert dashboards.langsmith_overview(now=0.0) == {"enabled": True, "error": "LangSmith request failed: ConnectionError"}


# ------------------------------------------------------------------
# Ragas
# ------------------------------------------------------------------

def report(evaluated_at: str, faithfulness: float) -> dict:
    return {
        "evaluated_at": evaluated_at, "samples": 1,
        "summary": {"faithfulness": {"mean": faithfulness, "scored": 1, "skipped": 0, "errors": 0},
                    "context_recall": {"mean": None, "scored": 0, "skipped": 1, "errors": 0}},
        "results": [{"sample_id": "claim-1", "claim_id": "c1", "policy_no": "HEALTH-004", "has_reference": False,
                     "metrics": {"faithfulness": {"score": faithfulness}, "context_recall": {"skipped": "no reference"}}}],
    }


def test_ragas_without_results(tmp_path: Path) -> None:
    data = dashboards.ragas_overview(tmp_path / "missing")

    assert data["available"] is False
    assert "run_ragas" in data["how_to_run"]


def test_ragas_latest_and_history(tmp_path: Path) -> None:
    (tmp_path / "ragas_20260923T100000.json").write_text(json.dumps(report("2026-09-23T10:00:00+00:00", 0.23)))
    (tmp_path / "ragas_20260924T100000.json").write_text(json.dumps(report("2026-09-24T10:00:00+00:00", 0.40)))
    (tmp_path / "ragas_20260922T100000.json").write_text("{not json")

    data = dashboards.ragas_overview(tmp_path)

    assert data["latest"]["evaluated_at"] == "2026-09-24T10:00:00+00:00"
    assert data["latest"]["summary"]["faithfulness"]["mean"] == 0.40
    assert [run["means"]["faithfulness"] for run in data["history"]] == [0.40, 0.23]  # unreadable file skipped


def test_ragas_endpoint(admin_client, tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "ragas_20260924T100000.json").write_text(json.dumps(report("2026-09-24T10:00:00+00:00", 0.4)))
    monkeypatch.setattr(dashboards, "RAGAS_RESULTS_DIR", tmp_path)

    body = admin_client.get("/admin/dashboards/ragas").json()

    assert body["available"] is True and body["latest"]["samples"] == 1
