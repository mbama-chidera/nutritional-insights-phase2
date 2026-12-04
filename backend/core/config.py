"""Settings read from environment variables (App Settings in Azure)."""
import os


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


# Phase 3 names first, then the Phase 2 names (DATA_CONTAINER / DATA_BLOB) so the
# existing Phase 2 app settings keep working. Phase 2 stored the CSV in "datasets".
DATASET_CONTAINER = env("BLOB_CONTAINER", env("DATA_CONTAINER", "datasets"))
DATASET_BLOB = env("BLOB_NAME", env("DATA_BLOB", "All_Diets.csv"))
# App setting holding the connection string of the storage account with the dataset.
DATA_CONNECTION_SETTING = "AZURE_STORAGE_CONNECTION_STRING"
CLEAN_BLOB = env("CLEAN_BLOB", "cleaned/All_Diets_clean.csv")

COSMOS_DATABASE = env("COSMOS_DATABASE", "nutrition")
CACHE_CONTAINER = "cache"   # precomputed results + dataset state
USERS_CONTAINER = "users"   # user profiles

JWT_TTL_HOURS = int(env("JWT_TTL_HOURS", "8"))
# How long a worker trusts its in-memory copy before re-checking the DB version.
MEMORY_CACHE_TTL_SECONDS = int(env("MEMORY_CACHE_TTL_SECONDS", "30"))

MAX_PAGE_SIZE = 100


def jwt_secret() -> str:
    value = env("JWT_SECRET")
    if not value:
        raise RuntimeError("JWT_SECRET is not configured")
    return value


def frontend_url() -> str:
    return env("FRONTEND_URL", "http://localhost:4280").rstrip("/")


def public_api_base() -> str:
    return env("PUBLIC_API_BASE", "http://localhost:7071").rstrip("/")
