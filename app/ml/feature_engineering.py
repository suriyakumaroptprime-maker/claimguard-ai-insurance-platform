"""Deterministic feature engineering for the claim investigation model.

Reproduces training preprocessing:
  raw claim columns -> preprocessing.create_features() -> training imputation.
Raw values that cannot be derived from the shared state are left missing and
filled with the same insurance-type values used in training.
"""

import contextlib
import io
import json
import re
from dataclasses import dataclass, field
from datetime import date
from functools import cache
from pathlib import Path
from typing import Any

import pandas as pd
from dateutil import parser as date_parser

from app.workflow.state import ClaimDetails, ExtractedDocument
from app.ml.preprocessing import create_features

IMPUTATION_FILE = Path(__file__).resolve().parent / "artifacts" / "imputation_values.json"

# Model input columns, in training order (claims_ml_ready.csv without the target).
FEATURE_COLUMNS = [
    "insurance_type", "customer_age", "city", "state", "policy_tenure_months",
    "previous_claim_count", "days_since_last_claim", "claim_submission_delay_days",
    "claim_amount", "sum_insured", "claim_to_sum_insured_ratio", "premium_amount",
    "incident_type", "incident_severity", "document_count", "required_document_count",
    "documents_complete_flag", "police_report_available", "policy_recent_flag",
    "high_claim_ratio_flag", "vehicle_age_years", "repair_estimate", "property_age_years",
    "property_value", "trip_duration_days", "baggage_loss_flag", "hospitalization_days",
    "pre_existing_condition_flag", "missing_document_count", "document_completion_ratio",
    "policy_tenure_years", "claims_per_policy_year", "claim_delay_high_flag",
    "repair_to_claim_ratio", "claim_to_property_value_ratio", "claim_per_trip_day",
    "claim_per_hospital_day",
]
CATEGORICAL_COLUMNS = ["insurance_type", "city", "state", "incident_type", "incident_severity"]
REQUIRED_RAW_FEATURES = ["insurance_type", "claim_amount"]

# Unseen categories are ignored by the trained OneHotEncoder(handle_unknown="ignore").
UNKNOWN_CATEGORY = "unknown"

# Flag rules found in the training data (they match 100% of rows).
POLICY_RECENT_MAX_MONTHS = 3
HIGH_CLAIM_RATIO_THRESHOLD = 0.6

# Training incident categories, matched by keywords in the extracted claim text.
# Order matters: the first matching category wins.
INCIDENT_KEYWORDS: dict[str, dict[str, tuple[str, ...]]] = {
    "MOTOR": {
        "theft": ("theft", "stolen"),
        "fire": ("fire", "burn"),
        "glass_damage": ("glass", "windshield", "windscreen"),
        "natural_disaster": ("flood", "storm", "cyclone", "earthquake", "landslide", "hail"),
        "collision": ("collision", "collided", "accident", "crash", "hit"),
    },
    "HOME": {
        "theft": ("theft", "burglary", "stolen"),
        "fire": ("fire",),
        "flood": ("flood",),
        "storm_damage": ("storm", "cyclone", "lightning", "hail"),
        "accidental_damage": ("accident", "broke", "broken"),
    },
    "TRAVEL": {
        "baggage_loss": ("baggage", "luggage"),
        "passport_loss": ("passport",),
        "trip_cancellation": ("cancel",),
        "trip_delay": ("delay",),
        "medical": ("medical", "hospital", "illness", "injury"),
    },
    "HEALTH": {
        "critical_illness": ("critical", "cancer", "stroke", "cardiac", "heart attack"),
        "surgery": ("surgery", "surgical", "operation"),
        "day_care": ("day care", "daycare", "dialysis", "chemotherapy"),
        "accident": ("accident", "injury", "fracture"),
        "hospitalization": ("hospital", "admitted", "admission"),
    },
}
INCIDENT_TEXT_FIELDS = (
    "travel_incident_type", "cause_of_loss", "diagnosis", "treatment", "incident_description",
)

