import json
import sqlite3
import struct

import pytest
from shapely import to_wkb
from shapely.geometry import Polygon, mapping

from atlas.maps.vector.import_floods import SERVICES, validate_page
from atlas.maps.vector.import_forest import stem_code, validate_archive
from atlas.maps.vector.import_noise import (
    NOISE_COLORS,
    category_properties,
    gpkg_geometry,
)


def test_gpkg_decodes_exact_polygon_and_rejects_wrong_crs_and_empty():
    geom = Polygon([(1, 2), (4, 2), (4, 5), (1, 2)])
    raw = b"GP\x00\x01" + struct.pack("<i", 3035) + to_wkb(geom)
    assert gpkg_geometry(raw).equals_exact(geom, 0)
    with pytest.raises(ValueError, match="CRS"):
        gpkg_geometry(raw[:4] + struct.pack("<i", 4326) + raw[8:])
    with pytest.raises(ValueError, match="Empty"):
        gpkg_geometry(raw[:3] + b"\x11" + raw[4:])
    with pytest.raises(ValueError):
        gpkg_geometry(b"bad")


def test_gpkg_envelope_is_skipped_not_mistaken_for_geometry():
    geom = Polygon([(1, 2), (4, 2), (4, 5), (1, 2)])
    raw = b"GP\x00\x03" + struct.pack("<i", 3035) + struct.pack("<dddd", 1, 4, 2, 5) + to_wkb(geom)
    assert gpkg_geometry(raw).equals_exact(geom, 0)


def test_actual_noise_bands_preserved_with_unbounded_high_band():
    assert category_properties(" Lden6064", "Lden") == {
        "category": "Lden6064",
        "indicator": "Lden",
        "db_min": 60,
        "db_max": 64,
    }
    assert category_properties("LnightGreaterThan70", "Lnight")["db_max"] is None
    with pytest.raises(ValueError):
        category_properties("Lden6064", "Lnight")
    with pytest.raises(ValueError):
        category_properties("Lden6070", "Lden")
    assert NOISE_COLORS["noiseRiga"]["Lden5054"] == "#ffebd6"
    assert NOISE_COLORS["noiseRigaNight"]["Lnight4044"] == "#d6d6ff"
    assert NOISE_COLORS["noiseRail"]["Lden5054"] != "#ffebd6"


def flood_page(ids):
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"objectid": i},
                "geometry": mapping(
                    Polygon(
                        [
                            (2700000, 7700000),
                            (2701000, 7700000),
                            (2700000, 7701000),
                            (2700000, 7700000),
                        ]
                    )
                ),
            }
            for i in ids
        ],
    }


def test_flood_page_requires_exact_complete_id_set():
    assert len(validate_page(flood_page([2, 3]), [2, 3])) == 2
    for actual in ([2], [2, 2], [2, 3, 4]):
        with pytest.raises(ValueError):
            validate_page(flood_page(actual), [2, 3])
    truncated = flood_page([2, 3])
    truncated["exceededTransferLimit"] = True
    with pytest.raises(ValueError):
        validate_page(truncated, [2, 3])


def test_current_flood_scenarios_match_third_cycle_100year_not_future():
    assert SERVICES["floodSpring"] == (
        "Pavasara_pludu_kartes_3_cikls",
        2,
        "Pavasara_palu_100_3_cikls",
    )
    assert all("100_3_cikls" in name for _, _, name in SERVICES.values())


