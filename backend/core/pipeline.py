"""Blob-triggered processing: clean once + calculate once per dataset version.

Called by the ``process_dataset`` blob trigger in function_app.py whenever
datasets/All_Diets.csv is created or overwritten. A SHA-256 of the file content
is compared with the last processed version so that duplicate trigger
deliveries (or re-uploading identical content) never redo the work.
"""
import hashlib
import logging
import time
from datetime import datetime, timezone

from . import analytics, cleaning, config, storage

STATE_ID = "dataset_state"
INSIGHTS_ID = "insights"
MAX_RUN_HISTORY = 25

log = logging.getLogger("pipeline")


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get_state():
    return storage.doc_store().get(config.CACHE_CONTAINER, STATE_ID) or {
        "id": STATE_ID, "version": None, "runs": [], "processed_count": 0, "skipped_count": 0}


def _record(state, entry):
    state["runs"] = ([entry] + state.get("runs", []))[:MAX_RUN_HISTORY]
    storage.doc_store().upsert(config.CACHE_CONTAINER, state)


def process_dataset(content: bytes, source: str = "blob-trigger", force: bool = False) -> dict:
    started = time.perf_counter()
    version = hashlib.sha256(content).hexdigest()
    state = get_state()

    if state.get("version") == version and not force:
        state["skipped_count"] = state.get("skipped_count", 0) + 1
        entry = {"at": _now(), "action": "skipped", "reason": "content unchanged",
                 "version": version[:12], "source": source}
        _record(state, entry)
        log.info("Dataset unchanged (%s); skipping cleaning and calculation", version[:12])
        return entry

    # 1) Data cleaning -> cleaned CSV saved back to blob storage.
    t0 = time.perf_counter()
    df = cleaning.clean_csv_bytes(content)
    storage.blob_store().write(config.DATASET_CONTAINER, config.CLEAN_BLOB,
                               cleaning.dataframe_to_csv_bytes(df))
    clean_ms = (time.perf_counter() - t0) * 1000

    # 2) Result calculation -> one document in the database.
    t1 = time.perf_counter()
    insights = analytics.compute_insights(df)
    calc_ms = (time.perf_counter() - t1) * 1000
    insights.update({"id": INSIGHTS_ID, "version": version, "computed_at": _now()})
    storage.doc_store().upsert(config.CACHE_CONTAINER, insights)

    raw_rows = content.count(b"\n") - 1 if content else 0
    state.update({
        "version": version,
        "processed_at": _now(),
        "processed_count": state.get("processed_count", 0) + 1,
        "rows_raw": max(raw_rows, 0),
        "rows_clean": int(len(df)),
    })
    entry = {"at": _now(), "action": "processed", "version": version[:12], "source": source,
             "rows_raw": state["rows_raw"], "rows_clean": state["rows_clean"],
             "clean_ms": round(clean_ms, 1), "calc_ms": round(calc_ms, 1),
             "total_ms": round((time.perf_counter() - started) * 1000, 1)}
    _record(state, entry)
    log.info("Processed dataset %s: %s", version[:12], entry)
    return entry
