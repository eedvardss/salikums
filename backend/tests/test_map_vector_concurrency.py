"""Delivery stress regressions: refresh, contention, aborts and shared failures."""

import asyncio
import threading
import time

import pytest
from fastapi import HTTPException
from shapely.geometry import box

from atlas.maps.vector.snapshot import publish_snapshot
from atlas.maps.vector.store import VectorStore


def make_store(tmp_path, name="source"):
    path = tmp_path / f"{name}.sqlite"
    features = [
        {
            "kind": "area",
            "source_id": "official.1",
            "geometry": box(2700000, 7700000, 2701000, 7701000),
            "properties": {},
        }
    ]
    publish_snapshot(path, {"area": {}}, features)
    return VectorStore(path, ["area"], "/tiles"), features


def test_memory_hit_rejects_replaced_snapshot(tmp_path):
    store, features = make_store(tmp_path)
    old = store.manifest()["generation"]
    store.tile(old, 10, 581, 315)
    publish_snapshot(store.path, {"area": {}}, [{**features[0], "source_id": "official.2"}])
    with pytest.raises(HTTPException) as error:
        store.tile(old, 10, 581, 315)
    assert error.value.status_code == 404
    store.pool.shutdown()


def test_busy_detail_cache_does_not_starve_unrelated_prepared_tiles(tmp_path, monkeypatch):
    busy, _ = make_store(tmp_path, "busy")
    ready, _ = make_store(tmp_path, "ready")
    bg = busy.manifest()["generation"]
    rg = ready.manifest()["generation"]
    expected = ready.tile(rg, 10, 581, 315)
    ready.cache.clear()
    original = busy.detail_get
    count = 0
    guard = threading.Lock()
    reads = threading.Event()

    def read(key):
        nonlocal count
        if threading.current_thread().name.startswith("vector-cache-read"):
            with guard:
                count += 1
                if count == 4:
                    reads.set()
        return original(key)

    monkeypatch.setattr(busy, "detail_get", read)
    busy.disk_lock.acquire()
    futures = [busy._future(bg, 16, 37168 + i, 20018) for i in range(4)]
    try:
        assert reads.wait(2)
        # Old implementation blocks every read-pool worker on busy.disk_lock.
        assert ready._future(rg, 10, 581, 315).result(timeout=0.4) == expected
    finally:
        busy.disk_lock.release()
        for future in futures:
            future.result(timeout=3)
        busy.pool.shutdown()
        ready.pool.shutdown()


def test_cancelled_http_waiters_keep_single_shared_encode_alive(tmp_path, monkeypatch):
    store, _ = make_store(tmp_path)
    generation = store.manifest()["generation"]
    release = threading.Event()
    started = threading.Event()
    calls = 0
    original = store.encode

    def slow(*args):
        nonlocal calls
        calls += 1
        started.set()
        assert release.wait(3)
        return original(*args)

    monkeypatch.setattr(store, "encode", slow)

    async def exercise():
        tasks = [
            asyncio.create_task(store.tile_response(generation, 16, 37168, 20018))
            for _ in range(32)
        ]
        for _ in range(200):
            if started.is_set():
                break
            await asyncio.sleep(0.005)
        assert started.is_set()
        for task in tasks[:24]:
            task.cancel()
        await asyncio.gather(*tasks[:24], return_exceptions=True)
        release.set()
        responses = await asyncio.gather(*tasks[24:])
        assert len({response.body for response in responses}) == 1
        assert calls == 1
        assert not store.flights and store.encoding == 0

    try:
        asyncio.run(exercise())
    finally:
        release.set()
        store.pool.shutdown()


def test_shared_encoding_failure_retries_without_stuck_flights(tmp_path, monkeypatch):
    store, _ = make_store(tmp_path)
    generation = store.manifest()["generation"]
    release = threading.Event()
    started = threading.Event()
    original = store.encode
    calls = 0

    def fail_once(*args):
        nonlocal calls
        calls += 1
        if calls == 1:
            started.set()
            assert release.wait(3)
            raise ValueError("Injected geometry encoder failure")
        return original(*args)

    monkeypatch.setattr(store, "encode", fail_once)
    first = store._future(generation, 16, 37168, 20018)
    assert started.wait(2)
    duplicates = [store._future(generation, 16, 37168, 20018) for _ in range(32)]
    assert all(f is first for f in duplicates)
    release.set()
    with pytest.raises(ValueError, match="Injected"):
        first.result(timeout=3)
    assert not store.flights and store.encoding == 0
    assert store.tile(generation, 16, 37168, 20018)
    assert calls == 2
    store.pool.shutdown()


def test_encoding_backlog_is_bounded_and_prepared_hit_still_passes(tmp_path, monkeypatch):
    store, _ = make_store(tmp_path)
    generation = store.manifest()["generation"]
    store.MAX_ENCODING = 64  # production allows 1024 concurrent encodings
    expected = store.tile(generation, 10, 581, 315)
    store.cache.clear()
    release = threading.Event()
    original = store.encode

    def blocked(*args):
        assert release.wait(5)
        return original(*args)

    monkeypatch.setattr(store, "encode", blocked)
    futures = [store._future(generation, 16, 37168 + i, 20018) for i in range(64)]
    try:
        deadline = time.monotonic() + 2
        while store.encoding < 64 and time.monotonic() < deadline:
            time.sleep(0.005)
        assert store.encoding == 64
        rejected = store._future(generation, 16, 37240, 20018)
        with pytest.raises(HTTPException) as error:
            rejected.result(timeout=0.4)
        assert error.value.status_code == 503
        assert store._future(generation, 10, 581, 315).result(timeout=0.4) == expected
        assert len(store.flights) <= 64
    finally:
        release.set()
        for future in futures:
            future.result(timeout=3)
        store.pool.shutdown()
    assert store.encoding == 0 and not store.flights
