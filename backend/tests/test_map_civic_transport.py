import io
import json
import sqlite3
import struct
import zipfile

import pytest
from pyproj import Transformer
from shapely.geometry import LineString, Point, Polygon

from atlas.maps.mobility import civic_transport as civic
from atlas.maps.mobility import import_civic_transport as importer


def gpkg(tmp_path, geometry_type, rows, srid=3059):
    path = tmp_path / (geometry_type + ".gpkg")
    connection = sqlite3.connect(path)
    connection.execute(
        "CREATE TABLE gpkg_geometry_columns (table_name TEXT, column_name TEXT, geometry_type_name TEXT, srs_id INTEGER)"
    )
    connection.execute(
        "INSERT INTO gpkg_geometry_columns VALUES ('features', 'geom', ?, ?)", (geometry_type, srid)
    )
    keys = list(rows[0][0])
    connection.execute(
        "CREATE TABLE features (geom BLOB, " + ", ".join('"' + key + '"' for key in keys) + ")"
    )
    for values, geom in rows:
        blob = b"GP\x00\x01" + struct.pack("<i", srid) + geom.wkb
        connection.execute(
            "INSERT INTO features VALUES (" + ",".join("?" for _ in range(len(keys) + 1)) + ")",
            [blob] + [values.get(key) for key in keys],
        )
    connection.commit()
    connection.close()
    return path.read_bytes()


def feed(**changes):
    contents = {
        "agency.txt": 'agency_id, agency_name\n1, "Autobusu operators"\n',
        "routes.txt": 'route_id, agency_id, route_short_name, route_long_name, route_type\nbus, 1, 123, "Rīga, centrs - Ogre", 3\nrail, 1, R, Vilciens, 2\n',
        "trips.txt": "route_id, trip_id, shape_id\nbus, b1, s1\nbus, b2, s1\nrail, r1, \n",
        "stops.txt": "stop_id, stop_name, stop_lon, stop_lat\na, Pirmā, 24.1, 56.9\nb, Otrā, 24.2, 56.95\nc, Stacija, 24.3, 56.97\n",
        "stop_times.txt": "trip_id, stop_id\nb1, a\nb1, b\nb2, a\nr1, c\n",
        "shapes.txt": "shape_id, shape_pt_sequence, shape_pt_lon, shape_pt_lat\ns1, 3, 24.2, 56.95\ns1, 1, 24.1, 56.9\ns1, 2, 24.12, 56.94\n",
        "calendar.txt": "service_id, start_date, end_date\nservice, 20261001, 20270330\n",
    }
    contents.update(changes)
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        for name, body in contents.items():
            if body is not None:
                archive.writestr(name, body)
    return output.getvalue()


def test_cycling_uses_projected_publisher_paths_and_separates_planned(tmp_path):
    line = LineString([(506000, 311000), (506200, 311200)])
    rows = [
        (
            {
                "fid": 1,
                "veloinfra": "Velosipēdu ceļi",
                "nosaukums": "Centrs",
                "real_txt": "2024.gads",
            },
            line,
        ),
        (
            {
                "fid": 2,
                "veloinfra": "Plānotā veloinfrastruktūra",
                "nosaukums": "Jauns",
                "real_txt": "Nav zināms",
            },
            line,
        ),
        ({"fid": 3, "veloinfra": None, "nosaukums": None, "real_txt": None}, line),
    ]
    result = civic.cycling_collection(gpkg(tmp_path, "LINESTRING", rows), {"licence": "CC-BY-4.0"})
    assert [item["properties"]["status"] for item in result["features"]] == [
        "existing",
        "planned",
        "unknown",
    ]
    expected = Transformer.from_crs(3059, 4326, always_xy=True).transform(506000, 311000)
    assert result["features"][0]["geometry"]["coordinates"][0] == pytest.approx(expected, abs=1e-7)
    assert result["metadata"]["count"] == 3
    assert result["metadata"]["planned"] == 1


def test_shelter_capacity_stays_with_entrance_not_unrelated_building_fid(tmp_path):
    entrance = gpkg(
        tmp_path,
        "POINT",
        [
            (
                {"fid": 1, "nosaukums": "Patvertne", "adrese": "Iela 1", "ietilpiba": 613},
                Point(506000, 311000),
            )
        ],
    )
    footprint = gpkg(
        tmp_path,
        "POLYGON",
        [
            (
                {"fid": 1},
                Polygon([(507000, 310000), (507100, 310000), (507100, 310100), (507000, 310000)]),
            )
        ],
    )
    result = civic.shelters_collection(entrance, footprint, {})
    first, second = result["features"]
    assert first["properties"]["capacity"] == 613
    assert second["properties"]["featureType"] == "building"
    assert "capacity" not in second["properties"] and "address" not in second["properties"]
    assert result["metadata"]["entrances"] == result["metadata"]["buildings"] == 1


def test_gpkg_rejects_unexpected_crs_and_non_latvian_coordinates(tmp_path):
    raw = gpkg(tmp_path, "POINT", [({"fid": 1}, Point(0, 0))], 4326)
    with pytest.raises(ValueError, match="Latvia"):
        list(civic.gpkg_rows(raw))
    with pytest.raises(ValueError, match="Conflicting"):
        civic._gpkg_geometry(b"GP\x00\x01" + struct.pack("<i", 3857) + Point(24, 57).wkb, 3059)


