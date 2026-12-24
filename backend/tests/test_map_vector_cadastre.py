import gzip
import json
import sqlite3

import mapbox_vector_tile
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from shapely import to_wkb
from shapely.geometry import box

from atlas.maps.vector import cadastre as tiles
from atlas.maps.vector.import_cadastre import SCHEMA


@pytest.fixture
def fixture_db(tmp_path, monkeypatch):
    path = tmp_path / "geometry.sqlite"
    monkeypatch.setattr(tiles, "DB_PATH", path)
    tiles._DELIVERY.cache.clear()
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    generation = "abcdef0123456789"
    db.executemany(
        "INSERT INTO metadata VALUES(?,?)", [("generation", generation), ("complete", "true")]
    )
    db.execute(
        "INSERT INTO regions VALUES(?,?)",
        ("0001000", json.dumps({"code": "0001000", "parcels": 1, "buildings": 1})),
    )
    bounds = tiles.tile_bounds(16, 37168, 20018)
    geom = box(bounds[0] + 20, bounds[1] + 20, bounds[0] + 100, bounds[1] + 100)
    for fid, kind, ref in [(1, "parcels", "01000852143"), (2, "buildings", "01000852143001")]:
        db.execute(
            "INSERT INTO features VALUES(?,?,?,?,?,?,?,?)",
            (fid, "0001000", kind, ref, to_wkb(geom), to_wkb(geom), geom.area, '{"area_m2":123}'),
        )
        b = geom.bounds
        db.execute("INSERT INTO spatial VALUES(?,?,?,?,?)", (fid, b[0], b[2], b[1], b[3]))
    db.commit()
    db.close()
    return tiles.public_generation(generation)


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(tiles.router)
    return TestClient(app)


def test_manifest_missing_store(tmp_path, monkeypatch):
    monkeypatch.setattr(tiles, "DB_PATH", tmp_path / "missing")
    assert tiles.manifest() == {"available": False, "complete": False}


def test_manifest_coverage_and_version(fixture_db, client):
    reply = client.get("/api/v1/map/cadastre/vector/manifest")
    assert reply.status_code == 200
    data = reply.json()
    assert data["complete"] and data["available"]
    assert fixture_db in data["tiles"][0]
    assert data["regions"][0]["code"] == "0001000"


def test_tile_decodes_and_preserves_identifiers(fixture_db, client):
    reply = client.get(f"/api/v1/map/cadastre/vector/{fixture_db}/16/37168/20018.mvt")
    assert reply.status_code == 200
    assert reply.headers["content-encoding"] == "gzip"
    decoded = mapbox_vector_tile.decode(reply.content)
    assert decoded["parcels"]["features"][0]["properties"]["cadastral_reference"] == "01000852143"
    assert (
        decoded["buildings"]["features"][0]["properties"]["cadastral_reference"] == "01000852143001"
    )
    assert set(decoded["buildings"]["features"][0]["properties"]) == {"cadastral_reference", "kind"}
    assert "immutable" in reply.headers["cache-control"]


def test_cached_tile_does_not_reencode(fixture_db, monkeypatch):
    first = tiles.get_tile(fixture_db, 16, 37168, 20018).body
    monkeypatch.setattr(tiles, "encode_tile", lambda *args: pytest.fail("tile regenerated"))
    assert tiles.get_tile(fixture_db, 16, 37168, 20018).body == first


def test_exact_object_geometry_and_allowed_fields(fixture_db, client):
    reply = client.get("/api/v1/map/cadastre/vector/object/buildings/01000852143001")
    assert reply.status_code == 200
    data = reply.json()
    assert data["geometry"]["type"] == "Polygon"
    assert data["properties"]["cadastral_reference"] == "01000852143001"
    assert data["properties"]["area_m2"] == 123


@pytest.mark.parametrize(
    "suffix",
    [
        "bad/16/37168/20018.mvt",
        "abcdef0123456789/17/37168/20018.mvt",
        "abcdef0123456789/16/999999/0.mvt",
    ],
)
def test_invalid_tile_requests(fixture_db, client, suffix):
    assert client.get("/api/v1/map/cadastre/vector/" + suffix).status_code in (400, 404)


def test_unknown_snapshot(fixture_db, client):
    assert (
        client.get("/api/v1/map/cadastre/vector/ffffffffffffffff/16/37168/20018.mvt").status_code
        == 404
    )


def test_unknown_object(fixture_db, client):
    assert (
        client.get("/api/v1/map/cadastre/vector/object/buildings/01000852143002").status_code == 404
    )
    assert client.get("/api/v1/map/cadastre/vector/object/parcels/bad").status_code == 400


def test_adjacent_empty_tile_does_not_leak_geometry(fixture_db):
    decoded = mapbox_vector_tile.decode(gzip.decompress(tiles.encode_tile(16, 37169, 20019)))
    assert not decoded["parcels"]["features"]
    assert not decoded["buildings"]["features"]


