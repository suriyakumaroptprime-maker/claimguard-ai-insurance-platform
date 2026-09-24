from pathlib import Path

import pandas as pd


# ============================================================
# FILE PATHS
# ============================================================

INPUT_FILE = Path(__file__).resolve().parent / "training" / "claimguard_synthetic_claims_100k.csv"

OUTPUT_FILE = Path(__file__).resolve().parent / "training" / "claims_ml_ready.csv"

TARGET_COLUMN = "investigation_required"

GROUP_COLUMN = "insurance_type"


# ============================================================
# LOAD DATA
# ============================================================

def load_data():
    """Load the raw claims dataset."""

    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"Input file not found:\n{INPUT_FILE}"
        )

    print("=" * 60)
    print("CLAIMGUARD EDA & DATA PREPARATION")
    print("=" * 60)

    print("\nLoading dataset:")
    print(INPUT_FILE)

    df = pd.read_csv(INPUT_FILE)

    print(f"\nRows    : {len(df):,}")
    print(f"Columns : {len(df.columns)}")

    return df


# ============================================================
# BASIC EDA
# ============================================================

def inspect_data(df):
    """Inspect the raw dataset."""

    print("\n" + "=" * 60)
    print("DATASET INFORMATION")
    print("=" * 60)

    print("\nFirst 5 rows:")
    print(df.head())

    print("\nData types:")
    print(df.dtypes)

    print("\nMissing values:")

    missing = df.isnull().sum()

    missing = missing[missing > 0]

    if missing.empty:
        print("No missing values.")
    else:
        print(missing)

    print("\nDuplicate rows:")
    print(df.duplicated().sum())

    print("\nTarget distribution:")

    if TARGET_COLUMN in df.columns:

        print(
            df[TARGET_COLUMN].value_counts()
        )

        print("\nTarget percentage:")

        print(
            df[TARGET_COLUMN]
            .value_counts(normalize=True)
            .mul(100)
            .round(2)
        )


# ============================================================
# FEATURE ENGINEERING
# ============================================================

def create_features(df):
    """Create useful insurance claim features."""

    df = df.copy()

    print("\nCreating features...")

    # --------------------------------------------------------
    # Document features
    # --------------------------------------------------------

    df["missing_document_count"] = (
        df["required_document_count"]
        - df["document_count"]
    ).clip(lower=0)

    df["document_completion_ratio"] = (
        df["document_count"]
        / df["required_document_count"].replace(0, 1)
    ).clip(upper=1)


    # --------------------------------------------------------
    # Policy features
    # --------------------------------------------------------

    df["policy_tenure_years"] = (
        df["policy_tenure_months"] / 12
    )

    df["claims_per_policy_year"] = (
        df["previous_claim_count"]
        / df["policy_tenure_years"].clip(lower=0.1)
    )


    # --------------------------------------------------------
    # Claim delay
    # --------------------------------------------------------

    df["claim_delay_high_flag"] = (
        df["claim_submission_delay_days"] > 7
    ).astype(int)


    # --------------------------------------------------------
    # Motor insurance
    # --------------------------------------------------------

    df["repair_to_claim_ratio"] = (
        df["repair_estimate"]
        / df["claim_amount"].replace(0, 1)
    )


    # --------------------------------------------------------
    # Home insurance
    # --------------------------------------------------------

    df["claim_to_property_value_ratio"] = (
        df["claim_amount"]
        / df["property_value"].replace(0, 1)
    )


    # --------------------------------------------------------
    # Travel insurance
    # --------------------------------------------------------

    df["claim_per_trip_day"] = (
        df["claim_amount"]
        / df["trip_duration_days"].replace(0, 1)
    )


    # --------------------------------------------------------
    # Health insurance
    # --------------------------------------------------------

    df["claim_per_hospital_day"] = (
        df["claim_amount"]
        / df["hospitalization_days"].replace(0, 1)
    )

    return df


# ============================================================
# OUTLIER CHECK
# ============================================================

def has_outliers(series):
    """
    Detect meaningful outliers using the IQR method.

    Returns True when values exist outside:
        Q1 - 1.5 * IQR
        Q3 + 1.5 * IQR
    """

    series = series.dropna()

    if len(series) < 4:
        return False

    q1 = series.quantile(0.25)
    q3 = series.quantile(0.75)

    iqr = q3 - q1

    if iqr == 0:
        return False

    lower_limit = q1 - 1.5 * iqr
    upper_limit = q3 + 1.5 * iqr

    outliers = (
        (series < lower_limit)
        | (series > upper_limit)
    )

    return outliers.any()


# ============================================================
# MISSING VALUE IMPUTATION
# ============================================================

