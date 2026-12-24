"""Official planning import completeness, provenance and local serving boundaries."""

import gzip
import json
import sqlite3

import mapbox_vector_tile
import pytest
from shapely.geometry import Polygon, mapping

from atlas.maps.vector import import_planning as importer
from atlas.maps.vector import planning
from atlas.maps.vector.snapshot import publish_snapshot


def feature(index=1, kind="riskZones", degenerate=False):
    layer, _, sort = importer.LAYERS[kind]
    points = [(2680000, 7760000), (2680100, 7760000), (2680100, 7760100), (2680000, 7760000)]
    if degenerate:
        points = [(2680000, 7760000), (2680100, 7760000), (2680200, 7760000), (2680000, 7760000)]
    return {
        "type": "Feature",
        "id": f"{layer}.{index}",
        "geometry": mapping(Polygon(points)),
        "properties": {
            sort: index,
            "dok_id": 17,
            "kods": "1010100",
            "grupa_kods": "10101",
            "veids": "Official category",
            "ped_izmain": "2026-09-01T00:00:00Z",
            "ds_pers_k": "must not retain",
            "piezimes": "private free text",
        },
    }


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(importer, "ROOT", tmp_path)
    monkeypatch.setattr(planning, "ROOT", tmp_path)
    planning._STORES.clear()


def test_exact_source_geometry_and_official_style_are_retained_without_private_fields():
    source = feature(kind="zoning")
    _sid, _ordinal, geom, props, repaired = importer.parse_feature("zoning", source)
    assert geom.equals(Polygon(source["geometry"]["coordinates"][0]))
    assert props["color"] == "#FFF591" and props["category_code"] == "10101"
    assert props["plan_id"] == 17 and props["source_modified"] == "2026-09-01T00:00:00Z"
    assert "ds_pers_k" not in props and "piezimes" not in props and repaired == 0


@pytest.mark.parametrize(
    "kind,geometry_field",
    [("riskZones", "geom"), ("localPlans", "the_geom"), ("detailedPlans", "the_geom")],
)
def test_page_requests_only_known_fields_and_fixed_filter(kind, geometry_field, monkeypatch):
    seen = []
    monkeypatch.setattr(
        importer,
        "fetch",
        lambda params: seen.append(params) or b'{"type":"FeatureCollection","features":[]}',
    )
    assert importer.page(kind, 1000) == []
    params = seen[0]
    assert params["COUNT"] == 1000 and params["STARTINDEX"] == 1000
    assert geometry_field in params["PROPERTYNAME"].split(",")
    assert "*" not in params["PROPERTYNAME"] and "ds_pers_k" not in params["PROPERTYNAME"]
    assert params["SRSNAME"] == "EPSG:3857"
    assert params.get("CQL_FILTER") == importer.LAYERS[kind][1]


def test_all_source_ids_archived_including_zero_area_without_inventing_polygons(monkeypatch):
    monkeypatch.setattr(importer, "source_count", lambda kind: 2)
    monkeypatch.setattr(
        importer, "page", lambda kind, offset: [feature(1), feature(2, degenerate=True)]
    )
    importer.import_layer("riskZones")
    with sqlite3.connect(importer.ROOT / "riskZones.source.sqlite") as db:
        assert db.execute("SELECT count(*) FROM source").fetchone()[0] == 2
        assert db.execute("SELECT count(*) FROM source WHERE repaired=2").fetchone()[0] == 1
    with sqlite3.connect(importer.ROOT / "riskZones.sqlite") as db:
        assert db.execute("SELECT count(*) FROM features").fetchone()[0] == 1
        meta = json.loads(db.execute("SELECT metadata FROM layers").fetchone()[0])
    assert (
        meta["sourceRecordCount"] == 2
        and meta["featureCount"] == 1
        and meta["omittedGeometryCount"] == 1
    )
    assert planning.manifest()["layers"]["riskZones"]["available"] is True


