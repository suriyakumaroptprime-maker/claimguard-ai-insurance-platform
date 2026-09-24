"""Ragas evaluation tests: the judge LLM and LangSmith are mocked."""

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from ragas.metrics.result import MetricResult

from app.rag.evaluation import run_ragas
from app.rag.evaluation.build_dataset import answer_text, sample_from_claim
from app.rag.evaluation.dataset import DatasetError, RagEvalSample, load_dataset, load_references, save_dataset

SAMPLE = RagEvalSample(
    sample_id="claim-1",
    question="Insurance type: HEALTH\ndiagnosis: Acute appendicitis",
    retrieved_context=["Coverage: Hospitalisation", "Room-rent limits apply where stated."],
    generated_answer="Coverage decision: COVERED. Coverage type: Hospitalisation.",
    claim_details={"diagnosis": "Acute appendicitis"},
    policy_no="HEALTH-004",
    claim_id="11111111-1111-1111-1111-111111111111",
)


class FakeMetric:
    def __init__(self, value: float | None = 0.9, error: Exception | None = None) -> None:
        self.value, self.error = value, error
        self.calls: list[dict] = []

    async def ascore(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return MetricResult(value=self.value)


def fake_scorers(**overrides) -> run_ragas.Scorers:
    metrics = {
        "faithfulness": FakeMetric(0.8),
        "answer_relevancy": FakeMetric(0.7),
        "context_precision_with_reference": FakeMetric(0.6),
        "context_precision_without_reference": FakeMetric(0.5),
        "context_recall": FakeMetric(0.4),
    } | overrides
    return run_ragas.Scorers(**metrics)


# ------------------------------------------------------------------
# Dataset
# ------------------------------------------------------------------

def test_dataset_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "data.jsonl"
    save_dataset([SAMPLE], path)

    assert load_dataset(path) == [SAMPLE]


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ("not json", "Line 1"),
        (json.dumps({"sample_id": "x", "question": "q"}), "Line 1"),  # missing fields
        (json.dumps({"sample_id": "x", "question": "q", "retrieved_context": [], "generated_answer": "a"}),
         "retrieved_context"),
        (json.dumps({"sample_id": "x", "question": " ", "retrieved_context": ["c"], "generated_answer": "a"}),
         "question is empty"),
    ],
)
def test_invalid_dataset_lines(tmp_path: Path, line: str, message: str) -> None:
    path = tmp_path / "data.jsonl"
    path.write_text(line + "\n", encoding="utf-8")

    with pytest.raises(DatasetError, match=message):
        load_dataset(path)


def test_missing_or_empty_dataset(tmp_path: Path) -> None:
    with pytest.raises(DatasetError, match="not found"):
        load_dataset(tmp_path / "missing.jsonl")
    (tmp_path / "empty.jsonl").write_text("\n", encoding="utf-8")
    with pytest.raises(DatasetError, match="empty"):
        load_dataset(tmp_path / "empty.jsonl")


def test_blank_reference_is_treated_as_missing(tmp_path: Path) -> None:
    path = tmp_path / "data.jsonl"
    record = {**SAMPLE.__dict__, "reference_answer": "   "}
    path.write_text(json.dumps(record) + "\n", encoding="utf-8")

    assert load_dataset(path)[0].reference_answer is None


def test_references_file(tmp_path: Path) -> None:
    path = tmp_path / "references.jsonl"
    path.write_text(json.dumps({"claim_id": "c1", "reference_answer": "COVERED under hospitalisation"}) + "\n"
                    + json.dumps({"claim_id": "c2", "reference_answer": ""}) + "\n", encoding="utf-8")

    assert load_references(path) == {"c1": "COVERED under hospitalisation"}
    assert load_references(tmp_path / "none.jsonl") == {}


# ------------------------------------------------------------------
# Building samples from processed claims
# ------------------------------------------------------------------

CLAIM_STATE = {
    "claim_details": {"insurance_type": "HEALTH", "fields": {"diagnosis": {"value": "Acute appendicitis"}}},
    "extracted_documents": [{"document_type": "hospital_bill", "error": None}],
    "policy_verification": {"status": "COVERED", "coverage_type": "Hospitalisation",
                            "covered_items": ["Appendectomy"], "exclusions_triggered": [],
                            "coverage_limit": "25 lakh", "error": None},
}


def test_sample_uses_agent3_query_production_retriever_and_saved_answer() -> None:
    retrieve = MagicMock(return_value=[{"content": "Coverage: Hospitalisation"}])

    sample = sample_from_claim("c1", "HEALTH-004", CLAIM_STATE, retrieve, {"c1": "COVERED"})

    policy_no, question = retrieve.call_args.args
    assert policy_no == "HEALTH-004"
    assert "diagnosis: Acute appendicitis" in question and sample.question == question
    assert sample.retrieved_context == ["Coverage: Hospitalisation"]
    assert sample.generated_answer == (
        "Coverage decision: COVERED. Coverage type: Hospitalisation. Covered items: Appendectomy. "
        "Exclusions triggered: none. Coverage limit: 25 lakh."
    )
    assert sample.reference_answer == "COVERED"


def test_claims_without_an_llm_answer_are_skipped() -> None:
    failed = CLAIM_STATE | {"policy_verification": {"status": "INSUFFICIENT_EVIDENCE",
                                                    "error": "Policy evidence retrieval failed."}}

    assert sample_from_claim("c1", "HEALTH-004", failed, MagicMock(), {}) is None
    assert sample_from_claim("c1", "HEALTH-004", CLAIM_STATE, MagicMock(return_value=[]), {}) is None


