"""Save the missing-value imputation used in training as a JSON artifact.

preprocessing.impute_missing_values() fills numerical columns with the
mean (median when outliers exist) of the claim's insurance_type, falling back
to the overall value. Those values were not saved, so this script recomputes
them with the same functions and rules for use at prediction time.

Run from the project root:
    uv run python -m app.ml.training.build_imputation_values
"""

import json
from pathlib import Path

import pandas as pd

from app.ml.preprocessing import (
    GROUP_COLUMN,
    TARGET_COLUMN,
    create_features,
    has_outliers,
)

ML_DIR = Path(__file__).resolve().parent
RAW_DATA_FILE = ML_DIR / "claimguard_synthetic_claims_100k.csv"
OUTPUT_FILE = ML_DIR.parent / "artifacts" / "imputation_values.json"


def column_imputation(df: pd.DataFrame, column: str) -> dict:
    method = "median" if has_outliers(df[column]) else "mean"
    group_values = df.groupby(GROUP_COLUMN)[column].agg(method)

    # Same order as training: fill by group first, then compute the fallback.
    filled = df[column].fillna(df[GROUP_COLUMN].map(group_values))
    fallback = filled.agg(method)

    values = {
        insurance_type: float(value) if pd.notna(value) else float(fallback)
        for insurance_type, value in group_values.items()
    }
    return {"method": method, "values": values}


def build_imputation_values(raw: pd.DataFrame) -> dict:
    df = create_features(raw)
    numerical_columns = [
        column for column in df.select_dtypes(include="number").columns if column != TARGET_COLUMN
    ]
    return {
        "source": RAW_DATA_FILE.name,
        "group_column": GROUP_COLUMN,
        "numerical": {column: column_imputation(df, column) for column in numerical_columns},
    }


if __name__ == "__main__":
    values = build_imputation_values(pd.read_csv(RAW_DATA_FILE))
    OUTPUT_FILE.write_text(json.dumps(values, indent=2), encoding="utf-8")
    print(f"Saved {OUTPUT_FILE}")
