"""Data for the admin dashboards: Prometheus, LangSmith and Ragas.

- Prometheus: a summary of this API process's live /metrics registry
  (counters reset when the API restarts; a Prometheus server keeps history).
- LangSmith: recent traces from the configured project, cached because the
  LangSmith API is rate-limited. On failure the last good data is returned.
- Ragas: the saved offline evaluation reports.
"""

import asyncio
import json
import logging
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import mean
from typing import Any

from prometheus_client import REGISTRY

from app.observability import metrics, tracing
from app.observability.agents import AGENT_LABELS

logger = logging.getLogger(__name__)

RAGAS_RESULTS_DIR = Path(__file__).resolve().parents[1] / "rag" / "evaluation" / "results"
RAGAS_HISTORY = 10
LANGSMITH_CACHE_SECONDS = 120
LANGSMITH_WINDOW_DAYS = 7
LANGSMITH_RECENT_CLAIMS = 15
LANGSMITH_MAX_RUNS = 500


# ------------------------------------------------------------------
# Prometheus
# ------------------------------------------------------------------

def _samples() -> list[tuple[str, dict[str, str], float]]:
    return [(s.name, s.labels, s.value) for family in REGISTRY.collect() for s in family.samples]


def _total(samples, name: str, **labels: str) -> float:
    return sum(value for sample_name, sample_labels, value in samples
               if sample_name == name and all(sample_labels.get(k) == v for k, v in labels.items()))


def _by_label(samples, name: str, label: str, **labels: str) -> dict[str, float]:
    result: dict[str, float] = {}
    for sample_name, sample_labels, value in samples:
        if sample_name == name and label in sample_labels and all(sample_labels.get(k) == v for k, v in labels.items()):
            result[sample_labels[label]] = result.get(sample_labels[label], 0.0) + value
    return result


def _histogram(samples, name: str, **labels: str) -> dict[str, float | None]:
    """Count, mean and an estimated p95 (same interpolation as PromQL histogram_quantile)."""
    count = _total(samples, f"{name}_count", **labels)
    if not count:
        return {"count": 0, "avg": None, "p95": None}
    total = _total(samples, f"{name}_sum", **labels)
    buckets: dict[float, float] = {}
    for sample_name, sample_labels, value in samples:
        if sample_name == f"{name}_bucket" and all(sample_labels.get(k) == v for k, v in labels.items()):
            bound = float(sample_labels["le"])
            buckets[bound] = buckets.get(bound, 0.0) + value
    target, previous_bound, previous_count, p95 = 0.95 * count, 0.0, 0.0, None
    for bound in sorted(buckets):
        if buckets[bound] >= target:
            if bound == float("inf"):
                p95 = previous_bound
            else:
                share = (target - previous_count) / max(buckets[bound] - previous_count, 1e-9)
                p95 = previous_bound + (bound - previous_bound) * share
            break
        previous_bound, previous_count = bound, buckets[bound]
    return {"count": int(count), "avg": round(total / count, 4), "p95": round(p95, 4) if p95 is not None else None}


