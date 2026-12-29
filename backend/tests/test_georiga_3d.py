import gzip
import json
import struct

import mapbox_vector_tile
import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from atlas.maps.georiga import import_3d_dtm, import_3d_lod1, import_3d_lod2, relief
from atlas.maps.georiga import layers_3d as routes
from atlas.maps.georiga import models_3d as g
from atlas.maps.vector.store import VectorStore

E0, N0 = 506010.0, 312010.0  # Vecrīga, LKS-92 TM


def gable_house(e, n, base=5.0, width=10.0, depth=8.0, eaves=6.0, ridge=4.0):
    """Closed triangulated house: floor, four walls, two roof planes, two gables."""
    x0, x1, y0, y1 = e, e + width, n, n + depth
    zb, ze, zr = base, base + eaves, base + eaves + ridge
    ym = (y0 + y1) / 2
    quads = [
        [(x0, y0, zb), (x0, y1, zb), (x1, y1, zb), (x1, y0, zb)],  # floor (down)
        [(x0, y0, zb), (x1, y0, zb), (x1, y0, ze), (x0, y0, ze)],  # south wall
        [(x1, y1, zb), (x0, y1, zb), (x0, y1, ze), (x1, y1, ze)],  # north wall
        [(x0, y0, ze), (x1, y0, ze), (x1, ym, zr), (x0, ym, zr)],  # south roof
        [(x1, y1, ze), (x0, y1, ze), (x0, ym, zr), (x1, ym, zr)],  # north roof
    ]
    polygons = list(quads)
    # East and west walls as pentagons (gable ends), concave-safe triangulation.
    polygons.append([(x1, y0, zb), (x1, y1, zb), (x1, y1, ze), (x1, ym, zr), (x1, y0, ze)])
    polygons.append([(x0, y1, zb), (x0, y0, zb), (x0, y0, ze), (x0, ym, zr), (x0, y1, ze)])
    return polygons


def citygml(objects, attributes=None):
    """Minimal GEO RĪGA style CityGML: EPSG:3059 in (northing, easting) order."""
    members = []
    for index, polygons in enumerate(objects, 1):
        surfaces = []
        for polygon in polygons:
            ring = [*polygon, polygon[0]]
            pos = " ".join(f"{n} {e} {z}" for e, n, z in ring)
            surfaces.append(
                f"<gml:surfaceMember><gml:Polygon><gml:exterior><gml:LinearRing>"
                f"<gml:posList>{pos}</gml:posList></gml:LinearRing></gml:exterior></gml:Polygon></gml:surfaceMember>"
            )
        extra = "".join(
            f'<gen:doubleAttribute name="{k}"><gen:value>{v}</gen:value></gen:doubleAttribute>'
            for k, v in (attributes or {}).items()
        )
        members.append(
            f'<core:cityObjectMember><gen:GenericCityObject><gen:intAttribute name="OBJECTID"><gen:value>{index}</gen:value>'
            f'</gen:intAttribute>{extra}<gen:lod4Geometry><gml:MultiSurface srsName="EPSG:3059" srsDimension="3">'
            f"{''.join(surfaces)}</gml:MultiSurface></gen:lod4Geometry></gen:GenericCityObject></core:cityObjectMember>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?><core:CityModel xmlns:core="http://www.opengis.net/citygml/2.0" '
        'xmlns:gen="http://www.opengis.net/citygml/generics/2.0" xmlns:gml="http://www.opengis.net/gml">'
        + "".join(members)
        + "</core:CityModel>"
    ).encode()


# ---------------------------------------------------------------- relief


def test_contours_of_a_cone_are_closed_rings_at_the_right_radius():
    y, x = np.mgrid[0:41, 0:41]
    cone = 10 - np.hypot(x - 20, y - 20) / 2
    lines = relief.contour_lines(cone, 5.0)
    assert len(lines) == 1
    ring = lines[0]
    assert np.allclose(ring[0], ring[-1])
    radius = np.hypot(ring[:, 1] - 20, ring[:, 0] - 20)
    assert np.allclose(radius, 10, atol=0.35)


def test_contours_skip_missing_cells_and_levels_are_inside_the_range():
    grid = np.tile(np.arange(10, dtype=float), (6, 1))
    grid[:, 4] = np.nan
    lines = relief.contour_lines(grid, 2.5)
    assert len(lines) == 1 and np.allclose(lines[0][:, 1], 2.5)
    assert relief.contour_lines(grid, 4.5) == []
    assert relief.contour_levels(0.2, 3.0, 1.0) == [1.0, 2.0]
    assert relief.contour_levels(np.nan, 3, 1) == []