def impute_missing_values(df):
    """
    Fill missing values.

    Numerical:
        Mean when there are no significant outliers.
        Median when outliers are present.

    Categorical:
        Mode.

    Insurance-specific numerical columns:
        Impute within insurance_type first.
        Use overall value as fallback.
    """

    print("\n" + "=" * 60)
    print("MISSING VALUE HANDLING")
    print("=" * 60)

    missing_before = df.isnull().sum()

    missing_before = missing_before[
        missing_before > 0
    ]

    if missing_before.empty:
        print("\nNo missing values found.")

        return df

    print("\nMissing values before imputation:")

    print(missing_before)

    # --------------------------------------------------------
    # Numerical columns
    # --------------------------------------------------------

    numerical_columns = df.select_dtypes(
        include="number"
    ).columns.tolist()

    # Never impute the target
    if TARGET_COLUMN in numerical_columns:
        numerical_columns.remove(TARGET_COLUMN)

    print("\nNumerical imputation:")

    for column in numerical_columns:

        if df[column].isnull().sum() == 0:
            continue

        # Determine whether the column has outliers
        outliers = has_outliers(df[column])

        if outliers:
            method = "median"
        else:
            method = "mean"

        # ----------------------------------------------------
        # Impute within insurance type
        # ----------------------------------------------------

        if GROUP_COLUMN in df.columns:

            group_values = (
                df.groupby(GROUP_COLUMN)[column]
                .transform(method)
            )

            df[column] = df[column].fillna(
                group_values
            )

        # ----------------------------------------------------
        # Fallback to overall value
        # ----------------------------------------------------

        if method == "median":
            fallback_value = df[column].median()
        else:
            fallback_value = df[column].mean()

        df[column] = df[column].fillna(
            fallback_value
        )

        print(
            f"  {column:<35} -> {method}"
        )

    # --------------------------------------------------------
    # Categorical columns
    # --------------------------------------------------------

    categorical_columns = df.select_dtypes(
        include=["object", "string", "category"]
    ).columns.tolist()

    print("\nCategorical imputation:")

    for column in categorical_columns:

        missing_count = df[column].isnull().sum()

        if missing_count == 0:
            continue

        mode = df[column].mode()

        if mode.empty:
            continue

        df[column] = df[column].fillna(
            mode.iloc[0]
        )

        print(
            f"  {column:<35} -> mode"
        )

    # --------------------------------------------------------
    # Verify
    # --------------------------------------------------------

    missing_after = df.isnull().sum().sum()

    print(
        f"\nMissing values before: "
        f"{missing_before.sum():,}"
    )

    print(
        f"Missing values after : "
        f"{missing_after:,}"
    )

    if missing_after == 0:
        print(
            "✅ All missing values handled."
        )
    else:
        print(
            "⚠️ Some missing values remain."
        )

    return df


# ============================================================
# REMOVE UNNECESSARY COLUMNS
# ============================================================

def remove_unnecessary_columns(df):
    """Remove IDs and target leakage columns."""

    print("\n" + "=" * 60)
    print("REMOVING UNNECESSARY COLUMNS")
    print("=" * 60)

    columns_to_remove = [
        "claim_id",
        "customer_id",
        "claim_status",
    ]

    existing_columns = [
        column
        for column in columns_to_remove
        if column in df.columns
    ]

    df = df.drop(
        columns=existing_columns
    )

    for column in existing_columns:
        print(f"Removed: {column}")

    return df


# ============================================================
# FINAL VALIDATION
# ============================================================

def validate_data(df):
    """Perform final checks."""

    print("\n" + "=" * 60)
    print("FINAL DATA VALIDATION")
    print("=" * 60)

    # --------------------------------------------------------
    # Target
    # --------------------------------------------------------

    if TARGET_COLUMN not in df.columns:
        raise ValueError(
            f"Target column '{TARGET_COLUMN}' is missing."
        )

    # --------------------------------------------------------
    # Missing values
    # --------------------------------------------------------

    missing_count = df.isnull().sum().sum()

    print(
        f"\nMissing values : {missing_count:,}"
    )

    if missing_count != 0:
        raise ValueError(
            "Missing values still exist."
        )

    print(
        "✅ No missing values."
    )

    # --------------------------------------------------------
    # Duplicates
    # --------------------------------------------------------

    duplicate_count = df.duplicated().sum()

    print(
        f"Duplicate rows : {duplicate_count:,}"
    )

    if duplicate_count > 0:
        print(
            "⚠️ Duplicate rows detected."
        )

    # --------------------------------------------------------
    # Infinite values
    # --------------------------------------------------------

    numeric_data = df.select_dtypes(
        include="number"
    )

    infinite_count = (
        numeric_data
        .isin([float("inf"), float("-inf")])
        .sum()
        .sum()
    )

    print(
        f"Infinite values: {infinite_count:,}"
    )

    if infinite_count > 0:
        raise ValueError(
            "Infinite values exist."
        )

    print(
        "✅ No infinite values."
    )

    # --------------------------------------------------------
    # Target distribution
    # --------------------------------------------------------

    print("\nTarget distribution:")

    print(
        df[TARGET_COLUMN].value_counts()
    )

    print("\nTarget percentage:")

    print(
        df[TARGET_COLUMN]
        .value_counts(normalize=True)
        .mul(100)
        .round(2)
    )

    print(
        "\n✅ Dataset passed final validation."
    )


# ============================================================
# SAVE DATA
# ============================================================

def save_data(df):
    """Save the prepared ML dataset."""

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    df.to_csv(
        OUTPUT_FILE,
        index=False
    )

    print("\n" + "=" * 60)
    print("OUTPUT")
    print("=" * 60)

    print(
        f"\n✅ ML-ready dataset saved:"
    )

    print(
        OUTPUT_FILE
    )

    print(
        f"\nRows    : {len(df):,}"
    )

    print(
        f"Columns : {len(df.columns)}"
    )


# ============================================================
# MAIN
# ============================================================

def main():

    # 1. Load raw data
    df = load_data()

    # 2. Inspect raw data
    inspect_data(df)

    # 3. Create domain features
    df = create_features(df)

    # 4. Handle missing values
    df = impute_missing_values(df)

    # 5. Remove IDs and leakage
    df = remove_unnecessary_columns(df)

    # 6. Final validation
    validate_data(df)

    # 7. Save ML-ready data
    save_data(df)


# ============================================================
# RUN
# ============================================================

if __name__ == "__main__":
    main()