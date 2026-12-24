import pytest

from atlas.maps.realestate import index, layers, property_source


@pytest.fixture(autouse=True)
def index_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(index, "ROOT", tmp_path)


def feature(id, lng=24.30556, lat=56.88091, date="2024-01-01"):
    return {
        "type": "Feature",
        "id": str(id),
        "geometry": {"type": "Point", "coordinates": [lng, lat]},
        "properties": {"id": str(id), "transactionDate": date},
    }


def test_local_spatial_queries_new_viewports_and_exact_boundary():
    index.publish(
        "landTransactions",
        [[feature(1), feature(2, lng=24.31), feature(3, lng=24.305559999)]],
        {"name": "VZD"},
    )
    found, source = index.read("landTransactions", (24.30556, 56.88, 24.32, 56.89), 500)
    assert [x["id"] for x in found] == ["1", "2"]
    second, _ = index.read("landTransactions", (24.309, 56.88, 24.32, 56.89), 500)
    assert [x["id"] for x in second] == ["2"]
    assert source["delivery"] == "local-spatial-index"
    assert source["fetchedAt"] and source["indexedAt"]


def test_sorting_and_limit_remain_explicit():
    index.publish("landTransactions", [[feature(1), feature(2, date="2025-01-01"), feature(3)]], {})
    found, _ = index.read("landTransactions", (24, 56, 25, 57), 1)
    assert len(found) == 2  # caller needs the extra row to truthfully expose limited
    assert found[0]["id"] == "2"


def test_failed_rebuild_keeps_complete_old_snapshot():
    index.publish("newBuildings", [[feature("old")]], {})

    def failed():
        yield [feature("replacement")]
        raise TimeoutError("failed second page")

    with pytest.raises(TimeoutError):
        index.publish("newBuildings", failed(), {})
    found, _ = index.read("newBuildings", (24, 56, 25, 57), 500)
    assert found[0]["id"] == "old"
    assert not list(index.ROOT.glob("*.tmp"))


def test_full_national_counts_from_index_not_limited_detail():
    index.publish("newBuildings", [[feature(i) for i in range(601)], [feature(700, lng=25)]], {})
    rows, _ = index.read("newBuildings", (24, 56, 25, 57), 1, (0.25, 0.15))
    assert sum(row["count"] for row in rows) == 602
    assert len(rows) == 2


def test_bad_geometry_and_resource_budget_never_publish(monkeypatch):
    with pytest.raises(ValueError):
        index.publish("newBuildings", [[feature(1, lng=float("nan"))]], {})
    monkeypatch.setattr(index, "MAX_ROWS", 1)
    with pytest.raises(ValueError):
        index.publish("newBuildings", [[feature(1), feature(2)]], {})
    assert index.read("newBuildings", (24, 56, 25, 57), 500) is None


def test_unknown_kind_cannot_write_paths():
    with pytest.raises(ValueError):
        index.publish("../secrets", [], {})


def test_keyset_paging_does_not_drop_shared_coordinate_identity(monkeypatch):
    records = [
        {"_id": i, property_source._LNG: 24, property_source._LAT: 57} for i in range(1, 2000)
    ]
    queries = []
    pages = [
        [*records, dict(records[-1])],
        [
            records[-1],
            dict(records[-1]),
            {"_id": 2000, property_source._LNG: 24, property_source._LAT: 57},
        ],
        [],
    ]

    def fetch(query, *args, **kwargs):
        queries.append(query)
        return pages.pop(0)

    monkeypatch.setattr(property_source, "fetch_sql", fetch)
    result = list(property_source._snapshot_pages("newBuildings"))
    assert len(result) == 2
    assert sum(map(len, result)) == 2001
    assert '"_id" > 1998' in queries[1]


