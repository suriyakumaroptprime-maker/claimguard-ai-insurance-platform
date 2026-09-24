"""Build the RAG evaluation dataset from processed claims (read-only).

For each finished claim, the question is rebuilt with Agent 3's own query builder,
context is retrieved again with the production pgvector retriever (same query,
same top_k), and the generated answer is Agent 3's saved assessment.

    uv run python -m app.rag.evaluation.build_dataset --limit 20
"""

import argparse
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.services.database import get_connection
from app.agents.policy_verification import build_claim_summary
from app.rag.evaluation.dataset import (
    DEFAULT_DATASET,
    DEFAULT_REFERENCES,
    RagEvalSample,
    load_references,
    save_dataset,
)
from app.rag.retrieval import retrieve_policy_chunks

logger = logging.getLogger(__name__)

FINISHED_CLAIMS_SQL = """
    SELECT claim_id, policy_no, state
    FROM claim_workflows
    WHERE workflow_status <> 'RUNNING' AND state ? 'policy_verification'
    ORDER BY created_at DESC
    LIMIT %s
"""

Retriever = Callable[[str, str], list[dict[str, Any]]]


def answer_text(verification: dict[str, Any]) -> str:
    """Agent 3's structured assessment as a plain-text answer."""
    parts = [f"Coverage decision: {verification.get('status')}."]
    if verification.get("coverage_type"):
        parts.append(f"Coverage type: {verification['coverage_type']}.")
    if verification.get("covered_items"):
        parts.append(f"Covered items: {', '.join(verification['covered_items'])}.")
    parts.append(f"Exclusions triggered: {', '.join(verification.get('exclusions_triggered') or []) or 'none'}.")
    if verification.get("coverage_limit"):
        parts.append(f"Coverage limit: {verification['coverage_limit']}.")
    return " ".join(parts)


def sample_from_claim(
    claim_id: str, policy_no: str, state: dict[str, Any], retrieve: Retriever, references: dict[str, str]
) -> RagEvalSample | None:
    verification = state.get("policy_verification") or {}
    if verification.get("error"):
        return None  # no LLM answer was produced (retrieval or LLM failure)
    question = build_claim_summary(state.get("claim_details"), state.get("extracted_documents"))
    if not question:
        return None
    chunks = retrieve(policy_no, question)
    if not chunks:
        return None
    fields = (state.get("claim_details") or {}).get("fields") or {}
    return RagEvalSample(
        sample_id=f"claim-{claim_id}",
        question=question,
        retrieved_context=[chunk["content"] for chunk in chunks],
        generated_answer=answer_text(verification),
        claim_details={name: str(item.get("value")) for name, item in fields.items()},
        reference_answer=references.get(claim_id),
        policy_no=policy_no,
        claim_id=claim_id,
    )


def build_samples(limit: int, retrieve: Retriever = retrieve_policy_chunks,
                  references_path: Path = DEFAULT_REFERENCES) -> list[RagEvalSample]:
    references = load_references(references_path)
    with get_connection() as connection:
        records = connection.execute(FINISHED_CLAIMS_SQL, (limit,)).fetchall()
    samples = []
    for record in records:
        sample = sample_from_claim(str(record["claim_id"]), record["policy_no"], record["state"], retrieve, references)
        if sample:
            samples.append(sample)
    return samples


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--out", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--references", type=Path, default=DEFAULT_REFERENCES)
    args = parser.parse_args()

    samples = build_samples(args.limit, references_path=args.references)
    save_dataset(samples, args.out)
    with_reference = sum(1 for sample in samples if sample.reference_answer)
    print(f"Saved {len(samples)} samples ({with_reference} with reference answers) to {args.out}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    main()
