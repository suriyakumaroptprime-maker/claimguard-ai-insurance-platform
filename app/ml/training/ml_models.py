from pathlib import Path

import joblib
import pandas as pd

from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier

from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    roc_auc_score,
    average_precision_score,
)

from xgboost import XGBClassifier
from lightgbm import LGBMClassifier


# ============================================================
# FILE PATHS
# ============================================================

INPUT_FILE = Path(__file__).resolve().parent / "claims_ml_ready.csv"

MODEL_FILE = Path(__file__).resolve().parents[1] / "artifacts" / "claim_investigation_model.joblib"

RESULT_FILE = Path(__file__).resolve().parents[1] / "artifacts" / "model_comparison.csv"


# ============================================================
# CONFIGURATION
# ============================================================

TARGET_COLUMN = "investigation_required"

TEST_SIZE = 0.20

RANDOM_STATE = 42


# ============================================================
# LOAD DATA
# ============================================================

def load_data():
    """Load the prepared ML dataset."""

    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"Input file not found:\n{INPUT_FILE}"
        )

    df = pd.read_csv(INPUT_FILE)

    print("Dataset loaded")
    print(f"Rows    : {len(df):,}")
    print(f"Columns : {len(df.columns)}")

    return df


# ============================================================
# PREPARE X AND Y
# ============================================================

def prepare_data(df):
    """Separate features and target."""

    X = df.drop(columns=[TARGET_COLUMN])

    y = df[TARGET_COLUMN]

    return X, y


# ============================================================
# TRAIN / TEST SPLIT
# ============================================================

def split_data(X, y):
    """Split data before fitting preprocessing."""

    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y,
        test_size=TEST_SIZE,
        random_state=RANDOM_STATE,
        stratify=y,
    )

    print("\nData split")
    print(f"Training rows: {len(X_train):,}")
    print(f"Testing rows : {len(X_test):,}")

    return X_train, X_test, y_train, y_test


# ============================================================
# FIND COLUMN TYPES
# ============================================================

def get_column_types(X):
    """Find categorical and numerical columns."""

    categorical_columns = X.select_dtypes(
        include=["object", "string", "category"]
    ).columns.tolist()

    numerical_columns = X.select_dtypes(
        include="number"
    ).columns.tolist()

    print("\nCategorical columns:")
    print(categorical_columns)

    print("\nNumerical columns:")
    print(numerical_columns)

    return categorical_columns, numerical_columns


# ============================================================
# PREPROCESSING
# ============================================================

def create_preprocessor(
    categorical_columns,
    numerical_columns,
    scale_numbers=True,
):
    """
    Create encoding and optional scaling.

    Scaling is used for Logistic Regression.
    Tree models do not require scaling.
    """

    categorical_transformer = OneHotEncoder(
        handle_unknown="ignore"
    )

    if scale_numbers:

        numerical_transformer = StandardScaler()

    else:

        numerical_transformer = "passthrough"

    preprocessor = ColumnTransformer(
        transformers=[
            (
                "categorical",
                categorical_transformer,
                categorical_columns,
            ),
            (
                "numerical",
                numerical_transformer,
                numerical_columns,
            ),
        ]
    )

    return preprocessor


# ============================================================
# MODELS
# ============================================================

def create_models(
    categorical_columns,
    numerical_columns,
):
    """Create all models with their preprocessing."""

    models = {}

    # --------------------------------------------------------
    # Logistic Regression
    # --------------------------------------------------------

    logistic_preprocessor = create_preprocessor(
        categorical_columns,
        numerical_columns,
        scale_numbers=True,
    )

    models["Logistic Regression"] = Pipeline(
        steps=[
            (
                "preprocessing",
                logistic_preprocessor,
            ),
            (
                "model",
                LogisticRegression(
                    max_iter=1000,
                    random_state=RANDOM_STATE,
                ),
            ),
        ]
    )

    # --------------------------------------------------------
    # Random Forest
    # --------------------------------------------------------

    random_forest_preprocessor = create_preprocessor(
        categorical_columns,
        numerical_columns,
        scale_numbers=False,
    )

    models["Random Forest"] = Pipeline(
        steps=[
            (
                "preprocessing",
                random_forest_preprocessor,
            ),
            (
                "model",
                RandomForestClassifier(
                    n_estimators=200,
                    random_state=RANDOM_STATE,
                    n_jobs=-1,
                ),
            ),
        ]
    )

    # --------------------------------------------------------
    # XGBoost
    # --------------------------------------------------------

    xgboost_preprocessor = create_preprocessor(
        categorical_columns,
        numerical_columns,
        scale_numbers=False,
    )

    models["XGBoost"] = Pipeline(
        steps=[
            (
                "preprocessing",
                xgboost_preprocessor,
            ),
            (
                "model",
                XGBClassifier(
                    n_estimators=200,
                    max_depth=6,
                    learning_rate=0.05,
                    subsample=0.8,
                    colsample_bytree=0.8,
                    random_state=RANDOM_STATE,
                    eval_metric="logloss",
                    n_jobs=-1,
                ),
            ),
        ]
    )

    # --------------------------------------------------------
    # LightGBM
    # --------------------------------------------------------

    lightgbm_preprocessor = create_preprocessor(
        categorical_columns,
        numerical_columns,
        scale_numbers=False,
    )

    models["LightGBM"] = Pipeline(
        steps=[
            (
                "preprocessing",
                lightgbm_preprocessor,
            ),
            (
                "model",
                LGBMClassifier(
                    n_estimators=200,
                    learning_rate=0.05,
                    max_depth=-1,
                    random_state=RANDOM_STATE,
                    n_jobs=-1,
                    verbosity=-1,
                ),
            ),
        ]
    )

    return models


