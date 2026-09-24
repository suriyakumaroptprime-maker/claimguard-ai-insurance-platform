"""LLM semantic extraction of claim facts from raw document text."""

from pydantic import BaseModel, Field

from app.services.llm import parse_structured

COMMON_FIELDS = (
    "claimant_name",
    "policy_no",
    "incident_date",
    "incident_location",
    "incident_description",
    "claimed_amount",
    "document_date",
    "document_reference_no",
)

FIELDS_BY_INSURANCE_TYPE: dict[str, tuple[str, ...]] = {
    "MOTOR": COMMON_FIELDS + (
        "vehicle_registration_no",
        "vehicle_make_model",
        "driver_name",
        "driving_license_no",
        "police_report_no",
        "garage_name",
        "repair_estimate_amount",
    ),
    "HOME": COMMON_FIELDS + (
        "property_address",
        "cause_of_loss",
        "damaged_items",
        "police_report_no",
        "repair_estimate_amount",
    ),
    "TRAVEL": COMMON_FIELDS + (
        "passenger_name",
        "passport_no",
        "trip_start_date",
        "trip_end_date",
        "destination",
        "carrier_name",
        "booking_reference",
        "travel_incident_type",
    ),
    "HEALTH": COMMON_FIELDS + (
        "patient_name",
        "hospital_name",
        "doctor_name",
        "admission_date",
        "discharge_date",
        "diagnosis",
        "treatment",
        "bill_amount",
    ),
}

DOCUMENT_TYPES = (
    "claim_form",
    "police_report",
    "repair_estimate",
    "invoice",
    "vehicle_registration",
    "driving_license",
    "fire_brigade_report",
    "boarding_pass",
    "flight_cancellation_notice",
    "baggage_irregularity_report",
    "discharge_summary",
    "hospital_bill",
    "prescription",
    "lab_report",
    "other",
)


class LlmField(BaseModel):
    name: str = Field(description="Canonical field name from the allowed list.")
    value: str = Field(description="Normalized value. Obvious OCR mistakes may be corrected.")
    evidence: str = Field(description="Exact text copied verbatim from the document that supports the value.")
    confidence: float = Field(description="Confidence in this value, from 0.0 to 1.0.")


class DocumentExtraction(BaseModel):
    document_type: str = Field(description="One of the allowed document types.")
    confidence: float = Field(description="Overall extraction confidence, from 0.0 to 1.0.")
    fields: list[LlmField]


def build_system_prompt(insurance_type: str) -> str:
    field_names = ", ".join(FIELDS_BY_INSURANCE_TYPE[insurance_type])
    document_types = ", ".join(DOCUMENT_TYPES)
    return f"""You extract facts from a {insurance_type} insurance claim document.
The text may come from OCR and can contain spelling mistakes, broken lines and
unusual layouts. Documents use different labels for the same fact; map each fact
to the canonical field name it means.

Allowed document types: {document_types}
Allowed field names: {field_names}

Rules:
- Only extract values that are stated in the document. Never guess or invent values.
- Omit a field entirely when the document does not state it.
- You may correct obvious OCR mistakes in a value (e.g. "0ct" -> "Oct", "l0,000" -> "10,000").
- evidence must be copied verbatim from the document text, including any OCR mistakes.
- Do not assess coverage, fraud, payable amount, approval or rejection."""


def extract_fields(raw_text: str, insurance_type: str) -> DocumentExtraction:
    return parse_structured(
        system=build_system_prompt(insurance_type),
        user_content=f"<document>\n{raw_text}\n</document>",
        output_format=DocumentExtraction,
    )
