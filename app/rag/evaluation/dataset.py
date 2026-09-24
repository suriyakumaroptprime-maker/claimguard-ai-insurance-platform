"""RAG evaluation dataset: one JSON object per line (JSONL)."""

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

EVALUATION_DIR = Path(__file__).resolve().parent
DEFAULT_DATASET = EVALUATION_DIR / "datasets" / "policy_verification.jsonl"
DEFAULT_REFERENCES = EVALUATION_DIR / "datasets" / "references.jsonl"


class DatasetError(ValueError):
    """The evaluation dataset is missing or malformed."""


@dataclass
class RagEvalSample:
    sample_id: str
    question: str  # Agent 3's retrieval query, built from claim_details
    retrieved_context: list[str]  # policy chunks returned by the production retriever
    generated_answer: str  # Agent 3's coverage assessment, as text
    claim_details: dict[str, str] = field(default_factory=dict)
    reference_answer: str | None = None  # human-written expected answer; enables context recall
    policy_no: str | None = None
    claim_id: str | None = None


def validate(sample: RagEvalSample, line: int) -> None:
    if not sample.question.strip():
        raise DatasetError(f"Line {line}: question is empty.")
    if not sample.generated_answer.strip():
        raise DatasetError(f"Line {line}: generated_answer is empty.")
    if not sample.retrieved_context or not all(isinstance(text, str) and text for text in sample.retrieved_context):
        raise DatasetError(f"Line {line}: retrieved_context must be a non-empty list of strings.")


def load_dataset(path: Path = DEFAULT_DATASET) -> list[RagEvalSample]:
    if not path.is_file():
        raise DatasetError(f"Dataset not found: {path}")
    samples = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
            sample = RagEvalSample(**record)
        except (json.JSONDecodeError, TypeError) as error:
            raise DatasetError(f"Line {line_number}: {error}") from error
        if sample.reference_answer is not None and not sample.reference_answer.strip():
            sample.reference_answer = None
        validate(sample, line_number)
        samples.append(sample)
    if not samples:
        raise DatasetError(f"Dataset is empty: {path}")
    return samples


def save_dataset(samples: list[RagEvalSample], path: Path = DEFAULT_DATASET) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(asdict(sample), ensure_ascii=False) + "\n" for sample in samples),
                    encoding="utf-8")


def load_references(path: Path = DEFAULT_REFERENCES) -> dict[str, str]:
    """Optional human-written answers: {"claim_id": ..., "reference_answer": ...} per line."""
    if not path.is_file():
        return {}
    references = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            record = json.loads(line)
            if record.get("reference_answer"):
                references[str(record["claim_id"])] = record["reference_answer"]
    return references
