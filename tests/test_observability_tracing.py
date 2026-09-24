"""LangSmith tracing tests: the real SDK with its upload calls recorded in memory (no network)."""

import json
from unittest.mock import MagicMock, patch
from uuid import UUID

import langsmith as ls
import pytest

from app.services import claims
from app.observability import tracing
from app.observability.agents import instrument_agent
from app.observability.tracing import get_client as real_get_client  # before the autouse fixture patches it
from app.workflow.claim_workflow import build_workflow, workflow_steps
from tests.test_llm import Answer, mock_client, raw_response
from tests.test_workflow import fake_nodes

CLAIM_ID = UUID("33333333-3333-3333-3333-333333333333")
STATE = {"customer_id": "CUS-M001", "policy_no": "MOTOR-001", "documents": ["a.pdf"], "workflow_status": "RUNNING"}
AGENTS = [
    "agent_1_ingestion", "agent_2_document_understanding", "agent_3_policy_verification",
    "agent_4_fraud_detection", "agent_5_claim_evaluation",
]


class MemoryRepository:
    def __init__(self) -> None:
        self.saved: list[dict] = []

    def save_state(self, claim_id, state):
        self.saved.append(dict(state))


@pytest.fixture
def runs(monkeypatch) -> dict[str, dict]:
    """Every run any LangSmith client would upload (including LangGraph auto-tracing)."""
    recorded: dict[str, dict] = {}

    def record(run_id, fields: dict) -> None:
        # Later calls leave unset fields as None; keep the values already recorded.
        recorded.setdefault(str(run_id), {}).update({key: value for key, value in fields.items() if value is not None})

    monkeypatch.setattr(ls.Client, "create_run", lambda self, *args, **kwargs: record(kwargs["id"], kwargs))
    monkeypatch.setattr(ls.Client, "update_run", lambda self, run_id, **kwargs: record(run_id, kwargs))
    monkeypatch.setattr(ls.Client, "flush", lambda self: None)
    # The .env turns LangSmith tracing on; auto-tracing must still stay off.
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setenv("LANGSMITH_API_KEY", "lsv2-test")
    client = ls.Client(api_key="lsv2-test", api_url="http://127.0.0.1:9", auto_batch_tracing=False)
    monkeypatch.setattr(tracing, "get_client", lambda: client)
    return recorded


def by_name(runs: dict[str, dict]) -> dict[str, dict]:
    return {run["name"]: run for run in runs.values() if "name" in run}


def metadata(run: dict) -> dict:
    return (run.get("extra") or {}).get("metadata") or {}


def run_claim(nodes: dict | None = None) -> MemoryRepository:
    repository = MemoryRepository()
    workflow = build_workflow(nodes or fake_nodes())
    with patch.object(claims, "workflow_steps", lambda c, p, d: workflow_steps(c, p, d, workflow=workflow)):
        claims.process_claim(CLAIM_ID, dict(STATE), repository)
    return repository


def test_claim_workflow_is_one_trace_with_a_run_per_agent(runs) -> None:
    run_claim()
    named = by_name(runs)

    root = named["claim_workflow"]
    assert str(root["id"]) == str(CLAIM_ID)  # the claim id is the root run id
    for name in AGENTS:
        run = named[name]
        assert str(run["parent_run_id"]) == str(CLAIM_ID)
        assert str(run["trace_id"]) == str(CLAIM_ID)
        assert metadata(run)["agent_name"] == name
        assert metadata(run)["claim_id"] == str(CLAIM_ID)
        assert metadata(run)["thread_id"] == str(CLAIM_ID)
    assert root["outputs"] == {"workflow_status": "AWAITING_HUMAN_REVIEW"}


def test_langgraph_auto_tracing_of_full_state_is_off(runs) -> None:
    run_claim()

    assert set(by_name(runs)) == {"claim_workflow", *AGENTS}  # no "LangGraph" run with the full state


def test_agent_run_output_is_a_summary(runs) -> None:
    run_claim()
    agent_4 = by_name(runs)["agent_4_fraud_detection"]

    assert agent_4["outputs"]["screening_status"] == "CLEAR"
    assert metadata(agent_4)["agent_status"] == "success"


def test_llm_run_records_model_usage_and_retries(runs) -> None:
    client = mock_client(raw_response('{"text": "ok", "items": [], "note": null}', retries=1))
    with patch("app.services.llm.get_client", return_value=client), patch("app.services.llm.get_model", return_value="test-model"):
        from app.services.llm import parse_structured

        parse_structured("system prompt", "patient Manoj Kumar, appendicitis", Answer)

    run = by_name(runs)["llm_Answer"]
    assert run["run_type"] == "llm"
    assert metadata(run)["ls_model_name"] == "test-model"
    assert metadata(run)["ls_provider"] == "groq"
    assert metadata(run)["usage_metadata"] == {"input_tokens": 120, "output_tokens": 30, "total_tokens": 150}
    assert metadata(run)["retries"] == 1
    assert "Manoj" not in json.dumps(runs, default=str)  # document content is not sent by default