def test_hillshade_is_neutral_on_flat_ground_and_lit_on_north_west_slopes():
    flat = np.full((8, 8), 7.0)
    assert np.allclose(relief.hillshade(flat, 1.0), np.sin(np.radians(45)))
    _, x = np.mgrid[0:8, 0:8].astype(float)
    rising_east = x * 0.5  # faces west, towards the north-west light
    rising_west = -x * 0.5
    assert relief.hillshade(rising_east, 1.0)[4, 4] > relief.hillshade(rising_west, 1.0)[4, 4]
    rgba = relief.shade_rgba(relief.hillshade(flat, 1.0))
    assert rgba[..., 3].max() == 0  # flat ground stays clear


def test_blur_and_block_mean_keep_gaps_empty():
    grid = np.arange(16, dtype=np.float32).reshape(4, 4)
    grid[0, 0] = np.nan
    blurred = relief.nan_box_blur(grid, 1)
    assert np.isnan(blurred[0, 0]) and np.isfinite(blurred[1:, 1:]).all()
    mean = relief.block_mean(grid, 2)
    assert mean.shape == (2, 2) and mean[0, 0] == pytest.approx((1 + 4 + 5) / 3)


# ---------------------------------------------------------------- geometry


def test_citygml_axes_are_swapped_and_polygons_triangulated(tmp_path):
    path = tmp_path / "area_lod2.gml"
    path.write_bytes(citygml([gable_house(E0, N0)]))
    with g.open_citygml(path) as stream:
        (item,) = list(g.iter_city_objects(stream))
    assert item.attributes == {"OBJECTID": 1}
    assert item.triangles.shape == (5 * 2 + 2 * 3, 3, 3)
    assert item.triangles[..., 0].min() == pytest.approx(E0)
    assert item.triangles[..., 1].min() == pytest.approx(N0)


def test_coordinates_outside_riga_are_rejected(tmp_path):
    path = tmp_path / "x.gml"
    path.write_bytes(citygml([gable_house(300000, 200000)]))
    with g.open_citygml(path) as stream, pytest.raises(ValueError, match="Rīga"):
        list(g.iter_city_objects(stream))


def test_concave_polygon_triangulates_without_covering_the_notch():
    l_shape = np.array(
        [(0, 0, 0), (4, 0, 0), (4, 1, 0), (1, 1, 0), (1, 4, 0), (0, 4, 0)], dtype=float
    )
    triangles = g.triangulate(l_shape + np.array([E0, N0, 0]))
    area = sum(abs(np.cross(t[1] - t[0], t[2] - t[0])[2]) / 2 for t in triangles)
    assert area == pytest.approx(7.0)


def test_building_drops_the_ground_plate_and_measures_heights():
    triangles = []
    for polygon in gable_house(E0, N0):
        triangles += g.triangulate(np.array(polygon))
    model = g.building(np.array(triangles))
    assert model.base == pytest.approx(5.0) and model.top == pytest.approx(15.0)
    assert len(model.triangles) == len(triangles) - 2  # floor quad = 2 triangles
    assert model.footprint.area == pytest.approx(80.0, rel=1e-3)
    assert model.roof.sum() == 4
    assert 11 < model.roof_mean < 15


def test_b3dm_is_a_valid_rtc_tile_with_an_unlit_palette():
    triangles = np.array([g.triangulate(np.array(p)) for p in gable_house(E0, N0)[1:3]]).reshape(
        -1, 3, 3
    )
    triangles[..., 2] -= 5
    data = g.mesh_b3dm(
        [(triangles, np.full(len(triangles), 10, np.uint8), np.zeros(len(triangles), bool))],
        (E0, N0),
    )
    magic, version, length, feature_json, *_ = struct.unpack_from("<4sIIIIII", data)
    assert magic == b"b3dm" and version == 1 and length == len(data)
    feature = json.loads(data[28 : 28 + feature_json])
    assert len(feature["RTC_CENTER"]) == 3
    glb = data[28 + feature_json :]
    json_length = struct.unpack_from("<I", glb, 12)[0]
    document = json.loads(glb[20 : 20 + json_length])
    assert document["materials"][0]["extensions"] == {"KHR_materials_unlit": {}}
    positions = document["accessors"][0]
    assert positions["count"] == 8  # two walls share no vertices with each other
    assert max(abs(v) for v in positions["max"] + positions["min"]) < 30


