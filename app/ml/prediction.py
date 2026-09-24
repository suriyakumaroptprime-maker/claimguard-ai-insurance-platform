"""Load the trained claim investigation model and predict with it."""

import time
from functools import cache
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

from app.ml.feature_engineering import FEATURE_COLUMNS
from app.observability import metrics

MODEL_FILE = Path(__file__).resolve().parent / "artifacts" / "claim_investigation_model.joblib"
MODEL_TARGET = "investigation_required"
DECISION_THRESHOLD = 0.5  # same as model.predict() used in training evaluation


class ModelError(Exception):
    """The model could not be loaded or could not produce a prediction."""


@cache
def load_model() -> Any:
    try:
        model = joblib.load(MODEL_FILE)
    except Exception as error:  # unpickling can raise many error types
        metrics.ml_model_error("load")
        raise ModelError("Model could not be loaded.") from error

    if list(getattr(model, "feature_names_in_", [])) != FEATURE_COLUMNS:
        metrics.ml_model_error("feature_mismatch")
        raise ModelError("Model features do not match the feature engineering.")
    return model


def predict_probability(model: Any, features: pd.DataFrame) -> float:
    started = time.perf_counter()
    try:
        probability = float(model.predict_proba(features)[0, 1])
    except Exception as error:  # estimator errors vary by model type
        metrics.ml_model_error("predict")
        raise ModelError("Model prediction failed.") from error
    finally:
        metrics.ml_prediction_latency(time.perf_counter() - started)

    if not 0.0 <= probability <= 1.0:
        metrics.ml_model_error("invalid_output")
        raise ModelError("Model returned an invalid probability.")
    return probability


def model_info(model: Any | None) -> dict[str, Any]:
    estimator = model.steps[-1][1] if model is not None and hasattr(model, "steps") else model
    return {
        "artifact": MODEL_FILE.name,
        "estimator": type(estimator).__name__ if estimator is not None else None,
        "target": MODEL_TARGET,
        "decision_threshold": DECISION_THRESHOLD,
    }
