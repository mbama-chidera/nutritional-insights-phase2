"""Blob and document storage with Azure and local implementations.

In Azure: Blob Storage + Cosmos DB (both encrypted at rest by the platform).
Locally (dev_server.py / tests): a folder on disk, selected with LOCAL_DATA_DIR.
"""
import json
import os
import threading
from pathlib import Path

from . import config

_lock = threading.Lock()
_blob_store = None
_doc_store = None


# ---------------------------------------------------------------- blob store
class AzureBlobStore:
    def __init__(self, connection_string: str):
        from azure.storage.blob import BlobServiceClient
        self.client = BlobServiceClient.from_connection_string(connection_string)

    def read(self, container: str, name: str):
        """Returns (bytes, etag) or (None, None) when the blob does not exist."""
        from azure.core.exceptions import ResourceNotFoundError
        try:
            downloader = self.client.get_blob_client(container, name).download_blob()
            return downloader.readall(), downloader.properties.etag
        except ResourceNotFoundError:
            return None, None

    def write(self, container: str, name: str, data: bytes, content_type="text/csv"):
        from azure.storage.blob import ContentSettings
        cc = self.client.get_container_client(container)
        if not cc.exists():
            cc.create_container()
        cc.upload_blob(name, data, overwrite=True,
                       content_settings=ContentSettings(content_type=content_type))


class LocalBlobStore:
    def __init__(self, root: str):
        self.root = Path(root) / "blob"

    def _path(self, container, name):
        return self.root / container / name

    def read(self, container, name):
        p = self._path(container, name)
        if not p.exists():
            return None, None
        return p.read_bytes(), str(p.stat().st_mtime_ns)

    def write(self, container, name, data: bytes, content_type="text/csv"):
        p = self._path(container, name)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(p)


# ----------------------------------------------------------------- doc store
class CosmosDocStore:
    def __init__(self, endpoint: str, key: str, database: str):
        from azure.cosmos import CosmosClient, PartitionKey
        client = CosmosClient(endpoint, credential=key)
        self.db = client.create_database_if_not_exists(database)
        self.containers = {
            name: self.db.create_container_if_not_exists(id=name, partition_key=PartitionKey(path="/id"))
            for name in (config.CACHE_CONTAINER, config.USERS_CONTAINER)}

    def get(self, container: str, doc_id: str):
        from azure.cosmos.exceptions import CosmosResourceNotFoundError
        try:
            return self.containers[container].read_item(item=doc_id, partition_key=doc_id)
        except CosmosResourceNotFoundError:
            return None

    def upsert(self, container: str, doc: dict):
        self.containers[container].upsert_item(doc)
        return doc

    def create(self, container: str, doc: dict) -> bool:
        """Insert only if the id is new. Returns False on conflict."""
        from azure.cosmos.exceptions import CosmosResourceExistsError
        try:
            self.containers[container].create_item(doc)
            return True
        except CosmosResourceExistsError:
            return False


class LocalDocStore:
    def __init__(self, root: str):
        self.root = Path(root) / "db"
        self.root.mkdir(parents=True, exist_ok=True)

    def _file(self, container):
        return self.root / f"{container}.json"

    def _load(self, container):
        f = self._file(container)
        return json.loads(f.read_text()) if f.exists() else {}

    def _save(self, container, data):
        f = self._file(container)
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1))
        tmp.replace(f)

    def get(self, container, doc_id):
        with _lock:
            return self._load(container).get(doc_id)

    def upsert(self, container, doc):
        with _lock:
            data = self._load(container)
            data[doc["id"]] = doc
            self._save(container, data)
        return doc

    def create(self, container, doc):
        with _lock:
            data = self._load(container)
            if doc["id"] in data:
                return False
            data[doc["id"]] = doc
            self._save(container, data)
            return True


# ------------------------------------------------------------------ factories
def _local_root():
    return os.environ.get("LOCAL_DATA_DIR")


def blob_store():
    global _blob_store
    if _blob_store is None:
        if _local_root():
            _blob_store = LocalBlobStore(_local_root())
        else:
            _blob_store = AzureBlobStore(config.env(config.DATA_CONNECTION_SETTING)
                                         or config.env("DATA_STORAGE_CONNECTION_STRING")  # Phase 2
                                         or config.env("AzureWebJobsStorage"))
    return _blob_store


def doc_store():
    global _doc_store
    if _doc_store is None:
        if _local_root() and not config.env("COSMOS_ENDPOINT"):
            _doc_store = LocalDocStore(_local_root())
        else:
            _doc_store = CosmosDocStore(config.env("COSMOS_ENDPOINT"), config.env("COSMOS_KEY"),
                                        config.COSMOS_DATABASE)
    return _doc_store


def reset_for_tests():
    global _blob_store, _doc_store
    _blob_store = _doc_store = None
