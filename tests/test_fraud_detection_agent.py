from datetime import date
from unittest.mock import MagicMock, patch

import numpy as np

from app.agents.fraud_detection import fraud_detection_agent
from app.ml.feature_engineering import FEATURE_COLUMNS
from app.ml.prediction import MODEL_FILE, ModelError, load_model, model_info

AS_OF = date(2026, 9, 23)
STATE = {
    "customer": {"customer_id": "CUS-M001", "city": "Chennai", "state": "Tamil Nadu"},
    "policy": {
        "policy_no": "MOTOR-001",
        "insurance_type_code": "MOTOR",
        "sum_insured": "₹8 lakh",
        "premium": "₹14,500",
        "policy_start_date": date(2026, 1, 1),
    },
    "claim_details": {
        "insurance_type": "MOTOR",
        "fields": {
            "claimed_amount": {"value": "₹45,000", "confidence": 0.9},
            "incident_date": {"value": "10 Sep 2026", "confidence": 0.9},
            "incident_description": {"value": "Rear collision", "confidence": 0.9},
        },
    },
    "extracted_documents": [{"document_type": "police_report", "error": None}],
}


class FakeModel:
    """Stands in for the sklearn Pipeline."""

    def __init__(self, probability: float = 0.2, error: Exception | None = None) -> None:
        self.probability = probability
        self.error = error
        self.steps = [("preprocessing", object()), ("model", MagicMock(spec=[]))]
        self.received = None

    def predict_proba(self, features):
        if self.error:
            raise self.error
        self.received = features
        return np.array([[1 - self.probability, self.probability]])


def run(model: FakeModel | None = None, state: dict = STATE, loader=None) -> dict:
    model = model or FakeModel()
    return fraud_detection_agent(state, model_loader=loader or (lambda: model), as_of=AS_OF)


def test_clear() -> None:
    model = FakeModel(probability=0.2)
    result = run(model)

    assert set(result) == {"fraud_features", "fraud_detection"}
    detection = result["fraud_detection"]
    assert detection["status"] == "CLEAR"
    assert detection["investigation_required"] is False
    assert detection["probability"] == 0.2
    assert detection["error"] is None
    assert detection["model"]["artifact"] == MODEL_FILE.name
    assert detection["model"]["target"] == "investigation_required"


def test_investigation_required() -> None:
    detection = run(FakeModel(probability=0.73))["fraud_detection"]

    assert detection["status"] == "INVESTIGATION_REQUIRED"
    assert detection["investigation_required"] is True
    assert detection["probability"] == 0.73


def test_threshold_is_inclusive() -> None:
    assert run(FakeModel(probability=0.5))["fraud_detection"]["investigation_required"] is True


def test_model_receives_training_feature_columns() -> None:
    model = FakeModel()
    result = run(model)

    assert list(model.received.columns) == FEATURE_COLUMNS
    assert model.received.notna().all().all()
    features = result["fraud_features"]
    assert list(features["values"]) == FEATURE_COLUMNS
    assert features["values"]["claim_amount"] == 45000.0
    assert features["values"]["incident_type"] == "collision"
    assert "customer_age" in features["imputed_features"]
    assert features["missing_required_features"] == []


def test_model_loading_error() -> None:
    def failing_loader():
        raise ModelError("Model could not be loaded.")

    result = run(loader=failing_loader)

    detection = result["fraud_detection"]
    assert detection["status"] == "INVESTIGATION_REQUIRED"
    assert detection["probability"] is None
    assert detection["error"] == "Model could not be loaded."
    assert result["fraud_features"]["values"]  # features are still reported


def test_prediction_error() -> None:
    detection = run(FakeModel(error=ValueError("bad input")))["fraud_detection"]

    assert detection["status"] == "INVESTIGATION_REQUIRED"
    assert detection["probability"] is None
    assert detection["error"] == "Model prediction failed."


def test_invalid_probability() -> None:
    detection = run(FakeModel(probability=1.7))["fraud_detection"]

    assert detection["error"] == "Model returned an invalid probability."
    assert detection["probability"] is None


def test_missing_required_features_skip_model() -> None:
    state = STATE | {"claim_details": {"insurance_type": "MOTOR", "fields": {}}}
    loader = MagicMock()
    result = run(state=state, loader=loader)

    assert result["fraud_detection"]["status"] == "INVESTIGATION_REQUIRED"
    assert result["fraud_detection"]["error"] == "Missing required features: claim_amount."
    assert result["fraud_features"]["missing_required_features"] == ["claim_amount"]
    loader.assert_not_called()


def test_empty_state() -> None:
    result = run(state={}, loader=MagicMock())

    assert result["fraud_features"]["missing_required_features"] == ["insurance_type", "claim_amount"]
    assert result["fraud_detection"]["investigation_required"] is True


def test_invalid_values_are_reported() -> None:
    fields = STATE["claim_details"]["fields"] | {"incident_date": {"value": "01 Dec 2026"}}
    state = STATE | {"claim_details": {"insurance_type": "MOTOR", "fields": fields}}

    result = run(state=state)

    assert result["fraud_features"]["invalid_features"] == ["claim_submission_delay_days"]
    assert "claim_submission_delay_days" in result["fraud_features"]["imputed_features"]


def test_load_model_rejects_feature_mismatch() -> None:
    load_model.cache_clear()
    wrong_model = MagicMock(feature_names_in_=["claim_amount"])
    with patch("app.ml.prediction.joblib.load", return_value=wrong_model):
        try:
            load_model()
        except ModelError as error:
            assert "do not match" in str(error)
        else:
            raise AssertionError("ModelError not raised")
    load_model.cache_clear()


def test_load_model_file_error() -> None:
    load_model.cache_clear()
    with patch("app.ml.prediction.joblib.load", side_effect=FileNotFoundError("missing")):
        try:
            load_model()
        except ModelError as error:
            assert str(error) == "Model could not be loaded."
        else:
            raise AssertionError("ModelError not raised")
    load_model.cache_clear()


def test_trained_artifact_features_match_training() -> None:
    """The real artifact (read-only) must expect exactly the engineered features."""
    load_model.cache_clear()
    model = load_model()

    assert list(model.feature_names_in_) == FEATURE_COLUMNS
    assert model_info(model)["estimator"] == "LogisticRegression"
    load_model.cache_clear()
