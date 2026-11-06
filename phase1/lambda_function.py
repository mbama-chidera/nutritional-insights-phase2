"""Task 3: manually invoked local serverless function using Azurite and JSON."""
import argparse
from datetime import datetime
from functools import lru_cache
import io
import json
import os
from pathlib import Path
import numpy as np
import pandas as pd
from azure.storage.blob import BlobServiceClient

# Public Azurite development credential; never use this for a real storage account.
AZURITE_CONNECTION = (
    "DefaultEndpointsProtocol=http;AccountName=devstoreaccount1;"
    "AccountKey=Eby8vdM02xNOcqFlqUwJPLlmEtlCDXJ1OUzFT50uSRZ6IFsuFq2UVErCz4I6tq/K1SZFPTOtr/KBHBeksoGMGw==;"
    "BlobEndpoint=http://127.0.0.1:10000/devstoreaccount1;"
)
MACROS = ["Protein(g)", "Carbs(g)", "Fat(g)"]


@lru_cache(maxsize=1)
def blob_service():
    """Reuse the SDK connection pool within one warm worker process.

    Restart the worker when changing its storage configuration.
    """
    return BlobServiceClient.from_connection_string(
        os.environ.get("AZURE_STORAGE_CONNECTION_STRING", AZURITE_CONNECTION),
        api_version="2023-11-03",
    )


def process_nutritional_data_from_azurite(container="datasets", blob="All_Diets.csv", output=Path("simulated_nosql/results.json")):
    print("TASK 3: LOCAL SERVERLESS FUNCTION |", datetime.now().astimezone().isoformat(timespec="seconds"))
    client = blob_service().get_blob_client(container, blob)
    data = client.download_blob().readall()
    print(f"Downloaded {len(data):,} bytes from Azurite: {container}/{blob}")
    df = pd.read_csv(io.BytesIO(data), usecols=lambda name: name.strip() in {"Diet_type", *MACROS})
    df.columns = df.columns.str.strip()
    required = ["Diet_type", *MACROS]
    missing = set(required) - set(df.columns)
    if missing:
        raise ValueError(f"Missing columns: {sorted(missing)}")
    df["Diet_type"] = df["Diet_type"].astype("string").str.strip().str.lower().replace("", pd.NA).fillna("unknown")
    for col in MACROS:
        df[col] = pd.to_numeric(df[col], errors="coerce")
        df.loc[~np.isfinite(df[col]) | (df[col] < 0), col] = np.nan
    missing_counts = df[MACROS].isna().sum()
    means = df[MACROS].mean()
    if means.isna().any():
        raise ValueError("Cannot impute a column with no valid macronutrients.")
    df[MACROS] = df[MACROS].fillna(means)
    averages = df.groupby("Diet_type", sort=True)[MACROS].mean()
    records = averages.reset_index().to_dict(orient="records")
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(".tmp")
    temporary.write_text(json.dumps(records, indent=2, allow_nan=False), encoding="utf-8")
    temporary.replace(output)
    print(f"Processed {len(df):,} recipes; invalid/missing values imputed: {int(missing_counts.sum())}")
    print(averages.round(2).to_string())
    print(f"Saved {len(records)} diet documents to simulated NoSQL: {output.resolve()}")
    print("SUCCESS: Azurite download, calculation and JSON persistence completed.")
    return records


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--container", default="datasets")
    parser.add_argument("--blob", default="All_Diets.csv")
    parser.add_argument("--output", type=Path, default=Path("simulated_nosql/results.json"))
    args = parser.parse_args()
    process_nutritional_data_from_azurite(args.container, args.blob, args.output)
