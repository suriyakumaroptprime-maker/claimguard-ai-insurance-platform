from pathlib import Path
from unittest.mock import MagicMock

from app.agents.document_extraction import document_agent
from app.services.llm import LlmError
from app.agents.llm_extraction import DocumentExtraction, LlmField
from app.services.text_extraction import DocumentReadError, ExtractedText

RAW_TEXT = "FIR No: 123/2026\nDate of acc1dent: 12 0ct 2026\nVehicle Reg: KA01AB1234"
MOTOR_POLICY = {"policy_no": "MOTOR-001", "insurance_type_code": "MOTOR"}
OUTPUT_KEYS = {"extracted_documents", "claim_details"}


def field(name: str, value: str, evidence: str, confidence: float = 0.9) -> LlmField:
    return LlmField(name=name, value=value, evidence=evidence, confidence=confidence)


def extraction(*fields: LlmField, document_type: str = "police_report") -> DocumentExtraction:
    return DocumentExtraction(document_type=document_type, confidence=0.85, fields=list(fields))


def run(
    documents: list,
    text: ExtractedText | Exception = ExtractedText(RAW_TEXT, "ocr"),
    llm_result: DocumentExtraction | Exception | None = None,
    policy: dict | None = MOTOR_POLICY,
) -> tuple[dict, MagicMock, MagicMock]:
    text_extractor = MagicMock(
        side_effect=text if isinstance(text, Exception) else None, return_value=text
    )
    field_extractor = MagicMock(
        side_effect=llm_result if isinstance(llm_result, Exception) else None,
        return_value=llm_result or extraction(),
    )
    state = {"customer": {"customer_id": "CUS-M001"}, "policy": policy, "documents": documents}
    result = document_agent(state, text_extractor=text_extractor, field_extractor=field_extractor)
    return result, text_extractor, field_extractor


def test_successful_extraction() -> None:
    llm_result = extraction(
        field("police_report_no", "123/2026", "FIR No: 123/2026"),
        field("incident_date", "12 Oct 2026", "Date of acc1dent: 12 0ct 2026"),
    )
    result, text_extractor, field_extractor = run(["docs/fir.pdf"], llm_result=llm_result)

    assert set(result) == OUTPUT_KEYS
    [record] = result["extracted_documents"]
    assert record == {
        "file_name": "fir.pdf",
        "document_type": "police_report",
        "extraction_method": "ocr",
        "raw_text": RAW_TEXT,
        "fields": {
            "police_report_no": {"value": "123/2026", "confidence": 0.9},
            "incident_date": {"value": "12 Oct 2026", "confidence": 0.9},
        },
        "evidence": {
            "police_report_no": "FIR No: 123/2026",
            "incident_date": "Date of acc1dent: 12 0ct 2026",
        },
        "confidence": 0.85,
        "error": None,
    }
    text_extractor.assert_called_once_with(Path("docs/fir.pdf"))
    field_extractor.assert_called_once_with(RAW_TEXT, "MOTOR")


def test_claim_details_are_canonical_with_source() -> None:
    llm_result = extraction(field("vehicle_registration_no", "KA01AB1234", "Vehicle Reg: KA01AB1234"))
    result, _, _ = run(["fir.pdf"], llm_result=llm_result)

    assert result["claim_details"] == {
        "insurance_type": "MOTOR",
        "fields": {
            "vehicle_registration_no": {
                "value": "KA01AB1234",
                "confidence": 0.9,
                "source_file": "fir.pdf",
                "evidence": "Vehicle Reg: KA01AB1234",
            }
        },
    }


def test_claim_details_keep_most_confident_value_across_documents() -> None:
    field_extractor = MagicMock(
        side_effect=[
            extraction(field("vehicle_registration_no", "KA01AB1284", "KA01AB1234", 0.6)),
            extraction(field("vehicle_registration_no", "KA01AB1234", "KA01AB1234", 0.95)),
        ]
    )
    state = {"policy": MOTOR_POLICY, "documents": ["a.pdf", "b.pdf"]}
    result = document_agent(
        state,
        text_extractor=MagicMock(return_value=ExtractedText(RAW_TEXT, "pdf_text")),
        field_extractor=field_extractor,
    )

    claim_field = result["claim_details"]["fields"]["vehicle_registration_no"]
    assert claim_field["value"] == "KA01AB1234"
    assert claim_field["source_file"] == "b.pdf"