def test_answer_text_lists_exclusions() -> None:
    text = answer_text({"status": "NOT_COVERED", "exclusions_triggered": ["Mechanical breakdown"]})

    assert text == "Coverage decision: NOT_COVERED. Exclusions triggered: Mechanical breakdown."


# ------------------------------------------------------------------
# Evaluation
# ------------------------------------------------------------------

def test_without_reference_recall_is_skipped_and_precision_is_reference_free() -> None:
    scorers = fake_scorers()

    report = run_ragas.evaluate([SAMPLE], scorers)
    metrics = report["results"][0]["metrics"]

    assert metrics["faithfulness"] == {"score": 0.8}
    assert metrics["answer_relevancy"] == {"score": 0.7}
    assert metrics["context_precision"] == {"score": 0.5, "variant": "without_reference"}
    assert metrics["context_recall"] == {"skipped": "no reference_answer for this sample"}
    assert scorers.context_recall.calls == []
    assert report["summary"]["context_recall"] == {"mean": None, "scored": 0, "skipped": 1, "errors": 0}


def test_with_reference_all_four_metrics_are_computed() -> None:
    scorers = fake_scorers()
    sample = RagEvalSample(**{**SAMPLE.__dict__, "reference_answer": "COVERED under hospitalisation"})

    metrics = run_ragas.evaluate([sample], scorers)["results"][0]["metrics"]

    assert metrics["context_precision"] == {"score": 0.6, "variant": "with_reference"}
    assert metrics["context_recall"] == {"score": 0.4}
    assert scorers.context_recall.calls[0]["reference"] == "COVERED under hospitalisation"
    assert scorers.faithfulness.calls[0]["retrieved_contexts"] == SAMPLE.retrieved_context


def test_metric_failure_is_recorded_and_other_metrics_continue() -> None:
    scorers = fake_scorers(faithfulness=FakeMetric(error=TimeoutError("judge timed out")))

    report = run_ragas.evaluate([SAMPLE, SAMPLE], scorers)

    assert report["results"][0]["metrics"]["faithfulness"] == {"error": "TimeoutError: judge timed out"}
    assert report["results"][0]["metrics"]["answer_relevancy"] == {"score": 0.7}
    assert report["summary"]["faithfulness"] == {"mean": None, "scored": 0, "skipped": 0, "errors": 2}
    assert report["summary"]["answer_relevancy"]["mean"] == 0.7


def test_report_files(tmp_path: Path) -> None:
    report = run_ragas.evaluate([SAMPLE], fake_scorers())

    json_path = run_ragas.write_report(report, tmp_path)

    assert json.loads(json_path.read_text(encoding="utf-8"))["summary"]["faithfulness"]["mean"] == 0.8
    assert (tmp_path / "latest.json").is_file()
    csv_text = next(tmp_path.glob("*.csv")).read_text(encoding="utf-8")
    assert "claim-1" in csv_text and "skipped" in csv_text


def test_cli_reports_missing_dataset_without_crashing(tmp_path: Path, capsys) -> None:
    assert run_ragas.main(["--dataset", str(tmp_path / "missing.jsonl")]) == 1
    assert "Dataset not found" in capsys.readouterr().err


def test_cli_reports_missing_judge_configuration(tmp_path: Path, monkeypatch, capsys) -> None:
    path = tmp_path / "data.jsonl"
    save_dataset([SAMPLE], path)
    monkeypatch.setattr(run_ragas, "build_scorers", MagicMock(side_effect=RuntimeError("GROQ_API_KEY is not set")))

    assert run_ragas.main(["--dataset", str(path), "--out", str(tmp_path)]) == 1
    assert "GROQ_API_KEY" in capsys.readouterr().err


def test_scores_are_sent_as_feedback_on_the_claim_run(monkeypatch) -> None:
    from app.observability import tracing

    client = MagicMock()
    client.read_project.return_value.id = "project-1"
    monkeypatch.setattr(tracing, "get_client", lambda: client)
    report = run_ragas.evaluate([SAMPLE], fake_scorers())

    sent = run_ragas.push_scores_to_langsmith(report)

    assert sent == 3  # context_recall was skipped
    calls = client.create_feedback.call_args_list
    assert {call.kwargs["key"] for call in calls} == {
        "ragas_faithfulness", "ragas_answer_relevancy", "ragas_context_precision"}
    for call in calls:
        assert call.kwargs["run_id"] == call.kwargs["trace_id"] == SAMPLE.claim_id
        assert call.kwargs["session_id"] == "project-1"


def test_feedback_is_skipped_when_the_project_cannot_be_found(monkeypatch) -> None:
    from app.observability import tracing

    client = MagicMock()
    client.read_project.side_effect = LookupError("project not found")
    monkeypatch.setattr(tracing, "get_client", lambda: client)

    assert run_ragas.push_scores_to_langsmith(run_ragas.evaluate([SAMPLE], fake_scorers())) == 0
    client.create_feedback.assert_not_called()


def test_langsmith_push_is_skipped_when_disabled(monkeypatch) -> None:
    from app.observability import tracing

    monkeypatch.setattr(tracing, "get_client", lambda: None)

    assert run_ragas.push_scores_to_langsmith(run_ragas.evaluate([SAMPLE], fake_scorers())) == 0