def test_prompt_content_is_sent_only_when_enabled(runs, monkeypatch) -> None:
    monkeypatch.setenv("LANGSMITH_CAPTURE_CONTENT", "true")
    client = mock_client(raw_response('{"text": "ok", "items": [], "note": null}'))
    with patch("app.services.llm.get_client", return_value=client):
        from app.services.llm import parse_structured

        parse_structured("system prompt", "user content here", Answer)

    assert by_name(runs)["llm_Answer"]["inputs"]["user"] == "user content here"


def test_agent_exception_is_recorded_and_re_raised(runs) -> None:
    def broken(state):
        raise RuntimeError("agent crashed")

    with pytest.raises(RuntimeError, match="agent crashed"):
        instrument_agent("claim_evaluation", broken)({})

    assert "agent crashed" in by_name(runs)["agent_5_claim_evaluation"]["error"]


def test_langsmith_failure_does_not_break_the_workflow(runs, monkeypatch) -> None:
    monkeypatch.setattr(tracing.ls, "trace", MagicMock(side_effect=ConnectionError("LangSmith is down")))

    repository = run_claim()

    assert repository.saved[-1]["workflow_status"] == "AWAITING_HUMAN_REVIEW"
    assert "claim_evaluation" in repository.saved[-1]


def test_failing_updates_do_not_break_the_workflow(monkeypatch) -> None:
    run = MagicMock()
    run.add_outputs.side_effect = ValueError("bad output")
    manager = MagicMock()
    manager.__enter__.return_value = run
    manager.__exit__.side_effect = RuntimeError("upload failed")
    monkeypatch.setattr(tracing, "get_client", lambda: MagicMock())
    monkeypatch.setattr(tracing.ls, "trace", MagicMock(return_value=manager))

    repository = run_claim()

    assert repository.saved[-1]["workflow_status"] == "AWAITING_HUMAN_REVIEW"


@pytest.mark.parametrize(("tracing_flag", "api_key"), [("false", "lsv2-key"), ("true", ""), ("", "")])
def test_tracing_disabled_unless_enabled_with_a_key(monkeypatch, tracing_flag, api_key) -> None:
    monkeypatch.setattr(tracing, "get_client", real_get_client)
    tracing.get_client.cache_clear()
    values = {"LANGSMITH_TRACING": tracing_flag, "LANGSMITH_API_KEY": api_key}
    monkeypatch.setattr(tracing, "_env", lambda name, default="": values.get(name) or default)
    try:
        assert tracing.get_client() is None
        with tracing.observe("anything") as observation:
            observation.update(outputs={"ignored": True})  # no-op, no error
    finally:
        tracing.get_client.cache_clear()


def test_trace_id_is_the_claim_id() -> None:
    assert tracing.claim_trace_id(CLAIM_ID) == str(CLAIM_ID)
    assert tracing.claim_trace_id(str(CLAIM_ID)) == str(CLAIM_ID)
    assert tracing.claim_trace_id("not-a-uuid") is None


def post_decision(payload: dict) -> int:
    from fastapi.testclient import TestClient

    import app.main as api
    from app.services.repository import get_repository
    from tests.test_api import REVIEW_STATE, FakeRepository

    repository = FakeRepository()
    repository.create(CLAIM_ID, REVIEW_STATE)
    api.app.dependency_overrides[get_repository] = lambda: repository
    try:
        return TestClient(api.app).post(f"/claims/{CLAIM_ID}/decision", json=payload).status_code
    finally:
        api.app.dependency_overrides.clear()


def test_human_decision_joins_the_claim_thread_without_reviewer_details(runs) -> None:
    status = post_decision({"decision": "APPROVED", "approved_amount": 45000, "reviewer": "Priya Raman",
                            "comments": "private note"})

    assert status == 200
    run = by_name(runs)["agent_6_human_approval"]
    assert metadata(run)["thread_id"] == str(CLAIM_ID)
    assert run["outputs"]["decision"] == "APPROVED"
    assert "Priya" not in json.dumps(run, default=str) and "private note" not in json.dumps(run, default=str)


def test_requests_and_workflows_never_block_on_a_flush(runs, monkeypatch) -> None:
    flush = MagicMock()
    monkeypatch.setattr(tracing, "flush", flush)

    run_claim()
    post_decision({"decision": "REJECTED", "reviewer": "x", "comments": "y"})

    flush.assert_not_called()
