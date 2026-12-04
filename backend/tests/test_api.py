import json

from core import api, cache, config, pipeline, storage


def call(method, path, body=None, token=None, **query):
    headers = {"authorization": f"Bearer {token}"} if token else {}
    resp = api.dispatch(api.Request(method, path, {k: str(v) for k, v in query.items()}, headers,
                                    json.dumps(body).encode() if body is not None else b""))
    return resp, (json.loads(resp.encoded()) if resp.encoded() else None)


def register(email="ada@example.com", password="Secret123"):
    return call("POST", "/api/auth/register", {"name": "Ada Lovelace", "email": email, "password": password})


def test_register_login_and_me():
    resp, body = register()
    assert resp.status == 201 and body["user"]["name"] == "Ada Lovelace"
    assert register()[0].status == 409
    assert call("POST", "/api/auth/login", {"email": "ADA@example.com ", "password": "wrong1234"})[0].status == 401
    resp, body = call("POST", "/api/auth/login", {"email": "ada@example.com", "password": "Secret123"})
    assert resp.status == 200
    resp, me = call("GET", "/api/auth/me", token=body["token"])
    assert me["user"]["email"] == "ada@example.com"


def test_password_and_pii_never_stored_in_clear():
    register()
    raw = (storage.doc_store().root / "users.json").read_text()
    assert "Secret123" not in raw
    assert "ada@example.com" not in raw and "Ada Lovelace" not in raw
    doc = list(json.loads(raw).values())[0]
    assert doc["password_hash"].startswith("$2b$12$")


def test_weak_password_rejected():
    resp, body = register(password="short")
    assert resp.status == 400


def test_data_endpoints_require_login():
    for path in ("insights", "recipes", "clusters", "status", "diets"):
        assert call("GET", f"/api/{path}")[0].status == 401
    assert call("GET", "/api/insights", token="garbage")[0].status == 401


def test_recipes_filter_search_and_paginate(v1_bytes):
    pipeline.process_dataset(v1_bytes)
    token = register()[1]["token"]

    resp, page1 = call("GET", "/api/recipes", token=token, page=1, page_size=10)
    assert resp.status == 200 and len(page1["items"]) == 10 and page1["has_next"]
    resp, page2 = call("GET", "/api/recipes", token=token, page=2, page_size=10)
    assert {r["id"] for r in page1["items"]}.isdisjoint({r["id"] for r in page2["items"]})

    _, keto = call("GET", "/api/recipes", token=token, diet="keto", page_size=100)
    assert keto["total"] > 0 and all(r["diet_type"] == "keto" for r in keto["items"])

    _, found = call("GET", "/api/recipes", token=token, q="salmon bowl", page_size=100)
    assert found["total"] > 0
    assert all("salmon" in r["recipe_name"].lower() and "bowl" in r["recipe_name"].lower()
               for r in found["items"])

    _, last = call("GET", "/api/recipes", token=token, page=9999, page_size=10)
    assert last["page"] == last["total_pages"] and not last["has_next"]

    _, sorted_ = call("GET", "/api/recipes", token=token, sort="protein_desc", page_size=20)
    proteins = [r["protein"] for r in sorted_["items"]]
    assert proteins == sorted(proteins, reverse=True)


def test_insights_served_from_cache_without_reprocessing(v1_bytes):
    pipeline.process_dataset(v1_bytes)
    token = register()[1]["token"]
    r1, b1 = call("GET", "/api/insights", token=token)
    r2, b2 = call("GET", "/api/insights", token=token)
    assert r1.headers["X-Cache"] == "MISS" and r2.headers["X-Cache"] == "HIT"
    assert b1["bar"] == b2["bar"]
    assert pipeline.get_state()["processed_count"] == 1


def test_new_version_is_picked_up(v1_bytes, v2_bytes):
    pipeline.process_dataset(v1_bytes)
    token = register()[1]["token"]
    _, before = call("GET", "/api/insights", token=token)
    pipeline.process_dataset(v2_bytes)
    cache.clear()  # in Azure this happens after MEMORY_CACHE_TTL_SECONDS
    _, after = call("GET", "/api/insights", token=token)
    assert before["version"] != after["version"]


def test_oauth_user_upsert_links_by_email():
    from core import users
    register()
    doc = users.upsert_oauth_user("github", "12345", "Ada GH", "ada@example.com")
    assert set(doc["providers"]) == {"password", "github"}
    doc2 = users.upsert_oauth_user("google", "g-1", "New Person", "")
    assert doc2["providers"] == ["google"]


def test_oauth_state_and_callback_guard(monkeypatch):
    monkeypatch.setenv("GITHUB_CLIENT_ID", "cid")
    monkeypatch.setenv("GITHUB_CLIENT_SECRET", "secret")
    resp, _ = call("GET", "/api/auth/github/login", nonce="abc")
    assert resp.status == 302 and resp.headers["Location"].startswith("https://github.com/login/oauth/authorize")
    resp, _ = call("GET", "/api/auth/github/callback", code="x", state="forged")
    assert "error=invalid_state" in resp.headers["Location"]


def test_oauth_callback_success(monkeypatch):
    from core import oauth, security
    monkeypatch.setenv("GITHUB_CLIENT_ID", "cid")
    monkeypatch.setenv("GITHUB_CLIENT_SECRET", "secret")
    monkeypatch.setattr(oauth, "exchange_code",
                        lambda p, c: {"id": "99", "name": "Octo Cat", "email": "octo@example.com"})
    state = security.issue_state("github", "nonce1")
    resp, _ = call("GET", "/api/auth/github/callback", code="good", state=state)
    loc = resp.headers["Location"]
    assert "token=" in loc and "nonce=nonce1" in loc
    token = loc.split("token=")[1].split("&")[0]
    _, me = call("GET", "/api/auth/me", token=token)
    assert me["user"]["name"] == "Octo Cat" and me["provider"] == "github"
