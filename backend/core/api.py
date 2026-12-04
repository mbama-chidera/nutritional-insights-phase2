"""HTTP API, independent of the hosting framework.

``function_app.py`` (Azure Functions) and ``dev_server.py`` (local) both turn
their native request into ``Request`` and return ``Response`` from here.
"""
import json
import logging
import math
import time
from dataclasses import dataclass, field
from urllib.parse import urlencode

from . import cache, cleaning, config, oauth, pipeline, security, storage, users

log = logging.getLogger("api")


@dataclass
class Request:
    method: str
    path: str
    query: dict = field(default_factory=dict)
    headers: dict = field(default_factory=dict)   # lower-case keys
    body: bytes = b""

    def json(self):
        try:
            return json.loads(self.body or b"{}")
        except ValueError:
            return {}


@dataclass
class Response:
    status: int = 200
    body: object = None
    headers: dict = field(default_factory=dict)

    def encoded(self) -> bytes:
        if self.body is None:
            return b""
        if isinstance(self.body, (bytes, bytearray)):
            return bytes(self.body)
        return json.dumps(self.body, default=str).encode("utf-8")


SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
}


def _json(status, body, **extra_headers):
    headers = {"Content-Type": "application/json", **SECURITY_HEADERS, **extra_headers}
    return Response(status, body, headers)


def _error(status, message):
    return _json(status, {"error": message})


def _redirect(url):
    return Response(302, None, {"Location": url, **SECURITY_HEADERS})


# ------------------------------------------------------------------- auth
def _current_user(req: Request):
    auth = req.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        return None
    return security.verify_token(auth[7:].strip())


def require_auth(handler):
    def wrapper(req: Request):
        claims = _current_user(req)
        if not claims:
            return _error(401, "Authentication required.")
        return handler(req, claims)
    wrapper.__name__ = handler.__name__
    return wrapper


def _session(doc, provider):
    profile = users.public_profile(doc)
    return {"token": security.issue_token(doc["id"], profile["name"], provider), "user": profile}


def register(req: Request):
    data = req.json()
    try:
        doc = users.register(data.get("name"), data.get("email"), data.get("password"))
    except users.AuthError as e:
        return _error(e.status, str(e))
    return _json(201, _session(doc, "password"))


def login(req: Request):
    data = req.json()
    try:
        doc = users.login(data.get("email"), data.get("password"))
    except users.AuthError as e:
        return _error(e.status, str(e))
    return _json(200, _session(doc, "password"))


@require_auth
def me(req, claims):
    doc = users.get_user(claims["sub"])
    if not doc:
        return _error(401, "Account no longer exists.")
    return _json(200, {"user": users.public_profile(doc), "provider": claims.get("prv")})


def providers(req):
    return _json(200, {"providers": oauth.enabled_providers()})


def oauth_login(req: Request, provider: str):
    if provider not in oauth.enabled_providers():
        return _error(404, f"{provider} login is not configured.")
    nonce = (req.query.get("nonce") or "")[:64]
    if not nonce:
        return _error(400, "Missing nonce.")
    return _redirect(oauth.authorize_url(provider, security.issue_state(provider, nonce)))


def oauth_callback(req: Request, provider: str):
    front = config.frontend_url()
    if provider not in oauth.enabled_providers():
        return _redirect(front + "/#" + urlencode({"error": "provider_not_configured"}))
    if req.query.get("error"):
        return _redirect(front + "/#" + urlencode({"error": req.query["error"][:100]}))
    state = security.verify_state(req.query.get("state", ""), provider)
    if not state or not req.query.get("code"):
        return _redirect(front + "/#" + urlencode({"error": "invalid_state"}))
    try:
        profile = oauth.exchange_code(provider, req.query["code"])
        doc = users.upsert_oauth_user(provider, profile["id"], profile["name"], profile["email"])
    except Exception:  # noqa: BLE001 - never leak provider errors to the browser
        log.exception("OAuth callback failed for %s", provider)
        return _redirect(front + "/#" + urlencode({"error": "oauth_failed"}))
    session = _session(doc, provider)
    # Token goes in the URL fragment (never sent to servers / logs); the nonce lets
    # the SPA check that this login was started by the same browser tab.
    return _redirect(front + "/#" + urlencode({"token": session["token"], "nonce": state["nonce"]}))


# --------------------------------------------------------------- data access
def _current_version():
    """Dataset version, re-read from the DB at most every MEMORY_CACHE_TTL_SECONDS."""
    state = cache.get("state")
    if state is None:
        state = pipeline.get_state()
        cache.put("state", state, config.MEMORY_CACHE_TTL_SECONDS)
    return state


def _load_insights():
    """Returns (insights, source) where source is 'memory' or 'database'."""
    version = _current_version().get("version")
    if not version:
        return None, None
    key = f"insights:{version}"
    hit = cache.get(key)
    if hit is not None:
        return hit, "memory"
    doc = storage.doc_store().get(config.CACHE_CONTAINER, pipeline.INSIGHTS_ID)
    if doc:
        cache.put(key, doc, 3600)
    return doc, "database"


def _load_recipes():
    version = _current_version().get("version")
    if not version:
        return None, None
    key = f"recipes:{version}"
    hit = cache.get(key)
    if hit is not None:
        return hit, "memory"
    content, _ = storage.blob_store().read(config.DATASET_CONTAINER, config.CLEAN_BLOB)
    if content is None:
        return None, None
    df = cleaning.read_clean_csv(content)
    # Pre-build a lower-case search column once per version.
    df["_search"] = (df["recipe_name"] + " " + df["cuisine_type"] + " " + df["diet_type"]).str.lower()
    cache.put(key, df, 3600)
    return df, "blob (cleaned csv)"