def test_gtfs_normalizes_official_atd_spacing_and_preserves_real_geometry():
    result = civic.gtfs_collection(feed(), "regionalBuses", {})
    route, *stops = result["features"]
    assert route["properties"]["routeName"] == "Rīga, centrs - Ogre"
    assert route["properties"]["operator"] == "Autobusu operators"
    assert route["geometry"]["coordinates"] == [[[24.1, 56.9], [24.12, 56.94], [24.2, 56.95]]]
    assert len(stops) == 2 and all(item["properties"]["routes"] == "123" for item in stops)
    assert result["metadata"]["routes"] == result["metadata"]["routeGeometries"] == 1
    assert result["metadata"]["serviceUntil"] == "2027-03-30"


def test_gtfs_without_shapes_shows_true_stops_without_inventing_lines():
    result = civic.gtfs_collection(feed(**{"shapes.txt": None}), "regionalBuses", {})
    assert result["metadata"]["routeGeometries"] == 0
    assert all(item["geometry"]["type"] == "Point" for item in result["features"])
    assert result["features"][0]["geometry"]["coordinates"] == [24.1, 56.9]
    trains = civic.gtfs_collection(feed(), "trains", {})
    assert (
        len(trains["features"]) == 1 and trains["features"][0]["properties"]["title"] == "Stacija"
    )


@pytest.mark.parametrize(
    "change",
    [
        {"stop_times.txt": "trip_id,stop_id\nmissing,a\n"},
        {
            "shapes.txt": "shape_id,shape_pt_sequence,shape_pt_lon,shape_pt_lat\ns1,1,24.1,56.9\ns1,1,24.2,56.95\n"
        },
        {"shapes.txt": "shape_id,shape_pt_sequence,shape_pt_lon,shape_pt_lat\ns1,1,NaN,56.9\n"},
        {"routes.txt": "route_id,route_type,route_long_name\nbus,3,One\nbus,3,Two\n"},
    ],
)
def test_gtfs_rejects_corrupt_references_and_coordinates(change):
    with pytest.raises(ValueError):
        civic.gtfs_collection(feed(**change), "regionalBuses", {})


@pytest.mark.parametrize(
    "url",
    [
        "https://localhost/data.zip",
        "http://www.atd.lv/sites/default/files/GTFS/gtfs-latvia-lv.zip",
        "https://user:secret@vivi.lv/uploads/GTFS.zip",
        "https://vivi.lv:9000/uploads/GTFS.zip",
        "https://vivi.lv.evil.invalid/uploads/GTFS.zip",
        "https://vivi.lv/admin",
        "https://files.mobilitydatabase.org/mdb-1/mdb-1-202610010001/mdb-1-202610010001.zip",
        "https://files.mobilitydatabase.org/mdb-992/mdb-992-202610010001/mdb-992-202609010001.zip",
    ],
)
def test_source_guard_rejects_unexpected_hosts_protocols_paths_and_credentials(url):
    with pytest.raises(ValueError, match="source URL"):
        importer.validate_source_url(url)


def test_source_dates_do_not_mislabel_old_catalog_creation_as_current_download():
    catalog = {"name": "atd-gtfs", "organization": {"title": "ATD"}, "license_id": "CC0-1.0"}
    source = civic.source_metadata(
        b"source",
        catalog,
        {
            "url": "https://www.atd.lv/sites/default/files/GTFS/gtfs-latvia-lv.zip",
            "created": "2018-12-03",
        },
        "2026-10-04",
    )
    assert "publishedAt" not in source
    assert source["fetchedAt"] == "2026-10-04"
    assert len(source["sha256"]) == 64


def test_changed_catalog_licence_and_mismatched_cache_are_rejected(tmp_path):
    slug = importer.DATASETS["cycling"][0]
    (tmp_path / (slug + ".json")).write_text(
        json.dumps({"success": True, "result": {"name": slug, "license_id": "restricted"}})
    )
    with pytest.raises(ValueError, match="licence changed"):
        importer.catalog("cycling", tmp_path)
    (tmp_path / "cycling.gpkg").write_bytes(b"data")
    (tmp_path / "cycling-headers.json").write_text(
        json.dumps({"url": "https://vivi.lv/uploads/GTFS.zip"})
    )
    catalog = {
        "resources": [
            {"url": "https://data.gov.lv/dati/dataset/example/download/veloinfrastruktura.gpkg"}
        ]
    }
    with pytest.raises(ValueError, match="do not match"):
        importer.load_input("cycling", catalog, tmp_path)


def test_invalid_batch_does_not_overwrite_last_good_snapshot(tmp_path):
    path = tmp_path / "regionalBuses.geojson"
    path.write_text("last good")
    good = civic.gtfs_collection(feed(), "regionalBuses", {})
    with pytest.raises(ValueError):
        civic.publish(
            {"regionalBuses": good, "shelters": {"type": "FeatureCollection", "features": []}},
            tmp_path,
        )
    assert path.read_text() == "last good"


def test_non_numeric_route_type_rejects_the_feed_naming_the_value():
    routes = "route_id,route_type,route_long_name\nbus,3,One\nrail,Vilciens,Two\n"
    with pytest.raises(ValueError, match=r"route_type 'Vilciens'.*rail"):
        civic.gtfs_collection(feed(**{"routes.txt": routes}), "regionalBuses", {})
