from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.ml.feature_engineering import (
    FEATURE_COLUMNS,
    UNKNOWN_CATEGORY,
    build_raw_features,
    classify_incident,
    engineer_features,
    impute_features,
    load_imputation_values,
    missing_required_features,
    months_between,
    parse_amount,
    parse_date,
    to_plain_dict,
)

ML_DIR = Path(__file__).resolve().parent.parent / "app" / "ml" / "training"
AS_OF = date(2026, 9, 23)

CUSTOMER = {"customer_id": "CUS-M001", "city": "Chennai", "state": "Tamil Nadu"}
MOTOR_POLICY = {
    "policy_no": "MOTOR-001",
    "insurance_type_code": "MOTOR",
    "sum_insured": "₹8 lakh",
    "premium": "₹14,500",
    "policy_start_date": date(2026, 1, 1),
}


def claim(**values: str) -> dict:
    return {
        "insurance_type": "MOTOR",
        "fields": {name: {"value": value, "confidence": 0.9} for name, value in values.items()},
    }


def raw_for(claim_details: dict, policy: dict = MOTOR_POLICY, documents: list | None = None):
    return build_raw_features(CUSTOMER, policy, claim_details, documents or [], AS_OF)


# ------------------------------------------------------------------
# Training reproduction
# ------------------------------------------------------------------

def test_feature_pipeline_reproduces_training_dataset() -> None:
    raw = pd.read_csv(ML_DIR / "claimguard_synthetic_claims_100k.csv", nrows=400)
    expected = pd.read_csv(ML_DIR / "claims_ml_ready.csv", nrows=400)
    raw = raw.drop(columns=["claim_id", "customer_id", "claim_status", "investigation_required"])

    for index, row in raw.iterrows():
        values = {k: (None if pd.isna(v) else v) for k, v in row.to_dict().items()}
        features, _ = impute_features(engineer_features(values), values["insurance_type"])
        actual = features.iloc[0]
        wanted = expected.iloc[index]
        for column in FEATURE_COLUMNS:
            if isinstance(wanted[column], str):
                assert actual[column] == wanted[column], (index, column)
            else:
                assert np.isclose(actual[column], wanted[column], rtol=1e-12, atol=0), (index, column)


def test_imputation_values_cover_every_numerical_feature() -> None:
    values = load_imputation_values()
    numerical = [c for c in FEATURE_COLUMNS if c not in
                 ("insurance_type", "city", "state", "incident_type", "incident_severity")]

    assert sorted(values) == sorted(numerical)
    assert all(set(v) == {"HOME", "MOTOR", "TRAVEL", "HEALTH"} for v in values.values())


# ------------------------------------------------------------------
# Parsing
# ------------------------------------------------------------------

@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("₹45,000", 45000.0),
        ("Rs. 12,500.50", 12500.5),
        ("₹8 lakh", 800000.0),
        ("1.5 Lakh", 150000.0),
        ("₹1 crore", 10000000.0),
        (3000, 3000.0),
        ("not stated", None),
        (None, None),
    ],
)
def test_parse_amount(text, expected) -> None:
    assert parse_amount(text) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("12 Oct 2026", date(2026, 10, 12)),
        ("05/03/2026", date(2026, 3, 5)),  # day first
        ("2026-03-05", date(2026, 3, 5)),
        (date(2026, 1, 1), date(2026, 1, 1)),
        ("yesterday-ish", None),
        ("", None),
        (None, None),
    ],
)
def test_parse_date(value, expected) -> None:
    assert parse_date(value) == expected


def test_months_between() -> None:
    assert months_between(date(2026, 1, 15), date(2026, 3, 14)) == 1
    assert months_between(date(2026, 1, 15), date(2026, 3, 15)) == 2


@pytest.mark.parametrize(
    ("insurance_type", "fields", "expected"),
    [
        ("MOTOR", {"incident_description": "Car was stolen from parking"}, "theft"),
        ("MOTOR", {"incident_description": "Rear collision at a signal"}, "collision"),
        ("HOME", {"cause_of_loss": "Short circuit fire in kitchen"}, "fire"),
        ("TRAVEL", {"travel_incident_type": "Checked luggage lost"}, "baggage_loss"),
        ("HEALTH", {"diagnosis": "Appendicitis", "treatment": "Laparoscopic surgery"}, "surgery"),
        ("HEALTH", {"incident_description": "no keywords here"}, None),
    ],
)
def test_classify_incident(insurance_type, fields, expected) -> None:
    claim_fields = {name: {"value": value} for name, value in fields.items()}
    assert classify_incident(insurance_type, claim_fields) == expected


# ------------------------------------------------------------------
# Raw features from shared state
# ------------------------------------------------------------------

