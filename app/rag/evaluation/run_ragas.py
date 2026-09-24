"""Run Ragas on the policy-verification RAG dataset. Separate from claim processing.

Metrics:
- faithfulness: is the answer supported by the retrieved policy context?
- answer_relevancy: does the answer address the claim question?
- context_precision: are relevant chunks ranked first? Uses the reference answer
  when one exists, otherwise Agent 3's answer (Ragas' reference-free variant).
- context_recall: does the context contain what the reference answer needs?
  Only computed when a human reference answer exists; otherwise reported as skipped.

Uses the existing Groq model (GROQ_API_KEY / GROQ_MODEL) as the judge and the
existing BAAI/bge-small-en-v1.5 model for embeddings.

    uv run python -m app.rag.evaluation.run_ragas [--dataset PATH] [--push-langsmith]
"""

import argparse
import asyncio
import csv
import json
import logging
import os
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean
from typing import Any

from langsmith.utils import get_tracer_project
from ragas.embeddings import BaseRagasEmbedding

from app.rag.embeddings import embed_documents
from app.rag.evaluation.dataset import DEFAULT_DATASET, EVALUATION_DIR, DatasetError, RagEvalSample, load_dataset

logger = logging.getLogger(__name__)

RESULTS_DIR = EVALUATION_DIR / "results"
GROQ_OPENAI_BASE_URL = "https://api.groq.com/openai/v1"
METRICS = ("faithfulness", "answer_relevancy", "context_precision", "context_recall")
ERROR_CHARS = 300


@dataclass
class Scorers:
    faithfulness: Any
    answer_relevancy: Any
    context_precision_with_reference: Any
    context_precision_without_reference: Any
    context_recall: Any


class BgeEmbeddings(BaseRagasEmbedding):
    """Ragas embeddings backed by the existing BAAI/bge-small-en-v1.5 model."""

    def embed_text(self, text: str, **kwargs: Any) -> list[float]:
        return embed_documents([text])[0].tolist()

    async def aembed_text(self, text: str, **kwargs: Any) -> list[float]:
        return self.embed_text(text)


def build_scorers() -> Scorers:
    """Ragas metrics using the project's Groq model as judge (via its OpenAI-compatible API)."""
    from dotenv import load_dotenv
    from openai import AsyncOpenAI
    from ragas.llms import llm_factory
    from ragas.metrics.collections import (
        AnswerRelevancy,
        ContextPrecisionWithoutReference,
        ContextPrecisionWithReference,
        ContextRecall,
        Faithfulness,
    )

    from app.services.database import ENV_FILE
    from app.services.llm import get_model

    load_dotenv(ENV_FILE)
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError("GROQ_API_KEY is not set in .env")
    llm = llm_factory(get_model(), provider="openai",
                      client=AsyncOpenAI(api_key=api_key, base_url=GROQ_OPENAI_BASE_URL))
    return Scorers(
        faithfulness=Faithfulness(llm=llm),
        answer_relevancy=AnswerRelevancy(llm=llm, embeddings=BgeEmbeddings()),
        context_precision_with_reference=ContextPrecisionWithReference(llm=llm),
        context_precision_without_reference=ContextPrecisionWithoutReference(llm=llm),
        context_recall=ContextRecall(llm=llm),
    )


async def _score(call) -> dict[str, Any]:
    try:
        result = await call()
        return {"score": round(float(result.value), 4)}
    except Exception as error:  # one failing metric must not stop the evaluation
        logger.warning("Ragas metric failed", exc_info=True)
        return {"error": f"{type(error).__name__}: {error}"[:ERROR_CHARS]}