# ============================================================
# EVALUATE MODEL
# ============================================================

def evaluate_model(model, X_test, y_test):
    """Evaluate one trained model."""

    predictions = model.predict(X_test)

    probabilities = model.predict_proba(X_test)[:, 1]

    results = {
        "accuracy": accuracy_score(
            y_test,
            predictions,
        ),
        "precision": precision_score(
            y_test,
            predictions,
            zero_division=0,
        ),
        "recall": recall_score(
            y_test,
            predictions,
            zero_division=0,
        ),
        "f1": f1_score(
            y_test,
            predictions,
            zero_division=0,
        ),
        "roc_auc": roc_auc_score(
            y_test,
            probabilities,
        ),
        "pr_auc": average_precision_score(
            y_test,
            probabilities,
        ),
    }

    return results


# ============================================================
# TRAIN ALL MODELS
# ============================================================

def train_models(
    models,
    X_train,
    X_test,
    y_train,
    y_test,
):
    """Train and evaluate every model."""

    results = []

    trained_models = {}

    for model_name, model in models.items():

        print("\n" + "=" * 60)
        print(f"Training: {model_name}")
        print("=" * 60)

        model.fit(
            X_train,
            y_train,
        )

        metrics = evaluate_model(
            model,
            X_test,
            y_test,
        )

        metrics["model"] = model_name

        results.append(metrics)

        trained_models[model_name] = model

        print(
            f"Accuracy : {metrics['accuracy']:.4f}"
        )

        print(
            f"Precision: {metrics['precision']:.4f}"
        )

        print(
            f"Recall   : {metrics['recall']:.4f}"
        )

        print(
            f"F1       : {metrics['f1']:.4f}"
        )

        print(
            f"ROC-AUC  : {metrics['roc_auc']:.4f}"
        )

        print(
            f"PR-AUC   : {metrics['pr_auc']:.4f}"
        )

    results_df = pd.DataFrame(results)

    return results_df, trained_models


# ============================================================
# SAVE RESULTS
# ============================================================

def save_results(results_df):
    """Save model comparison results."""

    RESULT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    results_df = results_df[
        [
            "model",
            "accuracy",
            "precision",
            "recall",
            "f1",
            "roc_auc",
            "pr_auc",
        ]
    ]

    results_df.to_csv(
        RESULT_FILE,
        index=False,
    )

    print("\n" + "=" * 60)
    print("MODEL COMPARISON")
    print("=" * 60)

    print(
        results_df.to_string(
            index=False
        )
    )

    print(
        f"\nResults saved to:"
    )

    print(RESULT_FILE)

    return results_df


# ============================================================
# SAVE BEST MODEL
# ============================================================

def save_best_model(
    results_df,
    trained_models,
):
    """Save the model with the highest PR-AUC."""

    best_row = results_df.loc[
        results_df["pr_auc"].idxmax()
    ]

    best_model_name = best_row["model"]

    best_model = trained_models[
        best_model_name
    ]

    MODEL_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    joblib.dump(
        best_model,
        MODEL_FILE,
    )

    print("\n" + "=" * 60)
    print("SELECTED MODEL")
    print("=" * 60)

    print(
        f"\nModel: {best_model_name}"
    )

    print(
        f"PR-AUC: {best_row['pr_auc']:.4f}"
    )

    print(
        f"\nModel saved to:"
    )

    print(MODEL_FILE)


# ============================================================
# MAIN
# ============================================================

def main():

    # 1. Load prepared data
    df = load_data()

    # 2. Separate features and target
    X, y = prepare_data(df)

    # 3. Split before fitting preprocessing
    X_train, X_test, y_train, y_test = split_data(
        X,
        y,
    )

    # 4. Find column types
    categorical_columns, numerical_columns = (
        get_column_types(X_train)
    )

    # 5. Create models
    models = create_models(
        categorical_columns,
        numerical_columns,
    )

    # 6. Train and evaluate all models
    results_df, trained_models = train_models(
        models,
        X_train,
        X_test,
        y_train,
        y_test,
    )

    # 7. Save comparison
    results_df = save_results(
        results_df
    )

    # 8. Save best model
    save_best_model(
        results_df,
        trained_models,
    )

    print("\nML pipeline completed.")


# ============================================================
# RUN
# ============================================================

if __name__ == "__main__":
    main()