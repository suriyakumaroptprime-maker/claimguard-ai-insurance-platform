"""Agent 4: Fraud Detection Agent.

Builds the trained model's features deterministically and predicts whether the
claim needs additional investigation. The prediction is a screening signal, not
a finding that fraud occurred. Does not decide coverage, payout, approval or
rejection, and does not set the workflow status.
"""

import logging
from collections.abc import Callable
from datetime import date
from typing import Any

import pandas as pd

from app.ml.feature_engineering import (
    build_raw_features,
    engineer_features,
    impute_features,
    missing_required_features,
    to_plain_dict,
)
from app.ml.prediction import (
    DECISION_THRESHOLD,
    ModelError,
    load_model,
    model_info,
    predict_probability,
)
from app.workflow.state import ClaimState, FraudDetection, FraudFeatures

logger = logging.getLogger(__name__)

ModelLoader = Callable[[], Any]


def fraud_detection_agent(
    state: ClaimState,
    model_loader: ModelLoader = load_model,
    as_of: date | None = None,
) -> ClaimState:
    """Return fraud_features and fraud_detection for the shared state."""
    raw = build_raw_features(
        state.get("customer"),
        state.get("policy"),
        state.get("claim_details"),
        state.get("extracted_documents"),
        as_of or date.today(),
    )
    missing_required = missing_required_features(raw)
    if missing_required:
        features: FraudFeatures = {
            "values": {},
            "imputed_features": [],
            "invalid_features": raw.invalid,
            "missing_required_features": missing_required,
        }
        return {
            "fraud_features": features,
            "fraud_detection": needs_review(f"Missing required features: {', '.join(missing_required)}."),
        }

    model_features, imputed = impute_features(
        engineer_features(raw.values), raw.values["insurance_type"]
    )
    features = {
        "values": to_plain_dict(model_features),
        "imputed_features": imputed,
        "invalid_features": raw.invalid,
        "missing_required_features": [],
    }
    return {"fraud_features": features, "fraud_detection": predict(model_features, model_loader)}


def predict(model_features: pd.DataFrame, model_loader: ModelLoader) -> FraudDetection:
    try:
        model = model_loader()
        probability = predict_probability(model, model_features)
    except ModelError as error:
        logger.exception("Investigation model failed")
        return needs_review(str(error))

    investigation_required = probability >= DECISION_THRESHOLD
    return {
        "status": "INVESTIGATION_REQUIRED" if investigation_required else "CLEAR",
        "investigation_required": investigation_required,
        "probability": round(probability, 4),
        "model": model_info(model),
        "error": None,
    }


def needs_review(error: str) -> FraudDetection:
    """No model prediction was possible, so the claim cannot be screened as CLEAR."""
    return {
        "status": "INVESTIGATION_REQUIRED",
        "investigation_required": True,
        "probability": None,
        "model": model_info(None),
        "error": error,
    }