def test_coverage_runs_merge_neighbouring_blocks():
    runs = g.coverage_runs({(506, 312), (507, 312), (509, 312), (506, 313)}, 1000)
    assert len(runs) == 3
    west, south, east, north = runs[0]
    assert west < east and south < north and 24.0 < west < 24.2


# ---------------------------------------------------------------- end to end


def api_client():
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(g, "STORE", tmp_path)
    monkeypatch.setattr(g, "SOURCES", tmp_path / "sources")
    monkeypatch.setattr(g, "LOD2_PATH", tmp_path / "lod2.sqlite")
    monkeypatch.setattr(g, "LOD1_PATH", tmp_path / "lod1.sqlite")
    monkeypatch.setattr(g, "DTM_PATH", tmp_path / "dtm.sqlite")
    routes._metadata_for.cache_clear()
    routes._grid_chunk.cache_clear()
    return tmp_path


def fake_package(store, kind, name, body):
    source = store / "sources" / kind
    source.mkdir(parents=True, exist_ok=True)
    (source / name).write_bytes(body)
    return {
        "title": "test",
        "resources": [
            {
                "id": name.split("_lod")[0],
                "label": "Vecpilsēta",
                "file": name,
                "url": f"https://data.gov.lv/{name}",
                "size": len(body),
                "modified": "2024-02-14T10:00:00",
            }
        ],
    }


def test_lod2_import_publishes_tiles_and_serves_building_lookup(store, monkeypatch):
    houses = [gable_house(E0, N0), gable_house(E0 + 300, N0 + 40, ridge=0.0)]
    package = fake_package(store, "lod2", "vecpilseta_lod2.gml", citygml(houses))
    monkeypatch.setattr(g, "ckan_resources", lambda dataset: package)
    monkeypatch.setattr(
        g, "download", lambda resource, directory: (directory / resource["file"], "ab" * 32)
    )
    report = import_3d_lod2.import_lod2()
    assert report["buildings"] == 2 and report["tiles"]["cells"]["count"] == 2
    assert not list(store.glob("lod2-*"))  # staging files are gone

    client = api_client()
    manifest = client.get("/api/v1/map/georiga-3d/manifest").json()
    lod2 = manifest["lod2"]
    assert lod2["available"] and lod2["buildings"] == 2 and lod2["coverage"]
    tileset = client.get(lod2["tileset"]).json()
    blocks = tileset["root"]["children"]
    cell = blocks[0]["children"][0]["content"]["uri"]
    base = lod2["tileset"].rsplit("/", 1)[0]
    tile = client.get(f"{base}/{cell}")
    assert tile.status_code == 200 and tile.headers["content-encoding"] == "gzip"
    assert tile.content[:4] == b"b3dm"  # TestClient decodes the gzip body
    assert client.get(f"/api/v1/map/georiga-3d/lod2/0000000000000000/{cell}").status_code == 404
    assert client.get(f"{base}/cells/..%2Fx.b3dm").status_code == 404

    lng, lat = g.TO_WGS.transform(E0 + 5, N0 + 4)
    found = client.get(f"/api/v1/map/georiga-3d/lod2/building?lng={lng}&lat={lat}").json()
    assert found["height"] == 10.0 and found["base"] == 5.0 and found["footprintArea"] == 80
    assert found["area"] == "Vecpilsēta" and found["id"] == "vecpilseta-1"
    lng, lat = g.TO_WGS.transform(E0 + 100, N0 + 100)
    assert (
        client.get(f"/api/v1/map/georiga-3d/lod2/building?lng={lng}&lat={lat}").status_code == 404
    )


