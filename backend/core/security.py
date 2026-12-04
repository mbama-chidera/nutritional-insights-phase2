"""Password hashing, field-level encryption, and JWT session tokens."""
import base64
import hashlib
import hmac
import re
import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from cryptography.fernet import Fernet, InvalidToken

from . import config

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
BCRYPT_ROUNDS = 12


# ---------------------------------------------------------------- passwords
def hash_password(password: str) -> str:
    """bcrypt with a per-user random salt. Only this hash is ever stored."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(BCRYPT_ROUNDS)).decode("ascii")


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), stored_hash.encode("ascii"))
    except ValueError:
        return False


# Used to keep login timing similar whether or not the account exists.
_DUMMY_HASH = None


def dummy_verify(password: str):
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = hash_password("not-a-real-password")
    verify_password(password, _DUMMY_HASH)


def validate_password(password: str):
    if not isinstance(password, str) or len(password) < 8:
        return "Password must be at least 8 characters."
    if len(password.encode("utf-8")) > 72:
        return "Password must be at most 72 bytes."
    if not (re.search(r"[A-Za-z]", password) and re.search(r"\d", password)):
        return "Password must contain at least one letter and one number."
    return None


def normalise_email(email: str) -> str:
    return (email or "").strip().lower()


# ------------------------------------------------- field-level encryption (PII)
def _fernet() -> Fernet:
    key = config.env("FIELD_ENCRYPTION_KEY")
    if not key:
        raise RuntimeError("FIELD_ENCRYPTION_KEY is not configured")
    return Fernet(key.encode())


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, AttributeError):
        return ""


def blind_index(value: str) -> str:
    """Deterministic keyed hash so we can look users up without storing the email in clear."""
    key = config.env("PII_HMAC_KEY") or config.jwt_secret()
    return hmac.new(key.encode(), value.encode("utf-8"), hashlib.sha256).hexdigest()


# ------------------------------------------------------------------ JWT tokens
ISSUER = "nutritional-insights"


def issue_token(user_id: str, name: str, provider: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": user_id, "name": name, "prv": provider, "iss": ISSUER,
               "iat": now, "exp": now + timedelta(hours=config.JWT_TTL_HOURS),
               "jti": uuid.uuid4().hex}
    return jwt.encode(payload, config.jwt_secret(), algorithm="HS256")


def verify_token(token: str):
    try:
        return jwt.decode(token, config.jwt_secret(), algorithms=["HS256"], issuer=ISSUER)
    except jwt.PyJWTError:
        return None


def issue_state(provider: str, nonce: str) -> str:
    """Signed, short-lived OAuth `state` value (CSRF protection)."""
    now = datetime.now(timezone.utc)
    return jwt.encode({"prv": provider, "nonce": nonce, "typ": "oauth_state", "iat": now,
                       "exp": now + timedelta(minutes=10)}, config.jwt_secret(), algorithm="HS256")


def verify_state(state: str, provider: str):
    try:
        data = jwt.decode(state, config.jwt_secret(), algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    if data.get("typ") != "oauth_state" or data.get("prv") != provider:
        return None
    return data


def random_nonce() -> str:
    return base64.urlsafe_b64encode(uuid.uuid4().bytes).decode().rstrip("=")