AMOUNT_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
AMOUNT_MULTIPLIERS = {"crore": 10_000_000, "lakh": 100_000, "lac": 100_000}


@dataclass
class RawFeatures:
    values: dict[str, Any]
    invalid: list[str] = field(default_factory=list)


# ------------------------------------------------------------------
# Value parsing
# ------------------------------------------------------------------

def parse_amount(text: Any) -> float | None:
    """Parse amounts like '₹45,000', 'Rs 1.5 lakh' or '₹1 crore'."""
    if isinstance(text, (int, float)) and not isinstance(text, bool):
        return float(text)
    if not isinstance(text, str):
        return None
    match = AMOUNT_NUMBER.search(text)
    if not match:
        return None
    amount = float(match.group().replace(",", ""))
    lowered = text.lower()
    for word, multiplier in AMOUNT_MULTIPLIERS.items():
        if word in lowered:
            return amount * multiplier
    return amount


def parse_date(value: Any) -> date | None:
    if isinstance(value, date):
        return value
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        pass  # not ISO; documents usually write day first, e.g. 05/03/2026
    try:
        return date_parser.parse(value, dayfirst=True).date()
    except (ValueError, OverflowError):
        return None


def months_between(start: date, end: date) -> int:
    months = (end.year - start.year) * 12 + (end.month - start.month)
    return months - 1 if end.day < start.day else months


def classify_incident(insurance_type: str, claim_fields: dict[str, Any]) -> str | None:
    text = " ".join(
        str(claim_fields[name]["value"]) for name in INCIDENT_TEXT_FIELDS if name in claim_fields
    ).lower()
    for incident_type, keywords in INCIDENT_KEYWORDS[insurance_type].items():
        if any(keyword in text for keyword in keywords):
            return incident_type
    return None


# ------------------------------------------------------------------
# Raw training columns from shared state
# ------------------------------------------------------------------

def build_raw_features(
    customer: dict[str, Any] | None,
    policy: dict[str, Any] | None,
    claim_details: ClaimDetails | None,
    extracted_documents: list[ExtractedDocument] | None,
    as_of: date,
) -> RawFeatures:
    customer = customer or {}
    policy = policy or {}
    claim_fields = (claim_details or {}).get("fields") or {}
    documents = [doc for doc in extracted_documents or [] if not doc.get("error")]
    raw = RawFeatures(values={})

    def claim_value(name: str) -> Any:
        return claim_fields.get(name, {}).get("value")

    def positive_amount(name: str, value: Any) -> float | None:
        amount = parse_amount(value)
        if value is not None and (amount is None or amount <= 0):
            raw.invalid.append(name)
            return None
        return amount

    def day_span(name: str, start: date | None, end: date | None) -> int | None:
        if start is None or end is None:
            return None
        if end < start:
            raw.invalid.append(name)
            return None
        return (end - start).days

    insurance_type = policy.get("insurance_type_code")
    if insurance_type not in INCIDENT_KEYWORDS:
        insurance_type = None

    incident_date = parse_date(claim_value("incident_date"))
    policy_start = parse_date(policy.get("policy_start_date"))
    tenure_months = None
    if policy_start is not None:
        tenure_months = max(months_between(policy_start, incident_date or as_of), 0)

    claim_amount = positive_amount("claim_amount", claim_value("claimed_amount"))
    sum_insured = positive_amount("sum_insured", policy.get("sum_insured"))
    ratio = round(claim_amount / sum_insured, 4) if claim_amount and sum_insured else None
    incident_type = classify_incident(insurance_type, claim_fields) if insurance_type else None

    raw.values = {
        "insurance_type": insurance_type,
        "customer_age": None,  # not stored for customers
        "city": customer.get("city"),
        "state": customer.get("state"),
        "policy_tenure_months": tenure_months,
        "previous_claim_count": None,  # no claim history available
        "days_since_last_claim": None,  # no claim history available
        "claim_submission_delay_days": day_span("claim_submission_delay_days", incident_date, as_of),
        "claim_amount": claim_amount,
        "sum_insured": sum_insured,
        "claim_to_sum_insured_ratio": ratio,
        "premium_amount": positive_amount("premium_amount", policy.get("premium")),
        "incident_type": incident_type,
        "incident_severity": None,  # not extracted from documents
        "document_count": len(documents),
        "required_document_count": None,  # not stored per policy
        "documents_complete_flag": None,  # depends on required_document_count
        "police_report_available": int(
            "police_report_no" in claim_fields
            or any(doc["document_type"] == "police_report" for doc in documents)
        ),
        "policy_recent_flag": (
            int(tenure_months <= POLICY_RECENT_MAX_MONTHS) if tenure_months is not None else None
        ),
        "high_claim_ratio_flag": int(ratio >= HIGH_CLAIM_RATIO_THRESHOLD) if ratio is not None else None,
        "vehicle_age_years": None,  # not extracted from documents
        "repair_estimate": (
            positive_amount("repair_estimate", claim_value("repair_estimate_amount"))
            if insurance_type == "MOTOR" else None
        ),
        "property_age_years": None,  # not extracted from documents
        "property_value": None,  # not extracted from documents
        "trip_duration_days": (
            day_span("trip_duration_days", parse_date(claim_value("trip_start_date")),
                     parse_date(claim_value("trip_end_date")))
            if insurance_type == "TRAVEL" else None
        ),
        "baggage_loss_flag": baggage_loss_flag(insurance_type, incident_type),
        "hospitalization_days": (
            day_span("hospitalization_days", parse_date(claim_value("admission_date")),
                     parse_date(claim_value("discharge_date")))
            if insurance_type == "HEALTH" else None
        ),
        # Always 0 outside HEALTH in training; not extracted for HEALTH claims.
        "pre_existing_condition_flag": None if insurance_type == "HEALTH" else 0,
    }
    return raw


