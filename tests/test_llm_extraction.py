from unittest.mock import patch

import pytest

from app.agents.llm_extraction import (
    FIELDS_BY_INSURANCE_TYPE,
    DocumentExtraction,
    build_system_prompt,
    extract_fields,
)

EXTRACTION = DocumentExtraction(document_type="hospital_bill", confidence=0.9, fields=[])


def test_extract_fields_sends_document_with_schema() -> None:
    with patch("app.agents.llm_extraction.parse_structured", return_value=EXTRACTION) as parse:
        assert extract_fields("Hospital bill text", "HEALTH") == EXTRACTION

    kwargs = parse.call_args.kwargs
    assert kwargs["output_format"] is DocumentExtraction
    assert "Hospital bill text" in kwargs["user_content"]
    assert kwargs["system"] == build_system_prompt("HEALTH")


@pytest.mark.parametrize("insurance_type", ["MOTOR", "HOME", "TRAVEL", "HEALTH"])
def test_prompt_lists_fields_for_insurance_type(insurance_type: str) -> None:
    prompt = build_system_prompt(insurance_type)

    assert insurance_type in prompt
    for field_name in FIELDS_BY_INSURANCE_TYPE[insurance_type]:
        assert field_name in prompt
    assert "Never guess or invent values" in prompt
