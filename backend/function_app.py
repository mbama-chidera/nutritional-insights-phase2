"""HTTP-triggered Azure Function. No storage credentials are sent to browsers."""
import json
import logging
import os
import time
from datetime import datetime, timezone
from functools import lru_cache

import azure.functions as func
from azure.identity import DefaultAzureCredential
from azure.storage.blob import BlobServiceClient
from analysis import clean_dataset, summarize

app = func.FunctionApp(http_auth_level=func.AuthLevel.ANONYMOUS)


@lru_cache(maxsize=1)
def storage():
    connection = os.getenv("DATA_STORAGE_CONNECTION_STRING")
    if connection:
        return BlobServiceClient.from_connection_string(connection)
    url = os.environ["DATA_STORAGE_ACCOUNT_URL"]
    return BlobServiceClient(url, credential=DefaultAzureCredential())


@app.route(route="insights", methods=["GET"])
def insights(req: func.HttpRequest) -> func.HttpResponse:
    started = time.perf_counter()
    request_id = __import__("uuid").uuid4().hex
    try:
        diet = req.params.get("diet", "all").strip().lower()
        search = req.params.get("search", "").strip()
        if len(search) > 100:
            raise ValueError("Search must be 100 characters or fewer")
        page = int(req.params.get("page", "1"))
        page_size = int(req.params.get("page_size", "10"))
        if page < 1 or not 1 <= page_size <= 50:
            raise ValueError("Page must be positive and page_size between 1 and 50")
    except ValueError as exc:
        return response({"error": str(exc), "request_id": request_id}, 400)
    try:
        container = os.getenv("DATA_CONTAINER", "datasets")
        blob_name = os.getenv("DATA_BLOB", "All_Diets.csv")
        downloader = storage().get_blob_client(container, blob_name).download_blob(max_concurrency=1)
        raw = downloader.readall()
        rows, imputed = clean_dataset(raw)
        result = summarize(rows, imputed, diet, search, page, page_size)
        result["metadata"] = {"execution_ms": round((time.perf_counter() - started) * 1000, 2),
                              "generated_at": datetime.now(timezone.utc).isoformat(),
                              "source": "Azure Blob Storage", "blob": blob_name,
                              "download_bytes": len(raw), "request_id": request_id}
        logging.info("Insights request %s processed %s recipes", request_id, len(rows))
        return response(result)
    except ValueError as exc:
        return response({"error": str(exc), "request_id": request_id}, 400)
    except Exception:
        logging.exception("Insights request failed: %s", request_id)
        return response({"error": "Unable to read the dataset. Check function storage configuration and access.",
                         "request_id": request_id}, 503)


@app.route(route="health", methods=["GET"])
def health(req: func.HttpRequest) -> func.HttpResponse:
    return response({"status": "ok", "service": "diet-insights"})


def response(body, status=200):
    return func.HttpResponse(json.dumps(body, allow_nan=False), status_code=status,
                             mimetype="application/json", headers={"Cache-Control": "no-store"})