def baggage_loss_flag(insurance_type: str | None, incident_type: str | None) -> int | None:
    if insurance_type != "TRAVEL":
        return 0  # always 0 outside TRAVEL in training
    if incident_type is None:
        return None
    return int(incident_type == "baggage_loss")


def missing_required_features(raw: RawFeatures) -> list[str]:
    return [name for name in REQUIRED_RAW_FEATURES if raw.values.get(name) is None]


# ------------------------------------------------------------------
# Training transformations
# ------------------------------------------------------------------

@cache
def load_imputation_values() -> dict[str, dict[str, float]]:
    spec = json.loads(IMPUTATION_FILE.read_text(encoding="utf-8"))
    return {column: entry["values"] for column, entry in spec["numerical"].items()}


def engineer_features(raw_values: dict[str, Any]) -> pd.DataFrame:
    """Apply the training create_features() to a single claim."""
    row = pd.DataFrame([raw_values])
    numerical = [column for column in row.columns if column not in CATEGORICAL_COLUMNS]
    row[numerical] = row[numerical].astype(float)
    with contextlib.redirect_stdout(io.StringIO()):  # create_features() prints progress
        return create_features(row)


def impute_features(features: pd.DataFrame, insurance_type: str) -> tuple[pd.DataFrame, list[str]]:
    imputation_values = load_imputation_values()
    features = features.copy()
    imputed: list[str] = []
    for column in FEATURE_COLUMNS:
        if pd.notna(features.at[0, column]):
            continue
        if column in CATEGORICAL_COLUMNS:
            features[column] = features[column].astype(object)
            features.at[0, column] = UNKNOWN_CATEGORY
        else:
            features.at[0, column] = imputation_values[column][insurance_type]
        imputed.append(column)
    return features[FEATURE_COLUMNS], imputed


def to_plain_dict(features: pd.DataFrame) -> dict[str, Any]:
    record = features.iloc[0].to_dict()
    return {name: value if isinstance(value, str) else float(value) for name, value in record.items()}