def test_persistent_tile_survives_memory_eviction(fixture_db, monkeypatch):
    first = tiles.get_tile(fixture_db, 16, 37168, 20018).body
    tiles._DELIVERY.cache.clear()
    monkeypatch.setattr(
        tiles, "encode_tile", lambda *args: pytest.fail("persistent tile regenerated")
    )
    assert tiles.get_tile(fixture_db, 16, 37168, 20018).body == first


def test_exact_reference_does_not_match_prefix(fixture_db, client):
    assert (
        client.get("/api/v1/map/cadastre/vector/object/buildings/010008521430").status_code == 400
    )


def test_import_rejects_unsafe_zip(tmp_path):
    from zipfile import ZipFile

    from atlas.maps.vector.import_cadastre import import_archive

    path = tmp_path / "0001000.zip"
    with ZipFile(path, "w") as archive:
        archive.writestr("../KKParcel.shp", b"bad")
    db = sqlite3.connect(":memory:")
    db.executescript(SCHEMA)
    with pytest.raises(ValueError, match="Unsafe ZIP"):
        import_archive(db, {"name": "Fixture"}, path)
    db.close()


def test_clipping_collection_keeps_polygon_portion():
    from shapely.geometry import MultiPolygon

    geom = MultiPolygon([box(0.5, 0.5, 1.5, 1.5), box(2, 2, 3, 3)]).intersection(box(0, 0, 2, 2))
    assert geom.geom_type == "GeometryCollection"
    polygon = tiles.polygonal_parts(geom)
    assert polygon.geom_type == "Polygon" and polygon.area == 1


def test_outside_country_creates_no_disk_cache(fixture_db):
    response = tiles.get_tile(fixture_db, 16, 0, 0)
    assert response.status_code == 200
    assert not (tiles.DB_PATH.parent / "cadastre-tiles").exists()


def test_incomplete_snapshot_is_not_cached(fixture_db):
    with sqlite3.connect(tiles.DB_PATH) as db:
        db.execute("UPDATE metadata SET value='false' WHERE key='complete'")
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as error:
        tiles.get_tile(fixture_db, 16, 37168, 20018)
    assert error.value.status_code == 503
    assert not (tiles.DB_PATH.parent / "cadastre-tiles").exists()


def test_atomic_replacement_cannot_mix_tile_generations(fixture_db, monkeypatch, tmp_path):
    import shutil

    replacement = tmp_path / "replacement.sqlite"
    shutil.copyfile(tiles.DB_PATH, replacement)
    with sqlite3.connect(replacement) as db:
        db.execute("UPDATE metadata SET value='new-snapshot' WHERE key='generation'")
        db.execute("DELETE FROM features")
        db.execute("DELETE FROM spatial")
    original = tiles.encode_tile

    def replace_during_encode(z, x, y, connection=None):
        assert connection is not None
        replacement.replace(tiles.DB_PATH)
        return original(z, x, y, connection=connection)

    monkeypatch.setattr(tiles, "encode_tile", replace_during_encode)
    response = tiles.get_tile(fixture_db, 16, 37168, 20018)
    decoded = mapbox_vector_tile.decode(gzip.decompress(response.body))
    assert decoded["parcels"]["features"][0]["properties"]["cadastral_reference"] == "01000852143"
    assert tiles.manifest()["generation"] != fixture_db


def test_failed_refresh_preserves_complete_active_snapshot(fixture_db, monkeypatch, tmp_path):
    from io import StringIO

    from atlas.maps.vector import import_cadastre as importer

    monkeypatch.setattr(importer, "DB_PATH", tiles.DB_PATH)
    monkeypatch.setattr(importer, "ROOT", tmp_path / "archives")
    resource = {"name": "Fixture", "format": "SHP", "url": "https://data.gov.lv/0001000_kk_shp.zip"}
    monkeypatch.setattr(
        importer,
        "urlopen",
        lambda *a, **k: StringIO(json.dumps({"result": {"resources": [resource]}})),
    )
    monkeypatch.setattr(importer, "download_resource", lambda r: (r, tmp_path / "0001000.zip"))

    def failed_import(db, *args):
        db.execute("UPDATE metadata SET value='bad' WHERE key='generation'")
        db.commit()
        raise ValueError("deliberate source validation failure")

    monkeypatch.setattr(importer, "import_archive", failed_import)
    monkeypatch.setattr("sys.argv", ["import_cadastre_vectors", "--all"])
    with pytest.raises(ValueError, match="source validation"):
        importer.main()
    assert tiles.manifest()["generation"] == fixture_db
    assert tiles.manifest()["complete"]


def test_invalid_polygon_clip_repairs_instead_of_losing_tile():
    from shapely.geometry import Polygon

    bowtie = Polygon([(0, 0), (2, 2), (2, 0), (0, 2), (0, 0)])
    assert not bowtie.is_valid
    clipped = tiles.clip_polygonal(bowtie, box(-1, -1, 3, 3))
    assert clipped.is_valid and clipped.area == 2
    assert clipped.geom_type == "MultiPolygon"