def prometheus_overview() -> dict[str, Any]:
    samples = _samples()
    routes = _by_label(samples, "claimguard_http_requests_total", "route")
    agent_names = [label for key, label in AGENT_LABELS.items()]
    agents = []
    for agent in agent_names:
        executions = _total(samples, "claimguard_agent_executions_total", agent=agent)
        failures = _total(samples, "claimguard_agent_failures_total", agent=agent)
        agents.append({
            "agent": agent,
            "executions": int(executions),
            "failures": int(failures),
            "success_rate": round((executions - failures) / executions, 4) if executions else None,
            "latency": _histogram(samples, "claimguard_agent_duration_seconds", agent=agent),
        })

    predictions = _by_label(samples, "claimguard_ml_predictions_total", "outcome")
    predicted = sum(predictions.values())
    offline = _by_label(samples, "claimguard_ml_offline_evaluation", "metric")
    offline_labels = next((labels for name, labels, _ in samples if name == "claimguard_ml_offline_evaluation"), {})

    return {
        "source": "Prometheus metrics of this API process (reset on restart)",
        "collected_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "requests": {
            "total": int(sum(routes.values())),
            "errors_5xx": int(_total(samples, "claimguard_http_request_errors_total")),
            "routes": sorted(
                ({"route": route, "count": int(count),
                  "latency": _histogram(samples, "claimguard_http_request_duration_seconds", route=route)}
                 for route, count in routes.items()),
                key=lambda item: item["count"], reverse=True,
            ),
        },
        "workflow": {
            "processed": int(_total(samples, "claimguard_claims_processed_total")),
            "completed": int(_total(samples, "claimguard_claims_completed_total")),
            "stopped": int(_total(samples, "claimguard_claims_stopped_total")),
            "failures": int(_total(samples, "claimguard_workflow_failures_total")),
            "duration": _histogram(samples, "claimguard_workflow_duration_seconds"),
        },
        "agents": agents,
        "human_decisions": {k: int(v) for k, v in _by_label(samples, "claimguard_human_decisions_total", "decision").items()},
        "ml": {
            "predictions": {k: int(v) for k, v in predictions.items()},
            "investigation_rate": round(predictions.get("INVESTIGATION_REQUIRED", 0) / predicted, 4) if predicted else None,
            "flagged_without_prediction": int(_total(samples, "claimguard_ml_investigation_required_total", source="fallback")),
            "no_prediction_reasons": {k: int(v) for k, v in _by_label(samples, "claimguard_ml_screenings_without_prediction_total", "reason").items()},
            "latency": _histogram(samples, "claimguard_ml_prediction_duration_seconds"),
            "errors": {k: int(v) for k, v in _by_label(samples, "claimguard_ml_model_errors_total", "stage").items()},
            "offline_evaluation": {
                "model": offline_labels.get("model"),
                "dataset": offline_labels.get("dataset"),
                "metrics": {k: round(v, 4) for k, v in offline.items()},
                "note": "Hold-out results from training on synthetic data, not production accuracy.",
            },
        },
    }


# ------------------------------------------------------------------
# LangSmith
# ------------------------------------------------------------------

_cache_lock = threading.Lock()
_cache: dict[str, Any] = {"data": None, "fetched": 0.0}


def _seconds(run: Any) -> float | None:
    if getattr(run, "start_time", None) and getattr(run, "end_time", None):
        return (run.end_time - run.start_time).total_seconds()
    return None


def _latency_summary(values: list[float]) -> dict[str, float | None]:
    if not values:
        return {"avg": None, "p95": None}
    ordered = sorted(values)
    return {"avg": round(mean(ordered), 3), "p95": round(ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))], 3)}


async def _collect(paginator: Any, limit: int) -> list[Any]:
    items = []
    async for item in paginator:
        items.append(item)
        if len(items) >= limit:
            break
    return items


def _fetch_langsmith_runs(client: Any, project_id: str, since: datetime) -> dict[str, list[Any]]:
    common = {"project_ids": [project_id], "min_start_time": since}
    names = ", ".join(f'"{name}"' for name in AGENT_LABELS.values())

    async def fetch() -> dict[str, list[Any]]:
        claims = await _collect(client.runs.query(
            **common, filter='eq(name, "claim_workflow")', is_root=True, page_size=LANGSMITH_RECENT_CLAIMS * 2,
            selects=["id", "name", "start_time", "end_time", "status", "error", "outputs", "feedback_stats"],
        ), LANGSMITH_MAX_RUNS)
        agents = await _collect(client.runs.query(
            **common, filter=f"in(name, [{names}])", page_size=100,
            selects=["id", "name", "start_time", "end_time", "status", "error"],
        ), LANGSMITH_MAX_RUNS)
        llm_calls = await _collect(client.runs.query(
            **common, run_type="llm", page_size=100,
            selects=["id", "name", "start_time", "end_time", "status", "error", "prompt_tokens",
                     "completion_tokens", "total_tokens", "extra"],
        ), LANGSMITH_MAX_RUNS)
        return {"claims": claims, "agents": agents, "llm": llm_calls}

    return asyncio.run(fetch())


def _feedback_scores(run: Any) -> dict[str, float]:
    stats = getattr(run, "feedback_stats", None) or {}
    return {key: round(value.get("avg"), 4) for key, value in stats.items()
            if isinstance(value, dict) and value.get("avg") is not None}


