"""Third-party login (OAuth 2.0 authorization-code flow) for GitHub and Google."""
from urllib.parse import urlencode

import requests

from . import config

PROVIDERS = {
    "github": {
        "authorize_url": "https://github.com/login/oauth/authorize",
        "token_url": "https://github.com/login/oauth/access_token",
        "scope": "read:user user:email",
    },
    "google": {
        "authorize_url": "https://accounts.google.com/o/oauth2/v2/auth",
        "token_url": "https://oauth2.googleapis.com/token",
        "scope": "openid email profile",
    },
}


def _creds(provider):
    p = provider.upper()
    return config.env(f"{p}_CLIENT_ID"), config.env(f"{p}_CLIENT_SECRET")


def enabled_providers():
    return [p for p in PROVIDERS if all(_creds(p))]


def redirect_uri(provider):
    return f"{config.public_api_base()}/api/auth/{provider}/callback"


def authorize_url(provider: str, state: str) -> str:
    client_id, _ = _creds(provider)
    params = {"client_id": client_id, "redirect_uri": redirect_uri(provider),
              "scope": PROVIDERS[provider]["scope"], "state": state}
    if provider == "google":
        params.update({"response_type": "code", "prompt": "select_account"})
    return PROVIDERS[provider]["authorize_url"] + "?" + urlencode(params)


def exchange_code(provider: str, code: str) -> dict:
    """Exchange the code and return {id, name, email} from the provider."""
    client_id, client_secret = _creds(provider)
    token_resp = requests.post(
        PROVIDERS[provider]["token_url"],
        data={"client_id": client_id, "client_secret": client_secret, "code": code,
              "redirect_uri": redirect_uri(provider), "grant_type": "authorization_code"},
        headers={"Accept": "application/json"}, timeout=10)
    token_resp.raise_for_status()
    access_token = token_resp.json().get("access_token")
    if not access_token:
        raise ValueError("Provider did not return an access token")
    auth = {"Authorization": f"Bearer {access_token}", "Accept": "application/json"}

    if provider == "github":
        user = requests.get("https://api.github.com/user", headers=auth, timeout=10).json()
        email = user.get("email")
        if not email:
            emails = requests.get("https://api.github.com/user/emails", headers=auth, timeout=10).json()
            primary = [e for e in emails if isinstance(e, dict) and e.get("primary") and e.get("verified")]
            email = primary[0]["email"] if primary else ""
        return {"id": str(user["id"]), "name": user.get("name") or user.get("login"), "email": email or ""}

    info = requests.get("https://openidconnect.googleapis.com/v1/userinfo", headers=auth, timeout=10).json()
    return {"id": str(info["sub"]), "name": info.get("name") or info.get("email"),
            "email": info.get("email", "") if info.get("email_verified") else ""}
