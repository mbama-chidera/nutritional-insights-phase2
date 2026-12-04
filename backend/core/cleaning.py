"""Data cleaning for All_Diets.csv.

Runs only from the blob-triggered pipeline (core.pipeline), never per request.
"""
import io

import numpy as np
import pandas as pd

# Canonical column names used everywhere after cleaning.
COLUMN_MAP = {
    "diet_type": "diet_type",
    "recipe_name": "recipe_name",
    "cuisine_type": "cuisine_type",
    "protein(g)": "protein",
    "carbs(g)": "carbs",
    "fat(g)": "fat",
    "extraction_day": "extraction_day",
    "extraction_time": "extraction_time",
}
MACROS = ["protein", "carbs", "fat"]
REQUIRED = ["diet_type", "recipe_name"] + MACROS


def _normalise_header(name: str) -> str:
    return str(name).strip().lower().replace(" ", "_")


def clean_dataframe(raw: pd.DataFrame) -> pd.DataFrame:
    """Phase 1 cleaning (data_analysis.clean_data) + Phase 3 extras, with snake_case columns."""
    try:
        from data_analysis import clean_data as phase1_clean
        raw, _report = phase1_clean(raw)
    except (ImportError, ValueError):
        pass  # fall back to the generic steps below (e.g. slightly different headers)
    df = raw.copy()
    df.columns = [COLUMN_MAP.get(_normalise_header(c), _normalise_header(c)) for c in df.columns]
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"Dataset is missing required columns: {missing}")
    if "cuisine_type" not in df.columns:
        df["cuisine_type"] = "unknown"

    # Text columns: trim whitespace, normalise case for categorical fields.
    df["recipe_name"] = df["recipe_name"].astype("string").str.strip()
    df["diet_type"] = df["diet_type"].astype("string").str.strip().str.lower()
    df["cuisine_type"] = df["cuisine_type"].astype("string").str.strip().str.lower().fillna("unknown")
    df = df[df["recipe_name"].notna() & (df["recipe_name"] != "")]
    df = df[df["diet_type"].notna() & (df["diet_type"] != "")]

    # Numeric columns: coerce bad values to NaN, drop impossible negatives.
    for col in MACROS:
        df[col] = pd.to_numeric(df[col], errors="coerce")
        df.loc[df[col] < 0, col] = np.nan

    # Fill missing macros with the mean of the same diet type (fallback: global mean).
    for col in MACROS:
        df[col] = df[col].fillna(df.groupby("diet_type")[col].transform("mean"))
        df[col] = df[col].fillna(df[col].mean()).fillna(0.0)

    df = df.drop_duplicates(subset=["diet_type", "recipe_name", "cuisine_type"], keep="first")

    # Derived metrics.
    df["calories"] = (4 * df["protein"] + 4 * df["carbs"] + 9 * df["fat"]).round(1)
    df["protein_to_carbs_ratio"] = (df["protein"] / df["carbs"].replace(0, np.nan)).round(3)
    df["carbs_to_fat_ratio"] = (df["carbs"] / df["fat"].replace(0, np.nan)).round(3)
    for col in MACROS:
        df[col] = df[col].round(2)

    keep = ["diet_type", "recipe_name", "cuisine_type"] + MACROS + [
        "calories", "protein_to_carbs_ratio", "carbs_to_fat_ratio"]
    df = df[keep].reset_index(drop=True)
    df.insert(0, "id", range(1, len(df) + 1))
    return df


def clean_csv_bytes(content: bytes) -> pd.DataFrame:
    raw = pd.read_csv(io.BytesIO(content))
    return clean_dataframe(raw)


def dataframe_to_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8")


def read_clean_csv(content: bytes) -> pd.DataFrame:
    df = pd.read_csv(io.BytesIO(content))
    for col in ("diet_type", "recipe_name", "cuisine_type"):
        df[col] = df[col].astype(str)
    return df