def summarize_langsmith(runs: dict[str, list[Any]], project: str, project_url: str | None) -> dict[str, Any]:
    claims = runs["claims"]
    agent_runs = runs["agents"]
    llm_runs = runs["llm"]

    agents = []
    for agent in AGENT_LABELS.values():
        matching = [run for run in agent_runs if run.name == agent]
        errors = sum(1 for run in matching if run.status == "error" or run.error)
        agents.append({
            "agent": agent,
            "runs": len(matching),
            "errors": errors,
            "latency": _latency_summary([s for s in map(_seconds, matching) if s is not None]),
        })

    def usage(run: Any) -> dict[str, int]:
        metadata = (getattr(run, "extra", None) or {}).get("metadata") or {}
        recorded = metadata.get("usage_metadata") or {}
        return {
            "input": run.prompt_tokens or recorded.get("input_tokens") or 0,
            "output": run.completion_tokens or recorded.get("output_tokens") or 0,
            "total": run.total_tokens or recorded.get("total_tokens") or 0,
        }

    usages = [usage(run) for run in llm_runs]
    models: dict[str, int] = {}
    for run in llm_runs:
        model = ((getattr(run, "extra", None) or {}).get("metadata") or {}).get("ls_model_name") or "unknown"
        models[model] = models.get(model, 0) + 1

    recent = sorted(claims, key=lambda run: run.start_time, reverse=True)[:LANGSMITH_RECENT_CLAIMS]
    return {
        "enabled": True,
        "project": project,
        "project_url": project_url,
        "window_days": LANGSMITH_WINDOW_DAYS,
        "claims": {
            "traces": len(claims),
            "errors": sum(1 for run in claims if run.status == "error" or run.error),
            "latency": _latency_summary([s for s in map(_seconds, claims) if s is not None]),
            "recent": [{
                "claim_id": str(run.id),
                "started_at": run.start_time.isoformat() if run.start_time else None,
                "latency_s": round(_seconds(run), 2) if _seconds(run) is not None else None,
                "status": run.status,
                "workflow_status": (run.outputs or {}).get("workflow_status"),
                "ragas": _feedback_scores(run),
            } for run in recent],
        },
        "agents": agents,
        "llm": {
            "calls": len(llm_runs),
            "errors": sum(1 for run in llm_runs if run.status == "error" or run.error),
            "latency": _latency_summary([s for s in map(_seconds, llm_runs) if s is not None]),
            "tokens": {key: sum(item[key] for item in usages) for key in ("input", "output", "total")},
            "models": models,
        },
    }


def langsmith_overview(now: float | None = None) -> dict[str, Any]:
    client = tracing.get_client()
    if client is None:
        return {"enabled": False, "reason": "LangSmith is not configured (LANGSMITH_TRACING / LANGSMITH_API_KEY)."}

    now = now if now is not None else time.monotonic()
    with _cache_lock:
        if _cache["data"] and now - _cache["fetched"] < LANGSMITH_CACHE_SECONDS:
            return _cache["data"]
        try:
            from langsmith.utils import get_tracer_project

            project = get_tracer_project()
            project_record = client.read_project(project_name=project)
            since = datetime.now(timezone.utc) - timedelta(days=LANGSMITH_WINDOW_DAYS)
            runs = _fetch_langsmith_runs(client, str(project_record.id), since)
            project_url = getattr(project_record, "url", None)
            data = summarize_langsmith(runs, project, project_url)
            data["fetched_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            _cache.update(data=data, fetched=now)
            return data
        except Exception as error:  # rate limits, network, auth: keep the dashboard usable
            logger.warning("LangSmith dashboard data could not be fetched", exc_info=True)
            message = f"LangSmith request failed: {type(error).__name__}"
            if _cache["data"]:
                return _cache["data"] | {"stale": True, "warning": message}
            return {"enabled": True, "error": message}


# ------------------------------------------------------------------
# Ragas
# ------------------------------------------------------------------

def ragas_overview(results_dir: Path | None = None) -> dict[str, Any]:
    results_dir = results_dir or RAGAS_RESULTS_DIR
    how_to_run = ("uv run python -m app.rag.evaluation.build_dataset && "
                  "uv run python -m app.rag.evaluation.run_ragas --push-langsmith")
    reports = sorted(results_dir.glob("ragas_*.json"), reverse=True) if results_dir.is_dir() else []
    if not reports:
        return {"available": False, "how_to_run": how_to_run}

    history = []
    for path in reports[:RAGAS_HISTORY]:
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            logger.warning("Unreadable Ragas report %s", path)
            continue
        history.append({"evaluated_at": report["evaluated_at"], "samples": report["samples"],
                        "means": {metric: summary["mean"] for metric, summary in report["summary"].items()}})
    latest = json.loads(reports[0].read_text(encoding="utf-8"))
    return {
        "available": True,
        "how_to_run": how_to_run,
        "latest": {
            "evaluated_at": latest["evaluated_at"],
            "samples": latest["samples"],
            "summary": latest["summary"],
            "results": latest["results"],
        },
        "history": history,
    }


def prometheus_enabled() -> bool:
    return metrics.enabled()
