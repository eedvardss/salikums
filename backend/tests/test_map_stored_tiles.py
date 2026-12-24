"""Persistent raster tiles: stored copies answer at once, refreshes never block. Offline."""

import asyncio
import os
import threading
import time
from io import BytesIO

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from atlas.maps import photo
from atlas.maps.cache import DiskBudget, StoredTiles, TileLoading, TileStorage, env_number
from atlas.maps.realestate import cadastre as cad
from atlas.maps.warm import layers


def png(color=(10, 20, 30, 255)):
    out = BytesIO()
    Image.new("RGBA", (256, 256), color).save(out, "PNG")
    return out.getvalue()


def valid(data):
    with Image.open(BytesIO(data)) as image:
        if image.format != "PNG" or image.size != (256, 256):
            raise ValueError("Invalid tile")
    return data


@pytest.fixture
def store(tmp_path):
    return StoredTiles(
        tmp_path,
        3600,
        valid,
        TileStorage(memory_bytes=1024 * 1024, limits=lambda: (10**9, 10**6)),
        TileLoading(workers=2, pending=8, busy="busy"),
    )


def age(store, key, seconds):
    old = time.time() - seconds
    os.utime(store.path(key), (old, old))
    store.memory.clear()


KEY = ("parcels", 15, 18578, 10047)


def test_miss_loads_once_and_survives_restart(store):
    calls = []

    def load():
        calls.append(1)
        time.sleep(0.05)
        return png()

    threads = [threading.Thread(target=store.get, args=(KEY, load)) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(calls) == 1 and store.path(KEY).read_bytes() == png()
    store.memory.clear()  # A restart keeps only the disk.
    data, _ = store.get(KEY, lambda: pytest.fail("stored tile must not be fetched again"))
    assert data == png()


def test_stale_tile_returned_immediately_and_refreshed_in_background(store):
    store.save(KEY, png())
    age(store, KEY, 7200)
    entered, release = threading.Event(), threading.Event()

    def slow():
        entered.set()
        assert release.wait(3)
        return png((200, 0, 0, 255))

    started = time.monotonic()
    data, fetched = store.get(KEY, slow)
    assert time.monotonic() - started < 0.2 and data == png() and store.stale(fetched)
    assert entered.wait(1)
    future = store.flights[KEY]
    release.set()
    future.result(timeout=2)
    assert store.path(KEY).read_bytes() == png((200, 0, 0, 255))
    data, fetched = store.get(KEY, lambda: pytest.fail("fresh tile must not refresh"))
    assert data == png((200, 0, 0, 255)) and not store.stale(fetched)


def test_failed_refresh_keeps_stored_tile_and_backs_off(store):
    store.save(KEY, png())
    age(store, KEY, 7200)
    calls = []

    def failing():
        calls.append(1)
        raise TimeoutError("provider unavailable")

    assert store.get(KEY, failing)[0] == png()
    for _ in range(100):
        if calls and not store.flights:
            break
        time.sleep(0.01)
    data, _ = store.get(KEY, failing)  # Within the back-off: no new attempt.
    assert data == png() and store.path(KEY).read_bytes() == png() and len(calls) == 1


def test_invalid_provider_answer_never_stored(store):
    with pytest.raises((ValueError, OSError)):
        store.get(KEY, lambda: b"<ServiceException/>")
    assert not store.path(KEY).exists() and not store.memory


def test_blank_tiles_are_remembered(store):
    blank = png((0, 0, 0, 0))
    store.get(KEY, lambda: blank)
    store.memory.clear()
    assert store.get(KEY, lambda: pytest.fail("blank area asked again"))[0] == blank


def test_async_lookup_does_not_cancel_shared_load(store):
    entered, release = threading.Event(), threading.Event()

    def slow():
        entered.set()
        assert release.wait(3)
        return png()

    async def scenario():
        first = asyncio.create_task(store.aget(KEY, slow))
        second = asyncio.create_task(store.aget(KEY, slow))
        assert await asyncio.to_thread(entered.wait, 1)
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        release.set()
        return await asyncio.wait_for(second, 2)

    try:
        assert asyncio.run(scenario())[0] == png()
    finally:
        release.set()
    assert store.path(KEY).is_file()


def test_full_queue_answers_busy_instead_of_waiting(tmp_path):
    release = threading.Event()
    store = StoredTiles(
        tmp_path,
        3600,
        valid,
        TileStorage(memory_bytes=1024, limits=lambda: (10**9, 10**6)),
        TileLoading(workers=1, pending=1, busy="busy"),
    )
    try:
        store.schedule(("a", 1, 1, 1), lambda: release.wait(3) and png())
        from fastapi import HTTPException

        with pytest.raises(HTTPException) as error:
            store.get(("a", 1, 1, 2), png)
        assert error.value.status_code == 503
    finally:
        release.set()


def test_budget_evicts_longest_unfetched_and_keeps_protected_last(tmp_path):
    limits = [10**9, 3]
    budget = DiskBudget(
        lambda: tmp_path,
        "*/*.png",
        lambda: tuple(limits),
        keep=lambda path: path.parent.name == "4",
    )
    paths = [tmp_path / "4" / "national.png"] + [tmp_path / "15" / f"{i}.png" for i in range(4)]
    for index, path in enumerate(paths):
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b"x" * 10)
        os.utime(path, (1000 + index, 1000 + index))
    removed = budget.prune()
    assert removed == 2 and budget.files == 3 and budget.bytes == 30
    assert paths[0].exists() and not paths[1].exists() and not paths[2].exists()
    assert paths[3].exists() and paths[4].exists()