async def score_sample(sample: RagEvalSample, scorers: Scorers) -> dict[str, dict[str, Any]]:
    question, answer, contexts, reference = (
        sample.question, sample.generated_answer, sample.retrieved_context, sample.reference_answer,
    )
    results = {
        "faithfulness": await _score(lambda: scorers.faithfulness.ascore(
            user_input=question, response=answer, retrieved_contexts=contexts)),
        "answer_relevancy": await _score(lambda: scorers.answer_relevancy.ascore(
            user_input=question, response=answer)),
    }
    if reference:
        results["context_precision"] = await _score(lambda: scorers.context_precision_with_reference.ascore(
            user_input=question, reference=reference, retrieved_contexts=contexts))
        results["context_precision"]["variant"] = "with_reference"
        results["context_recall"] = await _score(lambda: scorers.context_recall.ascore(
            user_input=question, retrieved_contexts=contexts, reference=reference))
    else:
        results["context_precision"] = await _score(lambda: scorers.context_precision_without_reference.ascore(
            user_input=question, response=answer, retrieved_contexts=contexts))
        results["context_precision"]["variant"] = "without_reference"
        results["context_recall"] = {"skipped": "no reference_answer for this sample"}
    return results


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    summary = {}
    for metric in METRICS:
        results = [row["metrics"][metric] for row in rows]
        scores = [result["score"] for result in results if "score" in result]
        summary[metric] = {
            "mean": round(mean(scores), 4) if scores else None,
            "scored": len(scores),
            "skipped": sum("skipped" in result for result in results),
            "errors": sum("error" in result for result in results),
        }
    return summary


def evaluate(samples: list[RagEvalSample], scorers: Scorers) -> dict[str, Any]:
    rows = []
    for sample in samples:
        metrics = asyncio.run(score_sample(sample, scorers))
        rows.append({"sample_id": sample.sample_id, "claim_id": sample.claim_id, "policy_no": sample.policy_no,
                     "has_reference": bool(sample.reference_answer), "metrics": metrics})
    return {
        "evaluated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "samples": len(samples),
        "summary": summarize(rows),
        "results": rows,
    }


def csv_cell(result: dict[str, Any]) -> Any:
    if "score" in result:
        return result["score"]
    return "skipped" if "skipped" in result else "error"


def write_report(report: dict[str, Any], out_dir: Path = RESULTS_DIR) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = report["evaluated_at"].replace(":", "").replace("-", "")[:15]
    json_path = out_dir / f"ragas_{stamp}.json"
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    (out_dir / "latest.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    with (out_dir / f"ragas_{stamp}.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["sample_id", "claim_id", "policy_no", "has_reference", *METRICS])
        for row in report["results"]:
            cells = [csv_cell(row["metrics"][metric]) for metric in METRICS]
            writer.writerow([row["sample_id"], row["claim_id"], row["policy_no"], row["has_reference"], *cells])
    return json_path


def push_scores_to_langsmith(report: dict[str, Any]) -> int:
    """Attach scores as feedback on each claim's LangSmith root run. Returns the number sent."""
    from app.observability import tracing

    client = tracing.get_client()
    if client is None:
        return 0
    try:
        # LangSmith requires the project (session) id for run feedback.
        project_id = client.read_project(project_name=get_tracer_project()).id
    except Exception:
        logger.warning("LangSmith project not found; Ragas feedback not sent", exc_info=True)
        return 0
    sent = 0
    for row in report["results"]:
        run_id = tracing.claim_trace_id(row["claim_id"]) if row["claim_id"] else None
        if not run_id:
            continue
        for metric, result in row["metrics"].items():
            if "score" not in result:
                continue
            try:
                client.create_feedback(run_id=run_id, trace_id=run_id, session_id=project_id,
                                       key=f"ragas_{metric}", score=result["score"], comment=result.get("variant"))
                sent += 1
            except Exception:
                logger.warning("Could not send Ragas score to LangSmith", exc_info=True)
    tracing.flush()
    return sent


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--out", type=Path, default=RESULTS_DIR)
    parser.add_argument("--push-langsmith", action="store_true",
                        help="attach scores as feedback on the claims' LangSmith traces")
    args = parser.parse_args(argv)

    try:
        samples = load_dataset(args.dataset)
        scorers = build_scorers()
    except (DatasetError, RuntimeError) as error:
        print(f"Ragas evaluation not run: {error}", file=sys.stderr)
        return 1

    report = evaluate(samples, scorers)
    path = write_report(report, args.out)
    print(json.dumps(report["summary"], indent=2))
    print(f"Report: {path}")
    if args.push_langsmith:
        print(f"LangSmith feedback sent: {push_scores_to_langsmith(report)}")
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    sys.exit(main())
