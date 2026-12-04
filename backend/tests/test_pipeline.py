import json

import pandas as pd

from core import analytics, cleaning, config, pipeline, storage


def test_cleaning_handles_messy_rows(v1_bytes):
    df = cleaning.clean_csv_bytes(v1_bytes)
    assert set(df["diet_type"]) == {"paleo", "vegan", "keto", "mediterranean", "dash"}
    assert df[["protein", "carbs", "fat"]].isna().sum().sum() == 0
    assert not df.duplicated(subset=["diet_type", "recipe_name", "cuisine_type"]).any()
    assert (df["recipe_name"] == df["recipe_name"].str.strip()).all()
    assert "calories" in df.columns


def test_insights_shape(v1_bytes):
    ins = analytics.compute_insights(cleaning.clean_csv_bytes(v1_bytes))
    assert len(ins["bar"]["labels"]) == 5 == len(ins["bar"]["protein"])
    assert sum(ins["pie"]["counts"]) == ins["summary"]["total_recipes"]
    assert len(ins["heatmap"]["matrix"]) == 4
    assert len(ins["clusters"]) == 3
    json.dumps(ins)  # must be JSON serialisable for Cosmos


def test_processing_happens_once_per_version(v1_bytes, v2_bytes):
    first = pipeline.process_dataset(v1_bytes)
    assert first["action"] == "processed"
    again = pipeline.process_dataset(v1_bytes)          # same file re-delivered
    assert again["action"] == "skipped"
    second = pipeline.process_dataset(v2_bytes)         # file updated
    assert second["action"] == "processed"
    state = pipeline.get_state()
    assert state["processed_count"] == 2 and state["skipped_count"] == 1
    clean, _ = storage.blob_store().read(config.DATASET_CONTAINER, config.CLEAN_BLOB)
    assert len(pd.read_csv(__import__("io").BytesIO(clean))) == state["rows_clean"]
    doc = storage.doc_store().get(config.CACHE_CONTAINER, pipeline.INSIGHTS_ID)
    assert doc["version"] == state["version"]