def _not_ready():
    return _error(503, "The dataset has not been processed yet. Upload All_Diets.csv to the "
                       f"'{config.DATASET_CONTAINER}' container.")


def _timed(source, started):
    return {"X-Cache": "HIT" if source == "memory" else "MISS",
            "X-Data-Source": source, "X-Response-Time-ms": f"{(time.perf_counter() - started) * 1000:.2f}"}


@require_auth
def insights(req, claims):
    started = time.perf_counter()
    doc, source = _load_insights()
    if not doc:
        return _not_ready()
    body = {k: v for k, v in doc.items() if not k.startswith("_") and k != "clusters"}
    body["served_from"] = source
    return _json(200, body, **_timed(source, started))


@require_auth
def clusters(req, claims):
    started = time.perf_counter()
    doc, source = _load_insights()
    if not doc:
        return _not_ready()
    return _json(200, {"clusters": doc.get("clusters", []), "version": doc.get("version"),
                       "served_from": source}, **_timed(source, started))


@require_auth
def diets(req, claims):
    doc, source = _load_insights()
    if not doc:
        return _not_ready()
    return _json(200, {"diets": doc.get("diets", []), "cuisines": doc.get("cuisines", [])})


SORTS = {
    "name": ("recipe_name", True), "protein_desc": ("protein", False), "protein_asc": ("protein", True),
    "carbs_desc": ("carbs", False), "carbs_asc": ("carbs", True), "fat_desc": ("fat", False),
    "fat_asc": ("fat", True), "calories_desc": ("calories", False), "calories_asc": ("calories", True),
}


def _int(value, default, lo, hi):
    try:
        return max(lo, min(hi, int(value)))
    except (TypeError, ValueError):
        return default


def _float(value):
    try:
        return float(value) if value not in (None, "") else None
    except ValueError:
        return None


@require_auth
def recipes(req, claims):
    started = time.perf_counter()
    df, source = _load_recipes()
    if df is None:
        return _not_ready()
    q = req.query
    result = df
    diet = (q.get("diet") or "all").strip().lower()
    if diet != "all":
        result = result[result["diet_type"] == diet]
    cuisine = (q.get("cuisine") or "all").strip().lower()
    if cuisine != "all":
        result = result[result["cuisine_type"] == cuisine]
    keyword = (q.get("q") or "").strip().lower()[:100]
    for term in keyword.split():
        result = result[result["_search"].str.contains(term, regex=False)]
    for col in ("protein", "carbs", "fat", "calories"):
        lo, hi = _float(q.get(f"min_{col}")), _float(q.get(f"max_{col}"))
        if lo is not None:
            result = result[result[col] >= lo]
        if hi is not None:
            result = result[result[col] <= hi]

    sort_col, asc = SORTS.get(q.get("sort", "name"), SORTS["name"])
    result = result.sort_values([sort_col, "id"], ascending=[asc, True])

    page_size = _int(q.get("page_size"), 10, 1, config.MAX_PAGE_SIZE)
    total = int(len(result))
    total_pages = max(1, math.ceil(total / page_size))
    page = _int(q.get("page"), 1, 1, total_pages)
    window = result.iloc[(page - 1) * page_size: page * page_size].drop(columns=["_search"])
    items = json.loads(window.to_json(orient="records"))
    return _json(200, {"items": items, "page": page, "page_size": page_size, "total": total,
                       "total_pages": total_pages, "has_prev": page > 1, "has_next": page < total_pages,
                       "filters": {"diet": diet, "cuisine": cuisine, "q": keyword, "sort": q.get("sort", "name")}},
                 **_timed(source, started))


@require_auth
def status(req, claims):
    state = pipeline.get_state()
    return _json(200, {
        "dataset": {k: state.get(k) for k in ("version", "processed_at", "processed_count",
                                              "skipped_count", "rows_raw", "rows_clean")},
        "runs": state.get("runs", [])[:10],
        "memory_cache": dict(cache.stats),
        "security": {
            "password_storage": "bcrypt hash (cost 12), plaintext never stored",
            "pii_encryption": "Email and name encrypted with AES (Fernet) before saving",
            "database_encryption": "Azure Cosmos DB encryption at rest (always on)",
            "transport": "HTTPS only",
            "session": f"Signed JWT (HS256), expires after {config.JWT_TTL_HOURS}h",
            "oauth_providers": oauth.enabled_providers(),
        },
    })


def health(req):
    return _json(200, {"ok": True})


# ------------------------------------------------------------------- routing
ROUTES = {
    ("POST", "auth/register"): register,
    ("POST", "auth/login"): login,
    ("GET", "auth/me"): me,
    ("GET", "auth/providers"): providers,
    ("GET", "insights"): insights,
    ("GET", "clusters"): clusters,
    ("GET", "diets"): diets,
    ("GET", "recipes"): recipes,
    ("GET", "status"): status,
    ("GET", "health"): health,
}


def dispatch(req: Request) -> Response:
    path = req.path.strip("/")
    if path.startswith("api/"):
        path = path[4:]
    try:
        handler = ROUTES.get((req.method.upper(), path))
        if handler:
            return handler(req)
        parts = path.split("/")
        if len(parts) == 3 and parts[0] == "auth" and req.method.upper() == "GET":
            if parts[2] == "login":
                return oauth_login(req, parts[1])
            if parts[2] == "callback":
                return oauth_callback(req, parts[1])
        return _error(404, "Not found")
    except Exception:  # noqa: BLE001
        log.exception("Unhandled error for %s %s", req.method, req.path)
        return _error(500, "Internal server error")