def test_fields_without_evidence_in_raw_text_are_dropped() -> None:
    llm_result = extraction(
        field("driver_name", "Ravi Kumar", "Driver: Ravi Kumar"),  # not in raw text
        field("police_report_no", "123/2026", "fir no:   123/2026"),  # whitespace/case differ
    )
    result, _, _ = run(["fir.pdf"], llm_result=llm_result)

    assert list(result["extracted_documents"][0]["fields"]) == ["police_report_no"]


def test_fields_not_allowed_for_insurance_type_are_dropped() -> None:
    llm_result = extraction(
        field("diagnosis", "Fracture", "FIR No"),  # HEALTH field on a MOTOR claim
        field("police_report_no", "", "FIR No: 123/2026"),  # empty value
    )
    result, _, _ = run(["fir.pdf"], llm_result=llm_result)

    assert result["extracted_documents"][0]["fields"] == {}


def test_duplicate_field_keeps_most_confident() -> None:
    llm_result = extraction(
        field("police_report_no", "123/2025", "FIR No: 123/2026", 0.4),
        field("police_report_no", "123/2026", "FIR No: 123/2026", 0.9),
    )
    result, _, _ = run(["fir.pdf"], llm_result=llm_result)

    assert result["extracted_documents"][0]["fields"]["police_report_no"]["value"] == "123/2026"


def test_confidence_is_clamped() -> None:
    llm_result = extraction(field("police_report_no", "123/2026", "FIR No: 123/2026", 1.7))
    result, _, _ = run(["fir.pdf"], llm_result=llm_result)

    assert result["extracted_documents"][0]["fields"]["police_report_no"]["confidence"] == 1.0


def test_unreadable_document_is_reported() -> None:
    result, _, field_extractor = run(["photo.png"], text=DocumentReadError("OCR failed."))

    [record] = result["extracted_documents"]
    assert record["error"] == "OCR failed."
    assert record["raw_text"] == ""
    assert record["extraction_method"] is None
    field_extractor.assert_not_called()


def test_llm_failure_preserves_raw_text() -> None:
    result, _, _ = run(["fir.pdf"], llm_result=LlmError("LLM request failed."))

    [record] = result["extracted_documents"]
    assert record["error"] == "LLM request failed."
    assert record["raw_text"] == RAW_TEXT
    assert record["extraction_method"] == "ocr"
    assert record["fields"] == {}


def test_one_failed_document_does_not_stop_others() -> None:
    text_extractor = MagicMock(
        side_effect=[DocumentReadError("File not found."), ExtractedText(RAW_TEXT, "pdf_text")]
    )
    llm_result = extraction(field("police_report_no", "123/2026", "FIR No: 123/2026"))
    result = document_agent(
        {"policy": MOTOR_POLICY, "documents": ["missing.pdf", "fir.pdf"]},
        text_extractor=text_extractor,
        field_extractor=MagicMock(return_value=llm_result),
    )

    errors = [record["error"] for record in result["extracted_documents"]]
    assert errors == ["File not found.", None]
    assert result["claim_details"]["fields"]["police_report_no"]["source_file"] == "fir.pdf"


def test_invalid_document_paths() -> None:
    result, text_extractor, _ = run([None, "  ", 42])

    assert [r["error"] for r in result["extracted_documents"]] == ["Invalid document path."] * 3
    text_extractor.assert_not_called()


def test_no_documents() -> None:
    result, _, _ = run([])

    assert result == {
        "extracted_documents": [],
        "claim_details": {"insurance_type": "MOTOR", "fields": {}},
    }


def test_missing_documents_key() -> None:
    result = document_agent({"policy": MOTOR_POLICY})

    assert result["extracted_documents"] == []


def test_missing_policy_skips_processing() -> None:
    result, text_extractor, _ = run(["fir.pdf"], policy=None)

    assert result["extracted_documents"][0]["error"] == "Policy insurance type is missing or unsupported."
    assert result["claim_details"] == {"insurance_type": None, "fields": {}}
    text_extractor.assert_not_called()


def test_each_insurance_type_is_supported() -> None:
    for insurance_type in ("MOTOR", "HOME", "TRAVEL", "HEALTH"):
        result, _, field_extractor = run(
            ["doc.pdf"], policy={"insurance_type_code": insurance_type}
        )
        assert result["claim_details"]["insurance_type"] == insurance_type
        field_extractor.assert_called_once_with(RAW_TEXT, insurance_type)