def test_snapshot_endpoint_avoids_remote_fetch_even_on_new_bounds(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    index.publish("newBuildings", [[feature(1)]], {"name": "BIS"})
    monkeypatch.setattr(
        layers, "fetch_features", lambda *a: pytest.fail("network on local indexed viewport")
    )
    monkeypatch.setattr(
        property_source,
        "fetch_sql",
        lambda *a, **kw: pytest.fail("network on local indexed overview"),
    )
    app = FastAPI()
    app.include_router(layers.router)
    client = TestClient(app)
    for bbox in ["24.3,56.88,24.31,56.89", "24.2,56.8,24.4,56.95"]:
        response = client.get(
            "/api/v1/map/property-layers/newBuildings", params={"bbox": bbox, "zoom": 16}
        )
        assert response.status_code == 200 and len(response.json()["features"]) == 1
        assert response.json()["source"]["delivery"] == "local-spatial-index"
    response = client.get(
        "/api/v1/map/property-layers/newBuildings", params={"bbox": "20,55,29,59", "zoom": 6}
    )
    assert response.json()["total"] == 1


def represented(result):
    return sum(f["properties"].get("point_count", 1) for f in result["features"])


def test_dense_detail_represents_every_record_at_all_zooms():
    index.publish(
        "landTransactions",
        [
            [
                feature(i, lng=24.3 + (i % 31) * 0.00001, lat=56.88 + (i // 31) * 0.00001)
                for i in range(1600)
            ]
        ],
        {},
    )
    bounds = (24.3, 56.88, 24.31, 56.89)
    for zoom in (4, 8, 11, 12, 16, 20, 24):
        result, _ = index.read_complete("landTransactions", bounds, 500, zoom)
        assert result["complete"] and not result["limited"] and not result["detailComplete"]
        assert result["aggregates"] and result["total"] == represented(result) == 1600
        assert len(result["features"]) <= 500
        assert result["coverageBounds"] == list(bounds)
        assert all(
            bounds[0] <= f["geometry"]["coordinates"][0] <= bounds[2]
            and bounds[1] <= f["geometry"]["coordinates"][1] <= bounds[3]
            for f in result["features"]
        )


def test_viewport_edge_points_never_move_outside_and_exact_bounds_exclude_neighbors():
    west, south, east, north = 24.30001, 56.88001, 24.30003, 56.88003
    points = [feature(i, lng=west, lat=north) for i in range(600)]
    points += [
        feature("east", lng=east, lat=south),
        feature("outside", lng=east + 0.000000001, lat=south),
    ]
    index.publish("newBuildings", [points], {})
    result, _ = index.read_complete("newBuildings", (west, south, east, north), 500, 20)
    assert result["total"] == represented(result) == 601
    assert len(result["features"]) == 2
    aggregate = next(f for f in result["features"] if f["properties"].get("aggregate"))
    assert aggregate["properties"]["coincident"]
    assert aggregate["geometry"]["coordinates"] == pytest.approx([west, north])


def test_aggregate_counts_and_cache_do_not_mix_bbox_kind_or_limit():
    points = [feature(i, lng=24 + (i % 10) * 0.001, lat=57 + (i // 10) * 0.001) for i in range(100)]
    for kind in ("newBuildings", "demolition"):
        index.publish(kind, [points if kind == "newBuildings" else points[:3]], {})
    for kind, total in (("newBuildings", 100), ("demolition", 3)):
        for limit in (1, 3, 10, 500):
            result, _ = index.read_complete(kind, (24, 57, 24.01, 57.01), limit, 4)
            assert represented(result) == result["total"] == total
            assert len(result["features"]) <= limit
    empty, _ = index.read_complete("newBuildings", (25, 57, 26, 58), 1, 4)
    assert empty["total"] == 0 and empty["detailComplete"]


def test_unique_identity_failure_preserves_existing_complete_snapshot():
    import sqlite3

    index.publish("newBuildings", [[feature("original")]], {})
    with pytest.raises(sqlite3.IntegrityError):
        index.publish("newBuildings", [[feature("duplicate"), feature("duplicate")]], {})
    result, _ = index.read_complete("newBuildings", (24, 56, 25, 57), 500, 20)
    assert result["features"][0]["id"] == "original"


def test_rapid_parallel_viewports_and_kinds_keep_exact_counts():
    from concurrent.futures import ThreadPoolExecutor

    points = [
        feature(i, lng=24 + (i % 100) * 0.0001, lat=57 + (i // 100) * 0.0001) for i in range(4000)
    ]
    for kind in ("newBuildings", "landTransactions"):
        index.publish(kind, [points], {})
    queries = [
        (kind, (24 + n * 0.0003, 57, 24.02, 57.02), limit, zoom)
        for kind in ("newBuildings", "landTransactions")
        for n in range(16)
        for limit, zoom in ((10, 4), (500, 20))
    ]

    def check(args):
        kind, bounds, limit, zoom = args
        result, _ = index.read_complete(kind, bounds, limit, zoom)
        exact = sum(
            bounds[0] <= f["geometry"]["coordinates"][0] <= bounds[2]
            and bounds[1] <= f["geometry"]["coordinates"][1] <= bounds[3]
            for f in points
        )
        assert result["total"] == represented(result) == exact
        assert len(result["features"]) <= limit

    with ThreadPoolExecutor(max_workers=12) as pool:
        list(pool.map(check, queries))
    assert len(index._READ_CACHE) <= 32


def test_async_route_coalesces_matching_requests_and_cancels_abandoned_queue(monkeypatch):
    import asyncio
    from concurrent.futures import Future

    from fastapi.responses import JSONResponse

    class Pool:
        def __init__(self):
            self.jobs = []

        def submit(self, *args):
            future = Future()
            self.jobs.append(future)
            return future

    pool = Pool()
    monkeypatch.setattr(layers, "_POINT_POOL", pool)
    monkeypatch.setattr(layers, "_POINT_PENDING", {})
    monkeypatch.setattr(layers, "_POINT_WAITERS", {})

    async def run():
        first = asyncio.create_task(layers.new_buildings("newBuildings", "24,56,25,57", 500, 14))
        second = asyncio.create_task(layers.new_buildings("newBuildings", "24,56,25,57", 500, 14))
        await asyncio.sleep(0)
        assert len(pool.jobs) == 1
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        assert not pool.jobs[0].cancelled()
        pool.jobs[0].set_result(JSONResponse({"complete": True}))
        assert (await second).status_code == 200
        stale = asyncio.create_task(layers.new_buildings("newBuildings", "24,56,25,57", 500, 14))
        await asyncio.sleep(0)
        stale.cancel()
        with pytest.raises(asyncio.CancelledError):
            await stale
        assert pool.jobs[1].cancelled()
        assert not layers._POINT_PENDING and not layers._POINT_WAITERS

    asyncio.run(run())


def test_country_preparation_keeps_exact_centroids_and_counts():
    points = [feature(i, lng=24.30001, lat=56.88001) for i in range(700)]
    index.publish("newBuildings", [points], {})
    result, _ = index.read_complete("newBuildings", (20.9, 55.6, 28.3, 58.15), 500, 4)
    assert result["total"] == represented(result) == 700
    assert result["features"][0]["geometry"]["coordinates"] == pytest.approx([24.30001, 56.88001])
    import sqlite3

    with sqlite3.connect(index.snapshot_path("newBuildings")) as db:
        assert db.execute("SELECT sum(count) FROM viewport_country").fetchone()[0] == 700


def test_changing_zoom_reuses_geometry_cache_but_updates_expansion_without_mutation(monkeypatch):
    index.publish("newBuildings", [[feature(i) for i in range(700)]], {})
    bounds = (24, 56, 25, 57)
    first, _ = index.read_complete("newBuildings", bounds, 500, 4)
    monkeypatch.setattr(
        index.sqlite3, "connect", lambda *a, **k: pytest.fail("zoom alone must not rescan SQLite")
    )
    second, _ = index.read_complete("newBuildings", bounds, 500, 20)
    assert first["features"][0]["properties"]["expansionZoom"] == 6
    assert second["features"][0]["properties"]["expansionZoom"] == 22
    assert represented(first) == represented(second) == 700


def test_async_route_queue_saturation_is_retryable_and_bounded(monkeypatch):
    import asyncio
    from concurrent.futures import Future

    from fastapi import HTTPException

    monkeypatch.setattr(layers, "_POINT_PENDING", {i: Future() for i in range(64)})

    async def run():
        with pytest.raises(HTTPException) as error:
            await layers.new_buildings("newBuildings", "24,56,25,57", 500, 14)
        assert error.value.status_code == 503 and error.value.headers["Retry-After"] == "1"
        assert len(layers._POINT_PENDING) == 64

    asyncio.run(run())


def test_sqlite_query_deadline_interrupts_unbounded_work(monkeypatch):
    import sqlite3
    from types import SimpleNamespace

    points = [
        feature(i, lng=24 + (i % 100) * 0.0001, lat=57 + (i // 100) * 0.0001) for i in range(4000)
    ]
    index.publish("newBuildings", [points], {})
    with sqlite3.connect(index.snapshot_path("newBuildings")) as db:
        db.execute("DROP TABLE viewport_cells_v1")
    calls = iter([0, 5])
    monkeypatch.setattr(index, "time", SimpleNamespace(monotonic=lambda: next(calls, 5)))
    with pytest.raises(sqlite3.OperationalError, match="interrupted"):
        index.read_complete("newBuildings", (24, 57, 24.02, 57.02), 10, 16)


def test_new_request_during_old_queued_cancellation_gets_fresh_future(monkeypatch):
    import asyncio
    from concurrent.futures import Future

    key = ("newBuildings", "24,56,25,57", 500, 14)
    replacement = Future()

    class OldFuture(Future):
        def cancel(self):
            # This callback executes in the gap after the last waiter releases
            # the lock. Model a new caller acquiring it before cancellation.
            assert key not in layers._POINT_PENDING
            layers._POINT_PENDING[key] = replacement
            layers._POINT_WAITERS[replacement] = 1
            return super().cancel()

    old = OldFuture()
    monkeypatch.setattr(layers, "_POINT_PENDING", {})
    monkeypatch.setattr(layers, "_POINT_WAITERS", {})
    from types import SimpleNamespace

    monkeypatch.setattr(layers, "_POINT_POOL", SimpleNamespace(submit=lambda *a: old))

    async def run():
        task = asyncio.create_task(layers.new_buildings(*key))
        await asyncio.sleep(0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert old.cancelled() and not replacement.cancelled()
        assert layers._POINT_PENDING[key] is replacement

    asyncio.run(run())


def test_asgi_disconnect_detaches_queued_waiter_without_handler_task_cancel(monkeypatch):
    import asyncio
    from concurrent.futures import Future
    from types import SimpleNamespace

    from fastapi import Request

    queued = Future()
    monkeypatch.setattr(layers, "_POINT_POOL", SimpleNamespace(submit=lambda *a: queued))
    monkeypatch.setattr(layers, "_POINT_PENDING", {})
    monkeypatch.setattr(layers, "_POINT_WAITERS", {})

    async def run():
        messages = asyncio.Queue()
        request = Request(
            {"type": "http", "method": "GET", "path": "/map", "headers": []}, receive=messages.get
        )
        abandoned = asyncio.create_task(
            layers.new_buildings("newBuildings", "24,56,25,57", 500, 14, request)
        )
        await asyncio.sleep(0)
        await messages.put({"type": "http.request", "body": b"", "more_body": False})
        await messages.put({"type": "http.disconnect"})
        response = await asyncio.wait_for(abandoned, 1)
        assert response.status_code == 499 and not abandoned.cancelled()
        assert queued.cancelled()
        assert not layers._POINT_PENDING and not layers._POINT_WAITERS

    asyncio.run(run())


def test_asgi_disconnect_does_not_cancel_another_live_request(monkeypatch):
    import asyncio
    from concurrent.futures import Future
    from types import SimpleNamespace

    from fastapi import Request
    from fastapi.responses import JSONResponse

    queued = Future()
    monkeypatch.setattr(layers, "_POINT_POOL", SimpleNamespace(submit=lambda *a: queued))
    monkeypatch.setattr(layers, "_POINT_PENDING", {})
    monkeypatch.setattr(layers, "_POINT_WAITERS", {})

    async def run():
        messages = asyncio.Queue()
        request = Request(
            {"type": "http", "method": "GET", "path": "/map", "headers": []}, receive=messages.get
        )
        abandoned = asyncio.create_task(
            layers.new_buildings("newBuildings", "24,56,25,57", 500, 14, request)
        )
        active = asyncio.create_task(layers.new_buildings("newBuildings", "24,56,25,57", 500, 14))
        await asyncio.sleep(0)
        await messages.put({"type": "http.disconnect"})
        assert (await asyncio.wait_for(abandoned, 1)).status_code == 499
        assert not queued.cancelled()
        queued.set_result(JSONResponse({"complete": True}))
        assert (await active).status_code == 200
        assert not layers._POINT_PENDING and not layers._POINT_WAITERS

    asyncio.run(run())


def test_regional_hierarchy_preserves_exact_counts_centroids_and_clipped_edges():
    points = [
        feature(i, lng=23.8 + (i % 100) * 0.015, lat=56.8 + (i // 100) * 0.007) for i in range(6000)
    ]
    index.publish("landTransactions", [points], {})
    import sqlite3

    with sqlite3.connect(index.snapshot_path("landTransactions")) as db:
        assert db.execute(
            "SELECT level,sum(count) FROM viewport_cells_v1 GROUP BY level ORDER BY level"
        ).fetchall() == [(level, 6000) for level in range(11)]
    for offset in (0, 0.00000001, 0.013, 0.029, 0.057):
        bounds = (
            23.850255457309686 + offset,
            56.8134639286061 + offset,
            25.173226826924207 + offset,
            57.1827567105918 + offset,
        )
        result, _ = index.read_complete("landTransactions", bounds, 500, 9)
        matched = [
            f
            for f in points
            if bounds[0] <= f["geometry"]["coordinates"][0] <= bounds[2]
            and bounds[1] <= f["geometry"]["coordinates"][1] <= bounds[3]
        ]
        assert result["total"] == represented(result) == len(matched)
        assert len(result["features"]) <= 500
        # Count-weighted centroids preserve the first moments, not only totals.
        for axis in (0, 1):
            expected = sum(f["geometry"]["coordinates"][axis] for f in matched)
            actual = sum(
                f["geometry"]["coordinates"][axis] * f["properties"].get("point_count", 1)
                for f in result["features"]
            )
            assert actual == pytest.approx(expected, rel=1e-12)
        assert all(
            bounds[0] <= f["geometry"]["coordinates"][0] <= bounds[2]
            and bounds[1] <= f["geometry"]["coordinates"][1] <= bounds[3]
            for f in result["features"]
        )


def test_regional_cells_do_not_double_count_shared_grid_boundary():
    west, south, east, north = index._COUNTRY
    # Place records exactly on nested prepared-grid boundaries and on either side.
    x = west + (east - west) * 64 / 128
    y = south + (north - south) * 64 / 128
    points = [feature(i, lng=x + (-1 if i % 2 else 1) * 1e-10, lat=y) for i in range(700)]
    points += [feature("exact", lng=x, lat=y)]
    index.publish("newBuildings", [points], {})
    for bounds in (
        (x - 0.4, y - 0.12, x + 0.4, y + 0.12),
        (x, y - 0.12, x + 0.4, y + 0.12),
        (x - 0.4, y - 0.12, x, y + 0.12),
    ):
        result, _ = index.read_complete("newBuildings", bounds, 100, 9)
        exact = sum(bounds[0] <= p["geometry"]["coordinates"][0] <= bounds[2] for p in points)
        assert result["total"] == represented(result) == exact
