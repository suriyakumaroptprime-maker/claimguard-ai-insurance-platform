"""Prometheus metrics tests."""

from unittest.mock import MagicMock, patch
from uuid import UUID

import numpy as np
import pytest
from fastapi.testclient import TestClient
from prometheus_client import REGISTRY

from app.ml.prediction import ModelError, predict_probability
import app.main as api
from app.services import claims
from app.observability import metrics
from app.observability.agents import record_ml_outcome
from app.workflow.claim_workflow import build_workflow, workflow_steps
from tests.test_observability_tracing import MemoryRepository
from tests.test_workflow import fake_nodes

STATE = {"customer_id": "CUS-M001", "policy_no": "MOTOR-001", "documents": ["a.pdf"], "workflow_status": "RUNNING"}


def value(name: str, **labels: str) -> float:
    return REGISTRY.get_sample_value(name, labels) or 0.0


def run_claim(**node_options) -> MemoryRepository:
    repository = MemoryRepository()
    workflow = build_workflow(fake_nodes(**node_options))
    with patch.object(claims, "workflow_steps", lambda c, p, d: workflow_steps(c, p, d, workflow=workflow)):
        claims.process_claim(UUID(int=7), dict(STATE), repository)
    return repository


def test_metrics_endpoint_exposes_prometheus_format() -> None:
    response = TestClient(api.app).get("/metrics")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    for name in ("claimguard_http_requests_total", "claimguard_claims_processed_total",
                 "claimguard_agent_duration_seconds", "claimguard_ml_predictions_total"):
        assert name in response.text


def test_http_metrics_use_route_templates() -> None:
    client = TestClient(api.app)
    before = value("claimguard_http_requests_total", method="GET", route="/claims/{claim_id}", status="404")

    with patch("app.services.repository.WorkflowRepository.get", return_value=None):
        client.get("/claims/44444444-4444-4444-4444-444444444444")

    after = value("claimguard_http_requests_total", method="GET", route="/claims/{claim_id}", status="404")
    assert after == before + 1


def test_completed_workflow_metrics() -> None:
    processed = value("claimguard_claims_processed_total")
    completed = value("claimguard_claims_completed_total")
    agent_runs = value("claimguard_agent_executions_total", agent="agent_5_claim_evaluation", status="success")

    run_claim()

    assert value("claimguard_claims_processed_total") == processed + 1
    assert value("claimguard_claims_completed_total") == completed + 1
    assert value("claimguard_agent_executions_total", agent="agent_5_claim_evaluation", status="success") == agent_runs + 1
    assert value("claimguard_workflow_duration_seconds_count", outcome="awaiting_human_review") >= 1


def test_stopped_workflow_metrics() -> None:
    stopped = value("claimguard_claims_stopped_total", reason="ingestion_failed")
    failed_agent = value("claimguard_agent_failures_total", agent="agent_1_ingestion", reason="failed")

    run_claim(ingestion="FAILED")

    assert value("claimguard_claims_stopped_total", reason="ingestion_failed") == stopped + 1
    assert value("claimguard_agent_failures_total", agent="agent_1_ingestion", reason="failed") == failed_agent + 1


def test_workflow_failure_metrics() -> None:
    failures = value("claimguard_workflow_failures_total")
    exceptions = value("claimguard_agent_failures_total", agent="agent_2_document_understanding", reason="exception")
    nodes = fake_nodes()
    nodes["document_understanding"] = MagicMock(side_effect=RuntimeError("boom"))

    repository = MemoryRepository()
    workflow = build_workflow(nodes)
    with patch.object(claims, "workflow_steps", lambda c, p, d: workflow_steps(c, p, d, workflow=workflow)):
        claims.process_claim(UUID(int=8), dict(STATE), repository)

    assert repository.saved[-1]["workflow_status"] == "ERROR"
    assert value("claimguard_workflow_failures_total") == failures + 1
    assert value("claimguard_agent_failures_total", agent="agent_2_document_understanding",
                 reason="exception") == exceptions + 1


@pytest.mark.parametrize(
    ("output", "counter", "labels"),
    [
        ({"fraud_detection": {"status": "CLEAR", "probability": 0.2}},
         "claimguard_ml_predictions_total", {"outcome": "CLEAR"}),
        ({"fraud_detection": {"status": "INVESTIGATION_REQUIRED", "probability": 0.8}},
         "claimguard_ml_investigation_required_total", {"source": "model"}),
        ({"fraud_detection": {"status": "INVESTIGATION_REQUIRED", "probability": None},
          "fraud_features": {"missing_required_features": ["claim_amount"]}},
         "claimguard_ml_screenings_without_prediction_total", {"reason": "missing_required_features"}),
        ({"fraud_detection": {"status": "INVESTIGATION_REQUIRED", "probability": None},
          "fraud_features": {"missing_required_features": []}},
         "claimguard_ml_investigation_required_total", {"source": "fallback"}),
    ],
)
def test_ml_outcome_metrics(output, counter, labels) -> None:
    before = value(counter, **labels)

    record_ml_outcome(output)

    assert value(counter, **labels) == before + 1


def test_ml_prediction_latency_and_errors() -> None:
    latency = value("claimguard_ml_prediction_duration_seconds_count")
    errors = value("claimguard_ml_model_errors_total", stage="predict")
    model = MagicMock()
    model.predict_proba.return_value = np.array([[0.3, 0.7]])

    assert predict_probability(model, MagicMock()) == 0.7
    model.predict_proba.side_effect = ValueError("bad input")
    with pytest.raises(ModelError):
        predict_probability(model, MagicMock())

    assert value("claimguard_ml_prediction_duration_seconds_count") == latency + 2
    assert value("claimguard_ml_model_errors_total", stage="predict") == errors + 1


def test_offline_evaluation_is_the_deployed_models_holdout_result() -> None:
    metrics.load_offline_evaluation("LogisticRegression")

    labels = {"model": "Logistic Regression", "dataset": metrics.OFFLINE_DATASET}
    assert value("claimguard_ml_offline_evaluation", metric="pr_auc", **labels) == pytest.approx(0.6434, abs=1e-4)
    assert value("claimguard_ml_offline_evaluation", metric="recall", **labels) == pytest.approx(0.4598, abs=1e-4)


def test_metrics_failure_does_not_break_the_workflow(monkeypatch) -> None:
    broken = MagicMock()
    broken.labels.side_effect = RuntimeError("registry broken")
    broken.inc.side_effect = RuntimeError("registry broken")
    for name in ("CLAIMS_PROCESSED", "CLAIMS_COMPLETED", "AGENT_EXECUTIONS", "AGENT_LATENCY",
                 "WORKFLOW_DURATION", "ML_PREDICTIONS"):
        monkeypatch.setattr(metrics, name, broken)

    repository = run_claim()

    assert repository.saved[-1]["workflow_status"] == "AWAITING_HUMAN_REVIEW"


def test_metrics_can_be_disabled(monkeypatch) -> None:
    monkeypatch.setenv("PROMETHEUS_ENABLED", "false")
    processed = value("claimguard_claims_processed_total")

    assert TestClient(api.app).get("/metrics").status_code == 404
    metrics.claim_started()
    assert value("claimguard_claims_processed_total") == processed
