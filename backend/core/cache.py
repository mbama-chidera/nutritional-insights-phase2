"""Tiny in-process cache (per Function worker) in front of the database.

Layer 1: worker memory (this module) -> microseconds, no DB call.
Layer 2: Cosmos DB `cache` container -> precomputed results written by the pipeline.
The worker re-checks the dataset version at most every MEMORY_CACHE_TTL_SECONDS,
so a new upload is picked up within that window.
"""
import threading
import time

_lock = threading.Lock()
_items = {}
stats = {"hits": 0, "misses": 0}


def get(key):
    with _lock:
        item = _items.get(key)
        if item and item[1] > time.monotonic():
            stats["hits"] += 1
            return item[0]
        stats["misses"] += 1
        return None


def put(key, value, ttl_seconds):
    with _lock:
        _items[key] = (value, time.monotonic() + ttl_seconds)


def clear():
    with _lock:
        _items.clear()