def test_budget_counts_once_then_tracks_writes(tmp_path):
    budget = DiskBudget(lambda: tmp_path, "*.png", lambda: (100, 100))
    (tmp_path / "a.png").write_bytes(b"x" * 40)
    budget.prune()
    assert (budget.bytes, budget.files) == (40, 1)
    budget.write(tmp_path / "b.png", b"y" * 20)
    budget.write(tmp_path / "a.png", b"z" * 10)  # Replacing a file changes bytes only.
    assert (budget.bytes, budget.files) == (30, 2)


def test_budget_write_past_limit_prunes_in_background(tmp_path):
    budget = DiskBudget(lambda: tmp_path, "*.png", lambda: (25, 100))
    budget.prune()
    budget.write(tmp_path / "old.png", b"x" * 20)
    os.utime(tmp_path / "old.png", (1000, 1000))
    budget.write(tmp_path / "new.png", b"y" * 20)
    for _ in range(100):
        if not (tmp_path / "old.png").exists():
            break
        time.sleep(0.01)
    assert not (tmp_path / "old.png").exists() and (tmp_path / "new.png").exists()


def test_env_number(monkeypatch):
    monkeypatch.setenv("ATLAS_TEST_NUMBER", "2.5")
    assert env_number("ATLAS_TEST_NUMBER", 7) == 2.5
    for value in ("", "many", "-1", "0", "nan", "inf"):
        monkeypatch.setenv("ATLAS_TEST_NUMBER", value)
        assert env_number("ATLAS_TEST_NUMBER", 7) == 7
    monkeypatch.delenv("ATLAS_TEST_NUMBER")
    assert env_number("ATLAS_TEST_NUMBER", 7) == 7


@pytest.fixture
def cadastre(tmp_path, monkeypatch):
    monkeypatch.setattr(cad.TILES, "root", tmp_path)
    cad.TILES.clear()
    app = FastAPI()
    app.include_router(cad.router)
    return TestClient(app)


def test_cadastre_raster_persists_across_restart_and_refreshes_in_background(cadastre, monkeypatch):
    calls = []
    monkeypatch.setattr(cad, "_download", lambda url, **kw: calls.append(url) or png())
    path = "/api/v1/map/cadastre/parcels/15/18578/10047.png"
    assert cadastre.get(path).status_code == 200 and len(calls) == 1
    key = ("parcels", 15, 18578, 10047)
    age(cad.TILES, key, cad.TILES.refresh_after + 60)
    monkeypatch.setattr(
        cad, "_download", lambda url, **kw: calls.append(url) or png((1, 2, 3, 255))
    )
    response = cadastre.get(path)
    assert response.status_code == 200 and response.content == png()  # Stored copy, at once.
    for _ in range(100):
        if cad.TILES.path(key).read_bytes() == png((1, 2, 3, 255)):
            break
        time.sleep(0.01)
    assert cad.TILES.path(key).read_bytes() == png((1, 2, 3, 255)) and len(calls) == 2


def test_cadastre_outside_latvia_is_neither_fetched_nor_stored(cadastre, monkeypatch):
    monkeypatch.setattr(
        cad, "_download", lambda *a, **kw: pytest.fail("no coverage outside Latvia")
    )
    assert cadastre.get("/api/v1/map/cadastre/parcels/6/0/0.png").status_code == 200
    assert not list(cad.TILES.root.rglob("*.png"))


