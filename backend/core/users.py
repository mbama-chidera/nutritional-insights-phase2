"""User registration, login and OAuth account linking.

Stored user document (Cosmos DB `users` container, encrypted at rest by Azure):
  id               HMAC-SHA256 blind index of the email (or provider:id for OAuth)
  email_enc        Fernet-encrypted email          (never stored in clear)
  name_enc         Fernet-encrypted display name   (never stored in clear)
  password_hash    bcrypt hash (email/password accounts only, never the password)
  providers        e.g. ["password", "github"]
"""
from datetime import datetime, timezone

from . import config, security, storage


class AuthError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _store():
    return storage.doc_store()


def public_profile(doc: dict) -> dict:
    return {"id": doc["id"][:16], "name": security.decrypt(doc.get("name_enc", "")),
            "email": security.decrypt(doc.get("email_enc", "")),
            "providers": doc.get("providers", []), "created_at": doc.get("created_at")}


def register(name: str, email: str, password: str) -> dict:
    name = (name or "").strip()
    email = security.normalise_email(email)
    if not name or len(name) > 80:
        raise AuthError("Please enter your name (max 80 characters).")
    if not security.EMAIL_RE.match(email):
        raise AuthError("Please enter a valid email address.")
    problem = security.validate_password(password)
    if problem:
        raise AuthError(problem)

    doc = {
        "id": security.blind_index("email:" + email),
        "email_enc": security.encrypt(email),
        "name_enc": security.encrypt(name),
        "password_hash": security.hash_password(password),
        "providers": ["password"],
        "created_at": _now(),
        "last_login": _now(),
    }
    if not _store().create(config.USERS_CONTAINER, doc):
        raise AuthError("An account with this email already exists.", status=409)
    return doc


def login(email: str, password: str) -> dict:
    email = security.normalise_email(email)
    doc = _store().get(config.USERS_CONTAINER, security.blind_index("email:" + email))
    if not doc or not doc.get("password_hash"):
        security.dummy_verify(password or "")
        raise AuthError("Invalid email or password.", status=401)
    if not security.verify_password(password or "", doc["password_hash"]):
        raise AuthError("Invalid email or password.", status=401)
    doc["last_login"] = _now()
    _store().upsert(config.USERS_CONTAINER, doc)
    return doc


def upsert_oauth_user(provider: str, provider_user_id: str, name: str, email: str) -> dict:
    """Find or create the account for a third-party login.

    If the provider gives a verified email that matches an existing email/password
    account, the provider is linked to that account; otherwise a provider-scoped
    account is used.
    """
    email = security.normalise_email(email)
    store = _store()
    doc = None
    if email:
        doc = store.get(config.USERS_CONTAINER, security.blind_index("email:" + email))
    if doc is None:
        doc = store.get(config.USERS_CONTAINER, security.blind_index(f"{provider}:{provider_user_id}"))
    if doc is None:
        doc = {
            "id": security.blind_index("email:" + email) if email
            else security.blind_index(f"{provider}:{provider_user_id}"),
            "email_enc": security.encrypt(email) if email else "",
            "name_enc": security.encrypt(name or email or f"{provider} user"),
            "providers": [],
            "created_at": _now(),
        }
    if provider not in doc["providers"]:
        doc["providers"].append(provider)
    doc.setdefault("provider_ids_enc", {})[provider] = security.encrypt(str(provider_user_id))
    doc["last_login"] = _now()
    store.upsert(config.USERS_CONTAINER, doc)
    return doc


def get_user(user_id: str):
    return _store().get(config.USERS_CONTAINER, user_id)