def test_motor_raw_features() -> None:
    documents = [{"document_type": "police_report", "error": None},
                 {"document_type": "repair_estimate", "error": None},
                 {"document_type": "unknown", "error": "OCR failed."}]
    raw = raw_for(
        claim(incident_date="10 Sep 2026", claimed_amount="₹45,000",
              repair_estimate_amount="₹40,000", incident_description="collision"),
        documents=documents,
    )

    values = raw.values
    assert values["insurance_type"] == "MOTOR"
    assert values["city"] == "Chennai" and values["state"] == "Tamil Nadu"
    assert values["policy_tenure_months"] == 8
    assert values["policy_recent_flag"] == 0
    assert values["claim_submission_delay_days"] == 13
    assert values["claim_amount"] == 45000.0
    assert values["sum_insured"] == 800000.0
    assert values["claim_to_sum_insured_ratio"] == round(45000 / 800000, 4)
    assert values["high_claim_ratio_flag"] == 0
    assert values["premium_amount"] == 14500.0
    assert values["incident_type"] == "collision"
    assert values["document_count"] == 2
    assert values["police_report_available"] == 1
    assert values["repair_estimate"] == 40000.0
    assert values["trip_duration_days"] is None
    assert values["baggage_loss_flag"] == 0
    assert values["pre_existing_condition_flag"] == 0
    assert raw.invalid == []
    assert set(values) <= set(FEATURE_COLUMNS)


def test_travel_and_health_day_spans() -> None:
    travel = raw_for(
        claim(claimed_amount="20,000", trip_start_date="01 Aug 2026", trip_end_date="11 Aug 2026",
              travel_incident_type="baggage delayed and lost"),
        policy=MOTOR_POLICY | {"insurance_type_code": "TRAVEL"},
    )
    assert travel.values["trip_duration_days"] == 10
    assert travel.values["baggage_loss_flag"] == 1

    health = raw_for(
        claim(claimed_amount="90,000", admission_date="01 Aug 2026", discharge_date="04 Aug 2026"),
        policy=MOTOR_POLICY | {"insurance_type_code": "HEALTH"},
    )
    assert health.values["hospitalization_days"] == 3
    assert health.values["pre_existing_condition_flag"] is None
    assert health.values["repair_estimate"] is None


def test_high_claim_ratio_and_recent_policy_flags() -> None:
    raw = raw_for(
        claim(incident_date="10 Feb 2026", claimed_amount="₹5 lakh"),
        policy=MOTOR_POLICY | {"policy_start_date": date(2026, 1, 1)},
    )

    assert raw.values["claim_to_sum_insured_ratio"] == 0.625
    assert raw.values["high_claim_ratio_flag"] == 1
    assert raw.values["policy_recent_flag"] == 1


def test_invalid_values_are_reported_and_left_missing() -> None:
    raw = raw_for(
        claim(claimed_amount="unknown", incident_date="10 Oct 2026",  # after as_of date
              trip_start_date="10 Aug 2026", trip_end_date="01 Aug 2026"),
        policy=MOTOR_POLICY | {"insurance_type_code": "TRAVEL", "premium": "-"},
    )

    assert raw.values["claim_amount"] is None
    assert raw.values["claim_submission_delay_days"] is None
    assert raw.values["trip_duration_days"] is None
    assert raw.values["premium_amount"] is None
    assert sorted(raw.invalid) == sorted(
        ["claim_amount", "claim_submission_delay_days", "premium_amount", "trip_duration_days"]
    )


def test_missing_required_features() -> None:
    assert missing_required_features(raw_for(claim())) == ["claim_amount"]
    assert missing_required_features(
        raw_for(claim(claimed_amount="1000"), policy={"insurance_type_code": "LIFE"})
    ) == ["insurance_type"]
    assert missing_required_features(build_raw_features(None, None, None, None, AS_OF)) == [
        "insurance_type", "claim_amount"
    ]


def test_missing_values_are_imputed_with_training_values() -> None:
    raw = raw_for(claim(claimed_amount="₹45,000"))
    features, imputed = impute_features(engineer_features(raw.values), "MOTOR")
    imputation_values = load_imputation_values()

    assert list(features.columns) == FEATURE_COLUMNS
    assert features.notna().all().all()
    assert features.at[0, "customer_age"] == imputation_values["customer_age"]["MOTOR"]
    assert features.at[0, "incident_type"] == UNKNOWN_CATEGORY
    assert features.at[0, "incident_severity"] == UNKNOWN_CATEGORY
    assert {"customer_age", "incident_type", "incident_severity", "vehicle_age_years"} <= set(imputed)
    assert "claim_amount" not in imputed

    values = to_plain_dict(features)
    assert values["claim_amount"] == 45000.0 and values["insurance_type"] == "MOTOR"