def test_prepared_read_bypasses_four_blocked_encoders(fixture_db, monkeypatch):
    import threading
    import time

    first = tiles.get_tile(fixture_db, 16, 37168, 20018).body
    tiles._DELIVERY.cache.clear()
    original = tiles.encode_tile
    release = threading.Event()
    started = threading.Event()
    guard = threading.Lock()
    count = 0

    def block(z, x, y, connection=None):
        nonlocal count
        with guard:
            count += 1
            if count == 4:
                started.set()
        assert release.wait(3)
        return original(z, x, y, connection)

    monkeypatch.setattr(tiles, "encode_tile", block)
    futures = [tiles._tile_future(fixture_db, 16, 37170 + i, 20018) for i in range(4)]
    try:
        assert started.wait(2)
        before = time.perf_counter()
        response = tiles.get_tile(fixture_db, 16, 37168, 20018)
        assert response.body == first
        assert time.perf_counter() - before < 0.5
        assert float(response.headers["server-timing"].split("=")[1]) < 500
    finally:
        release.set()
        for future in futures:
            future.result(timeout=3)


def test_cached_tile_still_validates_current_generation(fixture_db):
    from fastapi import HTTPException

    tiles.get_tile(fixture_db, 16, 37168, 20018)
    with sqlite3.connect(tiles.DB_PATH) as db:
        db.execute("UPDATE metadata SET value='replacement' WHERE key='generation'")
    with pytest.raises(HTTPException) as error:
        tiles.get_tile(fixture_db, 16, 37168, 20018)
    assert error.value.status_code == 404


def test_occupied_preparation_persists_every_tile_before_ready(fixture_db, monkeypatch):
    from atlas.maps.warm import cadastre_vectors as warmer

    class InlinePool:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def map(self, function, tasks):
            return map(function, tasks)

    monkeypatch.setattr(warmer, "ProcessPoolExecutor", InlinePool)
    result = warmer.warm(16, 16, 1, True)
    assert result["complete"]
    assert result["tiles"] >= 1
    for z, x, y in warmer.occupied_tiles(16, 16):
        assert tiles.tile_path(fixture_db, z, x, y).is_file()
    assert json.loads(tiles.DB_PATH.with_suffix(".occupied.ready.json").read_text()) == result


def test_failed_cadastre_preparation_keeps_previous_marker(fixture_db, monkeypatch):
    from pathlib import Path

    from atlas.maps.warm import cadastre_vectors as warmer

    class InlinePool:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def map(self, function, tasks):
            return map(function, tasks)

    monkeypatch.setattr(warmer, "ProcessPoolExecutor", InlinePool)
    marker = tiles.DB_PATH.with_suffix(".occupied.ready.json")
    marker.write_text('{"generation":"previous"}')
    replace = Path.replace

    def fail(self, target):
        if str(target).endswith(".pbf.gz"):
            raise OSError("Simulated full cache disk")
        return replace(self, target)

    monkeypatch.setattr(Path, "replace", fail)
    with pytest.raises(OSError):
        warmer.warm(16, 16, 1, True)
    assert json.loads(marker.read_text()) == {"generation": "previous"}


def test_cancelled_cadastre_waiters_do_not_cancel_shared_work(fixture_db, monkeypatch):
    import asyncio
    import threading

    release = threading.Event()
    started = threading.Event()
    calls = 0
    original = tiles.encode_tile

    def slow(*args, **kwargs):
        nonlocal calls
        calls += 1
        started.set()
        assert release.wait(3)
        return original(*args, **kwargs)

    monkeypatch.setattr(tiles, "encode_tile", slow)

    async def exercise():
        tasks = [
            asyncio.create_task(tiles.get_tile_async(fixture_db, 16, 37168, 20018))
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
        assert len({response.body for response in responses}) == 1 and calls == 1

    try:
        asyncio.run(exercise())
    finally:
        release.set()
    assert not tiles._DELIVERY.flights and tiles._DELIVERY.encoding == 0


def test_cadastre_shared_failure_allows_retry(fixture_db, monkeypatch):
    import threading

    release = threading.Event()
    started = threading.Event()
    calls = 0
    original = tiles.encode_tile

    def fail_once(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            started.set()
            assert release.wait(3)
            raise ValueError("Injected encoder failure")
        return original(*args, **kwargs)

    monkeypatch.setattr(tiles, "encode_tile", fail_once)
    first = tiles._tile_future(fixture_db, 16, 37168, 20018)
    assert started.wait(2)
    assert all(tiles._tile_future(fixture_db, 16, 37168, 20018) is first for _ in range(32))
    release.set()
    with pytest.raises(ValueError, match="Injected"):
        first.result(timeout=3)
    assert not tiles._DELIVERY.flights and tiles._DELIVERY.encoding == 0
    assert tiles.get_tile(fixture_db, 16, 37168, 20018).body
    assert calls == 2