def test_photo_missing_tile_is_remembered_on_disk(monkeypatch, tmp_path):
    monkeypatch.setattr(photo, "CACHE", tmp_path)
    photo._MEMORY.clear()
    monkeypatch.setattr(photo, "_MISSING", {})
    calls = []

    class Upstream:
        def get(self, url):
            calls.append(url)
            return type("Reply", (), {"status_code": 404, "content": b""})()

    monkeypatch.setattr(photo, "_client", Upstream())
    assert photo.fetch_tile(17, 1, 1) is None
    monkeypatch.setattr(photo, "_MISSING", {})  # A restart forgets memory, not the marker.
    assert photo.fetch_tile(17, 1, 1) is None and len(calls) == 1
    old = time.time() - (photo.MISSING_DAYS + 1) * 86400
    os.utime(photo.tile_path(17, 1, 1), (old, old))
    assert photo.fetch_tile(17, 1, 1) is None and len(calls) == 2


def test_city_extents_use_the_city_component_only():
    rows = [
        ("Piemēru iela 1, Rīga, LV-1010", 24.1, 56.95),
        ("Rīgparauga iela 2, Cēsis, Cēsu nov., LV-4101", 25.27, 57.31),
        ('"Rīga", Paraugu pag., Ogres nov., LV-5041', 24.8, 56.8),  # A house name, not the city.
        ("Skolparauga iela 1, Ogre, Ogres nov., LV-5001", 24.6, 56.81),
        ("Lāčparauga iela 3, Rīga, LV-1011", 24.15, 56.96),
        (None, 24.0, 57.0),
    ]
    boxes = layers.city_extents(rows, ("Rīga", "Cēsis", "Ogre"), pad=0)
    assert boxes["Rīga"] == (24.1, 56.95, 24.15, 56.96)
    assert boxes["Ogre"] == (24.6, 56.81, 24.6, 56.81)
    with pytest.raises(ValueError, match="Valmiera"):
        layers.city_extents(rows, ("Rīga", "Valmiera"))


def test_complete_vectors_reads_each_manifest_shape():
    assert layers.complete_vectors({"available": True, "complete": True, "tiles": ["/x"]}) == {"*"}
    assert layers.complete_vectors({"available": True, "complete": False}) == set()
    listed = {
        "layers": [
            {"id": "noiseRiga", "complete": True, "available": True},
            {"id": "floodSea", "complete": False, "available": True},
        ]
    }
    assert layers.complete_vectors(listed) == {"noiseRiga"}
    keyed = {
        "layers": {"zoning": {"complete": True, "available": True}, "riskZones": {"complete": True}}
    }
    assert layers.complete_vectors(keyed) == {"zoning"}


def test_prefill_plans_only_rasters_the_map_requests(tmp_path, monkeypatch):
    from atlas.maps.context import planning
    from atlas.maps.context import tiles as context_tiles

    vectors = {
        "context": {
            "floodSea",
            "floodSpring",
            "floodIce",
            "noiseRiga",
            "noiseRigaNight",
            "noiseRail",
            "noiseAirport",
            "forestStands",
        },
        "planning": set(planning.PLANNING_LAYERS),
        "cadastre": {"*"},
    }
    names = [layer.name for layer in layers.raster_layers(vectors=vectors)]
    assert "noiseRiga" not in names and "cadastre:parcels" not in names
    assert not any(name.startswith("planning:") for name in names)
    assert "noiseRigaRoad" in names and "noiseRigaIndustryNight" in names and names[-1] == "photo"
    every = [layer.name for layer in layers.raster_layers(include_fallback=True, vectors=vectors)]
    assert "noiseRiga" in every and "planning:zoning" in every and "cadastre:buildings" in every

    monkeypatch.setattr(context_tiles, "ROOT", tmp_path)
    layer = next(
        item for item in layers.raster_layers(vectors=vectors) if item.name == "noiseRigaRoad"
    )
    daugavpils = (26.4354, 55.8337, 26.6229, 55.9512)
    riga = (24.09312, 56.93908, 24.12588, 56.95686)
    [(_, outside)] = layers.plan_rasters([layer], [daugavpils], 15, 15)
    assert outside == []  # Outside the provider's advertised model extent.
    [(_, tiles)] = layers.plan_rasters([layer], [riga, riga], 15, 15)
    assert len(tiles) == 9 and len(set(tiles)) == 9
    path = context_tiles.tile_path(("noiseRigaRoad", *tiles[0]))
    path.parent.mkdir(parents=True)
    path.write_bytes(png())
    [row] = layers.raster_report([(layer, tiles)])
    assert (row["tiles"], row["stored"], row["fetch"], row["requests"]) == (9, 1, 8, 2)
    assert row["estimatedMB"] > 0