def test_lod1_import_keeps_published_heights(store, monkeypatch):
    package = fake_package(store, "lod1", "riga_lod1.zip", b"")
    import zipfile

    archive = store / "sources" / "lod1" / "riga_lod1.zip"
    with zipfile.ZipFile(archive, "w") as zipped:
        zipped.writestr(
            "RIGA_LOD1.gml",
            citygml([gable_house(E0, N0, ridge=0)], {"BASEELEV": 5.0, "BLDGHEIGHT": 6.2}),
        )
    package["resources"][0]["size"] = archive.stat().st_size
    monkeypatch.setattr(g, "ckan_resources", lambda dataset: package)
    monkeypatch.setattr(g, "download", lambda resource, directory: (archive, "cd" * 32))
    report = import_3d_lod1.import_lod1()
    assert report["buildings"] == 1 and report["height_mismatch"] == 0
    store_ = VectorStore(
        g.LOD1_PATH, ("georigaLod1",), "/api/v1/map/georiga-3d/lod1", maxzoom=16, tight_bounds=True
    )
    monkeypatch.setattr(routes, "lod1_store", store_)
    manifest = routes.lod1_manifest()
    assert manifest["available"] and manifest["coverage"] and manifest["buildings"] == 1
    from atlas.maps.tiles import tile_index

    lng, lat = g.TO_WGS.transform(E0 + 5, N0 + 4)
    x, y = tile_index(lng, lat, 16)
    tile = mapbox_vector_tile.decode(gzip.decompress(store_.tile(manifest["generation"], 16, x, y)))
    properties = tile["georigaLod1"]["features"][0]["properties"]
    assert properties["height"] == 6.2 and properties["base"] == 5.0 and properties["objectid"] == 1
    store_.pool.shutdown(wait=True)


def test_dtm_products_and_elevation_lookup(store, monkeypatch):
    size = 250
    y, x = np.mgrid[0:size, 0:size]
    grid = (8 + np.hypot(x - 125, y - 125) / 25).astype(np.float32)  # a gentle bowl
    grid[:10, :10] = np.nan
    west, north = 506000.0, 312500.0
    sheet = {"name": "4311-32.1", "bounds": [west, north - 250, west + 250, north]}
    monkeypatch.setattr(g, "dtm_sheets", lambda: [sheet])
    monkeypatch.setattr(
        import_3d_dtm,
        "dtm_grids",
        lambda sheets, step, workers: (
            {"4311-32.1": (sheet["bounds"], grid)},
            [{**sheet, "etag": "e1"}],
        ),
    )
    monkeypatch.setattr(import_3d_dtm, "HILLSHADE_ZOOMS", range(15, 17))
    monkeypatch.setattr(import_3d_dtm, "CONTOUR_ZOOMS", range(15, 17))
    report = import_3d_dtm.import_dtm(step=1.0)
    assert (
        report["products"]["hillshade"]["tiles"] > 0 and report["products"]["contours"]["tiles"] > 0
    )
    client = api_client()
    manifest = client.get("/api/v1/map/georiga-3d/manifest").json()["dtm"]
    assert manifest["available"] and manifest["elevation"][0] == pytest.approx(8.0, abs=0.1)

    lng, lat = g.TO_WGS.transform(west + 125.5, north - 125.5)
    value = client.get(f"/api/v1/map/georiga-3d/dtm/elevation?lng={lng}&lat={lat}").json()
    assert (
        value["elevation"] == pytest.approx(8.0, abs=0.05) and value["heightSystem"] == "LAS-2000.5"
    )
    lng, lat = g.TO_WGS.transform(west + 2, north - 2)  # the missing corner
    assert (
        client.get(f"/api/v1/map/georiga-3d/dtm/elevation?lng={lng}&lat={lat}").status_code == 404
    )

    from atlas.maps.tiles import tile_index

    lng, lat = g.TO_WGS.transform(west + 125, north - 125)
    x, y = tile_index(lng, lat, 16)
    shade = client.get(f"/api/v1/map/georiga-3d/dtm/hillshade/16/{x}/{y}.webp")
    assert shade.status_code == 200 and shade.headers["content-type"] == "image/webp"
    empty = client.get("/api/v1/map/georiga-3d/dtm/hillshade/16/0/0.webp")
    assert empty.headers["content-type"] == "image/png"  # transparent, never an error
    contours = client.get(f"/api/v1/map/georiga-3d/dtm/contours/16/{x}/{y}.mvt")
    decoded = mapbox_vector_tile.decode(contours.content)
    levels = {f["properties"]["ele"] for f in decoded["contours"]["features"]}
    assert levels and all(8 < level <= 15 for level in levels)