def test_failed_preparation_preserves_previous_complete_snapshot(monkeypatch):
    target = importer.ROOT / "riskZones.sqlite"
    target.write_bytes(b"previous complete snapshot")
    ready = importer.ROOT / "riskZones.ready.json"
    ready.write_text('{"generation":"old","complete":true}')
    monkeypatch.setattr(importer, "source_count", lambda kind: 1)
    monkeypatch.setattr(importer, "page", lambda kind, offset: [feature(1)])

    def fail_warm(*args, **kwargs):
        raise OSError("Disk full")

    monkeypatch.setattr(importer, "warm_layer", fail_warm)
    with pytest.raises(OSError, match="Disk full"):
        importer.import_layer("riskZones", refresh=True)
    assert target.read_bytes() == b"previous complete snapshot"
    assert json.loads(ready.read_text())["generation"] == "old"
    assert (importer.ROOT / "riskZones.staging.sqlite").exists()


def test_unordered_or_incomplete_pages_never_publish(monkeypatch):
    monkeypatch.setattr(importer, "source_count", lambda kind: 2)
    monkeypatch.setattr(importer, "page", lambda kind, offset: [feature(2), feature(1)])
    with pytest.raises(ValueError, match="ordered"):
        importer.import_layer("riskZones")
    assert not (importer.ROOT / "riskZones.sqlite").exists()
    with sqlite3.connect(importer.ROOT / "riskZones.staging.sqlite") as db:
        assert db.execute("SELECT count(*) FROM source").fetchone()[0] == 0


def test_changed_source_count_does_not_publish(monkeypatch):
    counts = iter([2, 3])
    monkeypatch.setattr(importer, "source_count", lambda kind: next(counts))
    monkeypatch.setattr(importer, "page", lambda kind, offset: [feature(1), feature(2)])
    with pytest.raises(ValueError, match="count changed"):
        importer.import_layer("riskZones")
    assert not (importer.ROOT / "riskZones.sqlite").exists()


def test_interrupted_import_resumes_committed_source_ids_only(monkeypatch):
    monkeypatch.setattr(importer, "PAGE_SIZE", 1)
    monkeypatch.setattr(importer, "source_count", lambda kind: 3)

    def interrupted(kind, offset):
        if offset == 1:
            raise OSError("upstream unavailable")
        return [feature(offset + 1)]

    monkeypatch.setattr(importer, "page", interrupted)
    with pytest.raises(OSError, match="upstream unavailable"):
        importer.import_layer("riskZones")
    with sqlite3.connect(importer.ROOT / "riskZones.staging.sqlite") as db:
        assert db.execute("SELECT ordinal FROM source").fetchall() == [(1,)]
    seen = []
    monkeypatch.setattr(
        importer, "page", lambda kind, offset: seen.append(offset) or [feature(offset + 1)]
    )
    importer.import_layer("riskZones")
    assert sorted(seen) == [1, 2]
    with sqlite3.connect(importer.ROOT / "riskZones.source.sqlite") as db:
        assert db.execute("SELECT count(*) FROM source").fetchone()[0] == 3


def test_manifest_activates_only_matching_prepared_generation_and_local_tiles(monkeypatch):
    geom = Polygon([(2680000, 7760000), (2680100, 7760000), (2680100, 7760100), (2680000, 7760000)])
    publish_snapshot(
        importer.ROOT / "riskZones.sqlite",
        {"riskZones": {"complete": True, "sourceUrl": importer.CATALOG}},
        [
            {
                "kind": "riskZones",
                "source_id": "riska_teritorijas.1",
                "geometry": geom,
                "properties": {"code": "verified"},
            }
        ],
    )
    assert planning.manifest()["layers"]["riskZones"]["available"] is False
    store = planning.store("riskZones")
    generation = store.manifest()["generation"]
    (importer.ROOT / "riskZones.ready.json").write_text(
        json.dumps({"generation": generation, "complete": True})
    )
    assert planning.manifest()["layers"]["riskZones"]["available"] is True
    monkeypatch.setattr(
        importer, "fetch", lambda *a: pytest.fail("local navigation never uses official network")
    )
    z = 16
    x = int((2680000 + 20037508.342789244) / (40075016.68557849) * 2**z)
    y = int((20037508.342789244 - 7760000) / 40075016.68557849 * 2**z)
    tile = mapbox_vector_tile.decode(gzip.decompress(store.tile(generation, z, x, y)))
    assert tile["riskZones"]["features"][0]["properties"]["code"] == "verified"
    obj = planning.get_object("riskZones", "riska_teritorijas.1")
    assert (
        obj["geometry"]["type"] == "Polygon" and obj["properties"]["sourceUrl"] == importer.CATALOG
    )
