"""Agent 2: Document Understanding Agent.

Extracts factual claim information from submitted documents:
PDF/image -> text extraction -> OCR fallback -> LLM semantic extraction.
Does not decide coverage, fraud, payable amount, approval or rejection.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.services.llm import LlmError
from app.agents.llm_extraction import (
    FIELDS_BY_INSURANCE_TYPE,
    DocumentExtraction,
    LlmField,
    extract_fields,
)
from app.workflow.state import ClaimDetails, ClaimField, ClaimState, ExtractedDocument
from app.services.text_extraction import DocumentReadError, ExtractedText, extract_text

TextExtractor = Callable[[Path], ExtractedText]
FieldExtractor = Callable[[str, str], DocumentExtraction]


def document_agent(
    state: ClaimState,
    text_extractor: TextExtractor = extract_text,
    field_extractor: FieldExtractor = extract_fields,
) -> ClaimState:
    """Return extracted_documents and claim_details for the shared state."""
    insurance_type = get_insurance_type(state.get("policy"))
    records = [
        process_document(document, insurance_type, text_extractor, field_extractor)
        for document in state.get("documents") or []
    ]
    return {
        "extracted_documents": records,
        "claim_details": build_claim_details(insurance_type, records),
    }


def get_insurance_type(policy: dict[str, Any] | None) -> str | None:
    insurance_type = (policy or {}).get("insurance_type_code")
    return insurance_type if insurance_type in FIELDS_BY_INSURANCE_TYPE else None


def process_document(
    document: Any,
    insurance_type: str | None,
    text_extractor: TextExtractor,
    field_extractor: FieldExtractor,
) -> ExtractedDocument:
    if not isinstance(document, str) or not document.strip():
        return failed_record(str(document), "Invalid document path.")
    path = Path(document)

    if insurance_type is None:
        return failed_record(path.name, "Policy insurance type is missing or unsupported.")

    try:
        extracted = text_extractor(path)
    except DocumentReadError as error:
        return failed_record(path.name, str(error))

    try:
        extraction = field_extractor(extracted.text, insurance_type)
    except LlmError as error:
        return failed_record(path.name, str(error), extracted)

    fields = supported_fields(extraction.fields, extracted.text, insurance_type)
    return {
        "file_name": path.name,
        "document_type": extraction.document_type,
        "extraction_method": extracted.method,
        "raw_text": extracted.text,
        "fields": {f.name: {"value": f.value, "confidence": clamp(f.confidence)} for f in fields},
        "evidence": {f.name: f.evidence for f in fields},
        "confidence": clamp(extraction.confidence),
        "error": None,
    }


def failed_record(
    file_name: str, error: str, extracted: ExtractedText | None = None
) -> ExtractedDocument:
    return {
        "file_name": file_name,
        "document_type": "unknown",
        "extraction_method": extracted.method if extracted else None,
        "raw_text": extracted.text if extracted else "",
        "fields": {},
        "evidence": {},
        "confidence": 0.0,
        "error": error,
    }


def supported_fields(fields: list[LlmField], raw_text: str, insurance_type: str) -> list[LlmField]:
    """Keep allowed, non-empty fields whose evidence appears in the raw text.

    If the LLM returns the same field twice, the most confident one is kept.
    """
    allowed = FIELDS_BY_INSURANCE_TYPE[insurance_type]
    best: dict[str, LlmField] = {}
    for field in fields:
        if field.name not in allowed or not field.value.strip():
            continue
        if not evidence_in_text(field.evidence, raw_text):
            continue
        if field.name not in best or field.confidence > best[field.name].confidence:
            best[field.name] = field
    return list(best.values())


def evidence_in_text(evidence: str, raw_text: str) -> bool:
    return bool(evidence.strip()) and normalize(evidence) in normalize(raw_text)


def normalize(text: str) -> str:
    return " ".join(text.split()).casefold()


def clamp(confidence: float) -> float:
    return min(max(confidence, 0.0), 1.0)


def build_claim_details(insurance_type: str | None, records: list[ExtractedDocument]) -> ClaimDetails:
    """Merge document fields into one canonical view, keeping the most confident value."""
    fields: dict[str, ClaimField] = {}
    for record in records:
        for name, field in record["fields"].items():
            if name in fields and fields[name]["confidence"] >= field["confidence"]:
                continue
            fields[name] = {
                "value": field["value"],
                "confidence": field["confidence"],
                "source_file": record["file_name"],
                "evidence": record["evidence"][name],
            }
    return {"insurance_type": insurance_type, "fields": fields}