def test_missing_products_are_reported_unavailable(store):
    client = api_client()
    manifest = client.get("/api/v1/map/georiga-3d/manifest").json()
    assert manifest["lod2"] == {"available": False} and manifest["dtm"] == {"available": False}
    assert client.get("/api/v1/map/georiga-3d/lod2/building?lng=24.1&lat=56.95").status_code == 404
    assert client.get("/api/v1/map/georiga-3d/dtm/elevation?lng=24.1&lat=56.95").status_code == 404
    assert client.get("/api/v1/map/georiga-3d/dtm/contours/14/9289/5023.mvt").status_code == 200


def test_dtm_steps_that_do_not_make_whole_aligned_chunks_are_refused_before_download(
    store, monkeypatch
):
    west, north = 500000.0, 327500.0
    sheet = {"name": "4311-32.1", "bounds": [west, north - 2500, west + 2500, north]}
    monkeypatch.setattr(g, "dtm_sheets", lambda: [sheet])

    def no_download(*args):
        raise AssertionError("sampled before the step was validated")

    monkeypatch.setattr(import_3d_dtm, "dtm_grids", no_download)
    with pytest.raises(ValueError, match="whole 250-cell chunks"):
        import_3d_dtm.import_dtm(step=4.9)  # 2500 m / 4.9 m = 510.2 cells: a 250 x 10 edge block


def test_elevation_never_reshapes_a_short_chunk_into_another_square(store):
    import sqlite3
    import zlib

    # A 250 x 10 block holds 2500 values, as many as a 50 x 50 one: reading it as a
    # square would answer with a height 80 rows away.
    west, north = 500000.0, 327500.0
    block = (np.indices((250, 10))[0] * 100).astype("<i2")  # height (cm) = row
    db = sqlite3.connect(g.DTM_PATH)
    db.executescript(
        "CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL);"
        "CREATE TABLE grid(col INTEGER, row INTEGER, data BLOB NOT NULL, PRIMARY KEY(col, row));"
    )
    db.execute("INSERT INTO grid VALUES(0,0,?)", (zlib.compress(block.tobytes()),))
    metadata = {
        "complete": "true",
        "generation": "g",
        "step": "1.0",
        "west": str(west),
        "north": str(north),
    }
    db.executemany("INSERT INTO metadata VALUES(?,?)", {**metadata, "chunk": "250"}.items())
    db.commit()
    db.close()
    lng, lat = g.TO_WGS.transform(west + 5.5, north - 20.5)  # row 20, column 5
    assert routes.elevation_at(lng, lat) is None


def test_lod2_import_without_any_usable_building_fails_clearly(store, monkeypatch):
    package = fake_package(store, "lod2", "vecpilseta_lod2.gml", citygml([gable_house(E0, N0)]))
    monkeypatch.setattr(g, "ckan_resources", lambda dataset: package)
    monkeypatch.setattr(
        g, "download", lambda resource, directory: (directory / resource["file"], "ab" * 32)
    )
    monkeypatch.setattr(g, "building", lambda triangles: None)
    with pytest.raises(ValueError, match="no usable LOD2 buildings"):
        import_3d_lod2.import_lod2()
    assert not list(store.glob("lod2-*")) and not g.LOD2_PATH.exists()


def test_dtm_import_without_finite_heights_fails_instead_of_writing_infinity(store, monkeypatch):
    grid = np.full((250, 250), np.nan, dtype=np.float32)
    west, north = 506000.0, 312500.0
    sheet = {"name": "4311-32.1", "bounds": [west, north - 250, west + 250, north]}
    monkeypatch.setattr(g, "dtm_sheets", lambda: [sheet])
    monkeypatch.setattr(
        import_3d_dtm,
        "dtm_grids",
        lambda sheets, step, workers: (
            {"4311-32.1": (sheet["bounds"], grid)},
            [{**sheet, "etag": "e1"}],
        ),
    )
    with pytest.raises(ValueError, match="no finite heights"):
        import_3d_dtm.import_dtm(step=1.0)
    assert not list(store.glob("dtm-*")) and not g.DTM_PATH.exists()


def test_overview_roof_survives_a_shape_geos_cannot_triangulate(monkeypatch):
    def refuse(_polygon):
        raise g.GEOSException("Unable to find shell join index with interior join line")

    monkeypatch.setattr(g.shapely, "constrained_delaunay_triangles", refuse)
    hole = [(4, 4), (6, 4), (6, 6), (4, 6)]
    courtyard = g.Polygon([(0, 0), (10, 0), (10, 10), (0, 10)], [hole])
    assert sum(t.area for t in g._roof_triangles(courtyard)) == pytest.approx(96)
