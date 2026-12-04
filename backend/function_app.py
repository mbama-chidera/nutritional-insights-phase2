"""Azure Functions entry point (Python v2 programming model).

* ``process_dataset`` - Blob trigger on datasets/All_Diets.csv. Cleans the data
  and calculates every chart result ONCE per file change, saving the cleaned CSV
  to blob storage and the results to Cosmos DB.
* HTTP functions - auth (email/password + OAuth) and read-only data APIs that are
  served from the in-memory cache / Cosmos DB, never by re-cleaning the CSV.
"""
import logging

import azure.functions as func

from core import api, config, pipeline

app = func.FunctionApp(http_auth_level=func.AuthLevel.ANONYMOUS)


# ------------------------------------------------------------ blob trigger
# Flex Consumption (recommended) needs the Event Grid source; the classic
# Consumption/Premium plans can use the default polling source. Set
# BLOB_TRIGGER_SOURCE=LogsAndContainerScan in App Settings to switch.
_SOURCE = (func.BlobSource.LOGS_AND_CONTAINER_SCAN
           if config.env("BLOB_TRIGGER_SOURCE", "EventGrid") == "LogsAndContainerScan"
           else func.BlobSource.EVENT_GRID)


@app.blob_trigger(arg_name="blob",
                  path=f"{config.DATASET_CONTAINER}/{config.DATASET_BLOB}",
                  connection=config.DATA_CONNECTION_SETTING,
                  source=_SOURCE)
def process_dataset(blob: func.InputStream):
    logging.info("Blob trigger fired for %s (%s bytes)", blob.name, blob.length)
    result = pipeline.process_dataset(blob.read(), source=f"blob-trigger:{blob.name}")
    logging.info("Pipeline result: %s", result)


# ---------------------------------------------------------- HTTP functions
def _to_func_response(resp: api.Response) -> func.HttpResponse:
    headers = dict(resp.headers)
    mimetype = headers.pop("Content-Type", "application/json")
    return func.HttpResponse(body=resp.encoded(), status_code=resp.status,
                             headers=headers, mimetype=mimetype)


def _handle(req: func.HttpRequest, path: str) -> func.HttpResponse:
    request = api.Request(
        method=req.method,
        path=path,
        query={k: v for k, v in req.params.items()},
        headers={k.lower(): v for k, v in req.headers.items()},
        body=req.get_body() or b"",
    )
    return _to_func_response(api.dispatch(request))


@app.route(route="auth/register", methods=["POST"])
def auth_register(req: func.HttpRequest) -> func.HttpResponse:
    return _handle(req, "auth/register")


@app.route(route="auth/login", methods=["POST"])
def auth_login(req: func.HttpRequest) -> func.HttpResponse:
    return _handle(req, "auth/login")


@app.route(route="auth/me", methods=["GET"])
def auth_me(req: func.HttpRequest) -> func.HttpResponse:
    return _handle(req, "auth/me")


@app.route(route="auth/providers", methods=["GET"])
def auth_providers(req: func.HttpRequest) -> func.HttpResponse:
    return _handle(req, "auth/providers")


@app.route(route="auth/{provider:alpha}/login", methods=["GET"])
def oauth_login(req: func.HttpRequest) -> func.HttpResponse:
    return _handle(req, f"auth/{req.route_params.get('provider')}/login")


@app.route(route="auth/{provider:alpha}/callback", methods=["GET"])
def oauth_callback(req: func.HttpRequest) -> func.HttpResponse:
    return _handle(req, f"auth/{req.route_params.get('provider')}/callback")


@app.route(route="insights", methods=["GET"])
def get_insights(req: func.HttpRequest) -> func.HttpResponse:
    return _handle(req, "insights")


@app.route(route="recipes", methods=["GET"])
def get_recipes(req: func.HttpRequest) -> func.HttpResponse:
    return _handle(req, "recipes")


@app.route(route="clusters", methods=["GET"])
def get_clusters(req: func.HttpRequest) -> func.HttpResponse:
    return _handle(req, "clusters")


@app.route(route="diets", methods=["GET"])
def get_diets(req: func.HttpRequest) -> func.HttpResponse:
    return _handle(req, "diets")


@app.route(route="status", methods=["GET"])
def get_status(req: func.HttpRequest) -> func.HttpResponse:
    return _handle(req, "status")


@app.route(route="health", methods=["GET"])
def health(req: func.HttpRequest) -> func.HttpResponse:
    return _handle(req, "health")