def test_forest_archive_rejects_traversal_and_missing_components():
    def members(names):
        return [(name, 0) for name in names]

    with pytest.raises(ValueError):
        validate_archive("austrumu", members(["../evil.shp"]))
    with pytest.raises(ValueError):
        validate_archive("austrumu", members(["austrumu/../evil.shp"]))
    with pytest.raises(ValueError):
        validate_archive("austrumu", members(["centra/nodala2651.shp"]))
    with pytest.raises(ValueError):
        validate_archive("austrumu", members(["2651.shp"]))
    with pytest.raises(ValueError):
        validate_archive("austrumu", [("austrumu/nodala2651.dbf", 15 * 1024**3)])
    assert validate_archive(
        "austrumu", members(["2651" + ext for ext in (".shp", ".shx", ".dbf", ".prj", ".cpg")])
    ) == ["2651"]
    # VMD's 7-Zip layout since October 2026: a region folder and nodala<code> stems; IDs keep the code.
    current = members(
        [
            "austrumu/",
            *("austrumu/nodala2651" + ext for ext in (".shp", ".shx", ".dbf", ".prj", ".cpg")),
        ]
    )
    assert validate_archive("austrumu", current) == ["austrumu/nodala2651"]
    assert validate_archive("austrumu", [*current, ("austrumu/nodala2651.qmd", 1889)]) == [
        "austrumu/nodala2651"
    ]
    assert stem_code("austrumu/nodala2651") == stem_code("2651") == "2651"


def test_forest_archive_listing_and_extraction_use_bsdtar(tmp_path):
    import shutil
    import subprocess

    if not shutil.which("bsdtar"):
        pytest.skip("bsdtar is not installed")
    from atlas.maps.vector import import_forest as forest

    folder = tmp_path / "austrumu"
    folder.mkdir()
    for ext in (".shp", ".shx", ".dbf", ".prj", ".cpg"):
        (folder / ("nodala2651" + ext)).write_bytes(b"x" * 7)
    archive = tmp_path / "austrumu.7z"
    subprocess.run(
        ["bsdtar", "--format", "7zip", "-cf", str(archive), "-C", str(tmp_path), "austrumu"],
        check=True,
    )
    assert ("austrumu/nodala2651.dbf", 7) in forest.archive_members(archive)
    original = forest.SOURCE_DIR
    forest.SOURCE_DIR = tmp_path
    try:
        with forest.extracted("austrumu", archive) as (out, stems):
            assert (
                stems == ["austrumu/nodala2651"]
                and (out / "austrumu/nodala2651.dbf").read_bytes() == b"x" * 7
            )
        assert not out.exists()
    finally:
        forest.SOURCE_DIR = original


def test_forest_category_keeps_inventory_distinction():
    from atlas.maps.vector.import_forest import LAND_CATEGORIES

    assert LAND_CATEGORIES["10"] == "Mežaudze"
    assert LAND_CATEGORIES["14"] == "Izcirtums"
    assert LAND_CATEGORIES["21"] == "Sūnu purvs"


def test_forest_merge_preserves_exact_wkb_and_is_atomic(tmp_path):
    from atlas.maps.vector.import_forest import combine_snapshots
    from atlas.maps.vector.snapshot import publish_snapshot

    paths = []
    geom = Polygon([(2700000, 7700000), (2700100, 7700000), (2700000, 7700100), (2700000, 7700000)])
    for n in range(2):
        p = tmp_path / f"{n}.sqlite"
        paths.append(p)
        publish_snapshot(
            p,
            {"forestStands": {}},
            [
                {
                    "kind": "forestStands",
                    "source_id": str(n),
                    "geometry": geom,
                    "properties": {"category": "14"},
                }
            ],
        )
    target = tmp_path / "merged.sqlite"
    result = combine_snapshots(paths, {"forestStands": {"geometryType": "Polygon"}}, target)
    assert result["counts"]["forestStands"] == 2
    with sqlite3.connect(target) as db:
        rows = db.execute("SELECT geometry,properties FROM features").fetchall()
        assert all(raw == to_wkb(geom) for raw, _ in rows)
        assert all(
            json.loads(props)["category"] == "Izcirtums"
            and json.loads(props)["category_code"] == "14"
            for _, props in rows
        )
        assert db.execute("SELECT count(*) FROM spatial").fetchone()[0] == 2
    before = target.read_bytes()
    with sqlite3.connect(paths[1]) as db:
        db.execute("DELETE FROM spatial")
    with pytest.raises(ValueError, match="Incomplete"):
        combine_snapshots(paths, {"forestStands": {}}, target)
    assert target.read_bytes() == before


