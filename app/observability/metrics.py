"""Prometheus metrics for the API, the claim workflow, the agents and the ML model.

Recording functions never raise: a metrics problem must not affect claim processing.
Set PROMETHEUS_ENABLED=false to turn metrics collection and /metrics off.
"""

import csv
import logging
import os
from collections.abc import Callable
from pathlib import Path

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

logger = logging.getLogger(__name__)

MODEL_COMPARISON_FILE = Path(__file__).resolve().parents[1] / "ml" / "artifacts" / "model_comparison.csv"
OFFLINE_METRICS = ("accuracy", "precision", "recall", "f1", "roc_auc", "pr_auc")
OFFLINE_DATASET = "training_holdout_20pct"  # test split used in app/ml/training/ml_models.py

AGENT_BUCKETS = (0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 20, 30, 60)
WORKFLOW_BUCKETS = (1, 2, 5, 10, 20, 30, 45, 60, 90, 120, 180, 300)

# Request metrics
HTTP_REQUESTS = Counter("claimguard_http_requests_total", "HTTP requests", ["method", "route", "status"])
HTTP_LATENCY = Histogram("claimguard_http_request_duration_seconds", "HTTP request latency", ["method", "route"])
HTTP_ERRORS = Counter(
    "claimguard_http_request_errors_total", "HTTP 5xx responses and unhandled exceptions", ["method", "route"]
)

# Workflow metrics
CLAIMS_PROCESSED = Counter("claimguard_claims_processed_total", "Claims whose workflow started")
CLAIMS_COMPLETED = Counter("claimguard_claims_completed_total", "Claims that finished all agents and await review")
CLAIMS_STOPPED = Counter("claimguard_claims_stopped_total", "Claims stopped early by the router", ["reason"])
WORKFLOW_FAILURES = Counter("claimguard_workflow_failures_total", "Workflows that ended with an unexpected error")
WORKFLOW_DURATION = Histogram(
    "claimguard_workflow_duration_seconds", "Claim workflow duration", ["outcome"], buckets=WORKFLOW_BUCKETS
)

# Agent metrics
AGENT_EXECUTIONS = Counter("claimguard_agent_executions_total", "Agent executions", ["agent", "status"])
AGENT_LATENCY = Histogram("claimguard_agent_duration_seconds", "Agent latency", ["agent"], buckets=AGENT_BUCKETS)
AGENT_FAILURES = Counter("claimguard_agent_failures_total", "Agent failures", ["agent", "reason"])
HUMAN_DECISIONS = Counter("claimguard_human_decisions_total", "Agent 6 human decisions", ["decision"])

# ML model metrics (operational; no ground-truth labels exist for production predictions)
ML_PREDICTIONS = Counter("claimguard_ml_predictions_total", "Model predictions by outcome", ["outcome"])
ML_INVESTIGATION_REQUIRED = Counter(
    "claimguard_ml_investigation_required_total",
    "Claims flagged investigation_required: by the model, or as a fallback when no prediction was possible",
    ["source"],
)
ML_NO_PREDICTION = Counter(
    "claimguard_ml_screenings_without_prediction_total", "Screenings that produced no prediction", ["reason"]
)
ML_LATENCY = Histogram("claimguard_ml_prediction_duration_seconds", "Model predict_proba latency")
ML_ERRORS = Counter("claimguard_ml_model_errors_total", "Model loading/prediction errors", ["stage"])
ML_OFFLINE_EVALUATION = Gauge(
    "claimguard_ml_offline_evaluation",
    "Offline evaluation of the deployed model on its training hold-out split (not production accuracy)",
    ["model", "metric", "dataset"],
)


def enabled() -> bool:
    return os.getenv("PROMETHEUS_ENABLED", "true").lower() != "false"


def _safe(record: Callable[[], None]) -> None:
    if not enabled():
        return
    try:
        record()
    except Exception:  # metrics must never break request or claim processing
        logger.warning("Failed to record Prometheus metric", exc_info=True)


def observe_http(method: str, route: str, status: int, seconds: float) -> None:
    def record() -> None:
        HTTP_REQUESTS.labels(method, route, str(status)).inc()
        HTTP_LATENCY.labels(method, route).observe(seconds)
        if status >= 500:
            HTTP_ERRORS.labels(method, route).inc()

    _safe(record)


def claim_started() -> None:
    _safe(CLAIMS_PROCESSED.inc)


def claim_finished(workflow_status: str, seconds: float) -> None:
    def record() -> None:
        if workflow_status == "AWAITING_HUMAN_REVIEW":
            CLAIMS_COMPLETED.inc()
        elif workflow_status == "INGESTION_FAILED":
            CLAIMS_STOPPED.labels("ingestion_failed").inc()
        else:
            WORKFLOW_FAILURES.inc()
        WORKFLOW_DURATION.labels(workflow_status.lower()).observe(seconds)

    _safe(record)


def agent_finished(agent: str, status: str, seconds: float) -> None:
    def record() -> None:
        AGENT_EXECUTIONS.labels(agent, status).inc()
        AGENT_LATENCY.labels(agent).observe(seconds)
        if status == "exception":
            AGENT_FAILURES.labels(agent, "exception").inc()
        elif status != "success":
            AGENT_FAILURES.labels(agent, status).inc()

    _safe(record)


def human_decision(decision: str) -> None:
    _safe(lambda: HUMAN_DECISIONS.labels(decision).inc())


def ml_screening(status: str | None, probability: float | None, missing_features: bool) -> None:
    """Record the outcome of Agent 4 from its output."""

    def record() -> None:
        if probability is not None:
            ML_PREDICTIONS.labels(status).inc()
            if status == "INVESTIGATION_REQUIRED":
                ML_INVESTIGATION_REQUIRED.labels("model").inc()
        else:
            ML_NO_PREDICTION.labels("missing_required_features" if missing_features else "model_error").inc()
            ML_INVESTIGATION_REQUIRED.labels("fallback").inc()

    _safe(record)


def ml_prediction_latency(seconds: float) -> None:
    _safe(lambda: ML_LATENCY.observe(seconds))


def ml_model_error(stage: str) -> None:
    _safe(lambda: ML_ERRORS.labels(stage).inc())


def load_offline_evaluation(estimator_name: str, path: Path = MODEL_COMPARISON_FILE) -> None:
    """Expose the deployed model's offline hold-out metrics recorded at training time."""

    def record() -> None:
        wanted = estimator_name.replace(" ", "").lower()  # "LogisticRegression" ~ "Logistic Regression"
        with path.open(encoding="utf-8") as file:
            for row in csv.DictReader(file):
                if row["model"].replace(" ", "").lower() == wanted:
                    for metric in OFFLINE_METRICS:
                        ML_OFFLINE_EVALUATION.labels(row["model"], metric, OFFLINE_DATASET).set(float(row[metric]))
                    return
        logger.warning("No offline evaluation found for model %s", estimator_name)

    _safe(record)


def render_latest() -> tuple[bytes, str]:
    return generate_latest(), CONTENT_TYPE_LATEST
