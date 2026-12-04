import os
import sys
from pathlib import Path

import pytest
from cryptography.fernet import Fernet

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
DATA = Path(__file__).resolve().parents[2] / "data"


@pytest.fixture(autouse=True)
def local_env(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCAL_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("COSMOS_ENDPOINT", raising=False)
    monkeypatch.setenv("JWT_SECRET", "test-secret-" + "x" * 40)
    monkeypatch.setenv("PII_HMAC_KEY", "test-hmac-key")
    monkeypatch.setenv("FIELD_ENCRYPTION_KEY", Fernet.generate_key().decode())
    from core import cache, storage
    storage.reset_for_tests()
    cache.clear()
    yield tmp_path
    storage.reset_for_tests()
    cache.clear()


@pytest.fixture
def v1_bytes():
    return (DATA / "All_Diets_v1.csv").read_bytes()


@pytest.fixture
def v2_bytes():
    return (DATA / "All_Diets_v2.csv").read_bytes()