def test_native_esri_rings_preserve_holes_and_reject_wrong_crs():
    from shapely.geometry import shape

    from atlas.maps.vector.import_floods import native_geojson

    # ESRI outer rings clockwise, holes counterclockwise.
    data = {
        "geometryType": "esriGeometryPolygon",
        "spatialReference": {"wkid": 3059},
        "features": [
            {
                "attributes": {"objectid": 17},
                "geometry": {
                    "rings": [
                        [
                            [500000, 300000],
                            [500000, 301000],
                            [501000, 301000],
                            [501000, 300000],
                            [500000, 300000],
                        ],
                        [
                            [500250, 300250],
                            [500750, 300250],
                            [500750, 300750],
                            [500250, 300750],
                            [500250, 300250],
                        ],
                    ]
                },
            }
        ],
    }
    result = native_geojson(data)
    geometry = shape(result["features"][0]["geometry"])
    assert len(geometry.interiors) == 1
    assert result["features"][0]["properties"]["objectid"] == 17
    assert geometry.is_valid
    data["spatialReference"]["wkid"] = 4326
    with pytest.raises(ValueError, match="CRS"):
        native_geojson(data)


def test_quantized_flood_delta_coordinates_are_decoded_and_disclosed():
    from pyproj import Transformer
    from shapely.geometry import shape

    from atlas.maps.vector.import_floods import native_geojson

    data = {
        "geometryType": "esriGeometryPolygon",
        "spatialReference": {"wkid": 3059},
        "transform": {
            "originPosition": "upperLeft",
            "scale": [0.01, 0.01],
            "translate": [500000, 301000],
        },
        "features": [
            {
                "attributes": {"objectid": 1},
                "geometry": {
                    "rings": [[[0, 100000], [0, -100000], [100000, 0], [0, 100000], [-100000, 0]]]
                },
            }
        ],
    }
    result = native_geojson(data)
    geom = shape(result["features"][0]["geometry"])
    transform = Transformer.from_crs(3059, 3857, always_xy=True)
    assert geom.bounds == pytest.approx(
        (*transform.transform(500000, 300000), *transform.transform(501000, 301000))
    )
    assert result["features"][0]["properties"]["source_coordinate_grid_m"] == 0.01
    data["transform"]["scale"] = [1, 1]
    with pytest.raises(ValueError, match="quantization"):
        native_geojson(data)


def test_exact_subdivision_preserves_area_and_holes():
    from shapely.ops import unary_union

    from atlas.maps.vector.import_floods import subdivide_geometry

    geom = Polygon(
        [(0, 0), (4000, 0), (4000, 4000), (0, 4000), (0, 0)],
        holes=[[(1500, 1500), (2500, 1500), (2500, 2500), (1500, 2500), (1500, 1500)]],
    )
    parts = list(subdivide_geometry(geom, max_vertices=4, max_span=1000))
    assert len(parts) > 1
    assert unary_union(parts).equals(geom)
    assert sum(part.area for part in parts) == geom.area


def test_subdivision_repairs_source_self_touch_without_filling_holes():
    from shapely import make_valid
    from shapely.ops import unary_union

    from atlas.maps.vector.import_floods import subdivide_geometry

    # Self-touching exterior and a legitimate interior hole.
    geom = Polygon(
        [(0, 0), (2000, 0), (2000, 500), (1500, 500), (2000, 500), (2000, 2000), (0, 2000), (0, 0)],
        holes=[[(200, 200), (800, 200), (800, 800), (200, 800), (200, 200)]],
    )
    expected = make_valid(geom, method="structure", keep_collapsed=False)
    parts = list(subdivide_geometry(geom, max_vertices=4, max_span=500))
    combined = unary_union(parts)
    assert all(p.is_valid for p in parts)
    assert combined.equals(expected)
    assert sum(p.area for p in parts) == expected.area
