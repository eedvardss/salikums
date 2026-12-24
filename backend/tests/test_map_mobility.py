import io
import json
import zipfile

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from atlas.maps.mobility import transit as mobility


def feed(**overrides):
    files = {
        "routes.txt": "route_id,route_short_name,route_long_name,route_type,route_url\nriga_bus_1,1,A - B,3,https://saraksti.lv/#riga/bus/1\n",
        "trips.txt": "trip_id,route_id,shape_id\nt1,riga_bus_1,s1\nt2,riga_bus_1,s1\n",
        "shapes.txt": "shape_id,shape_pt_sequence,shape_pt_lon,shape_pt_lat\ns1,3,24.14,56.96\ns1,1,24.10,56.95\ns1,2,24.12,56.94\n",
        "stops.txt": "stop_id,stop_name,stop_lon,stop_lat\na,Pirmā,24.10,56.95\nb,Otrā,24.14,56.96\nunused,Unused,24.12,56.97\n",
        "stop_times.txt": "trip_id,stop_id\nt1,a\nt1,b\nt2,a\nt2,b\n",
    } | overrides
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, body in files.items():
            z.writestr(name, body)
    return out.getvalue()


def node(ident, amenity="fuel", **tags):
    return {
        "type": "node",
        "id": ident,
        "lon": 24.1234567,
        "lat": 56.9876543,
        "tags": {"amenity": amenity, **tags},
    }


def osm(*extra, **changes):
    return json.dumps(
        {
            "osm3s": {"timestamp_osm_base": "2026-10-04T12:00:00Z"},
            "elements": [node(1), node(2, "charging_station"), *extra],
            **changes,
        }
    ).encode()


def test_gtfs_preserves_real_path_order_and_deduplicates_trips():
    data = mobility.gtfs_collection(feed(), {"name": "source.zip", "last_modified": "2026-09-08"})
    assert data["metadata"]["routes"] == 1
    assert data["metadata"]["stops"] == 2
    route, *stops = data["features"]
    assert route["geometry"]["coordinates"] == [[[24.1, 56.95], [24.12, 56.94], [24.14, 56.96]]]
    assert stops[0]["properties"]["routes"] == "Autobuss: 1"
    assert route["properties"]["url"] == "https://saraksti.lv/#riga/bus/1"
    assert data["metadata"]["source"]["publishedAt"] == "2026-09-08"
    assert len(data["metadata"]["source"]["sha256"]) == 64


@pytest.mark.parametrize(
    "change",
    [
        {"trips.txt": "trip_id,route_id,shape_id\nt1,riga_bus_1,missing\n"},
        {"stop_times.txt": "trip_id,stop_id\nmissing,a\n"},
        {"stop_times.txt": "trip_id,stop_id\nt1,missing\n"},
        {"shapes.txt": "shape_id,shape_pt_sequence,shape_pt_lon,shape_pt_lat\ns1,1,NaN,56.95\n"},
        {"stops.txt": "stop_id,stop_name,stop_lon,stop_lat\na,One,24.1,56.95\na,Two,24.1,56.95\n"},
    ],
)
def test_gtfs_rejects_broken_references_coordinates_and_identifiers(change):
    with pytest.raises(ValueError):
        mobility.gtfs_collection(feed(**change), {})


def test_gtfs_keeps_published_timetable_url_and_rejects_foreign_links():
    route = "route_id,route_short_name,route_long_name,route_type,route_url\nriga_bus_1,N1,A - B,3,https://saraksti.lv/#riga/nightbus/n1\n"
    assert mobility.gtfs_collection(feed(**{"routes.txt": route}), {})["features"][0]["properties"][
        "url"
    ].endswith("/n1")
    bad = route.replace("https://saraksti.lv", "https://example.org")
    assert (
        "url"
        not in mobility.gtfs_collection(feed(**{"routes.txt": bad}), {})["features"][0][
            "properties"
        ]
    )


def test_osm_filters_closed_private_and_noncar_sites_but_preserves_customer_access():
    data = mobility.osm_collections(
        osm(
            node(3, access="private"),
            node(4, disused="yes"),
            node(5, "charging_station", motorcar="no"),
            node(6, "charging_station", access="customers"),
        )
    )
    assert len(data["fuelStations"]["features"]) == 1
    assert len(data["evCharging"]["features"]) == 2
    assert data["evCharging"]["features"][1]["properties"]["access"] == "Klientiem"
    assert data["fuelStations"]["metadata"]["excluded"] == 2


def test_osm_keeps_real_coordinates_way_centres_and_known_facts_only():
    way = {
        "type": "way",
        "id": 3,
        "center": {"lon": 24.2, "lat": 56.9},
        "tags": {
            "amenity": "charging_station",
            "socket:type2_combo": "2",
            "socket:type2_combo:output": "150 kW",
            "socket:chademo": "no",
            "operator": "Example",
        },
    }
    data = mobility.osm_collections(osm(way, node(4, **{"fuel:diesel": "yes", "fuel:lpg": "no"})))
    assert data["fuelStations"]["features"][0]["geometry"]["coordinates"] == [
        24.1234567,
        56.9876543,
    ]
    assert data["fuelStations"]["features"][1]["properties"]["fuels"] == "Dīzelis"
    charger = data["evCharging"]["features"][1]
    assert charger["geometry"]["coordinates"] == [24.2, 56.9]
    assert charger["properties"]["connectors"] == "CCS2 ×2 150 kW"
    for unknown in ["fee", "access", "capacity", "openingHours"]:
        assert unknown not in charger["properties"]


def test_osm_incomplete_response_cannot_replace_last_good_data(tmp_path, monkeypatch):
    monkeypatch.setattr(mobility, "ROOT", tmp_path)
    old = tmp_path / "fuelStations.geojson"
    old.write_text("last good")
    with pytest.raises(ValueError, match="Incomplete"):
        mobility.publish(mobility.osm_collections(osm(remark="runtime error: Query timed out")))
    assert old.read_text() == "last good"
    with pytest.raises(ValueError):
        mobility.publish(
            {
                "fuelStations": mobility.osm_collections(osm())["fuelStations"],
                "evCharging": {"type": "FeatureCollection", "features": []},
            }
        )
    assert old.read_text() == "last good"


def test_api_serves_local_snapshot_without_import_or_zoom_queries(tmp_path, monkeypatch):
    monkeypatch.setattr(mobility, "ROOT", tmp_path)
    app = FastAPI()
    app.include_router(mobility.router)
    client = TestClient(app)
    assert client.get("/api/v1/map/mobility/evCharging.geojson").status_code == 503
    mobility.publish(mobility.osm_collections(osm()))
    first = client.get("/api/v1/map/mobility/evCharging.geojson")
    assert first.status_code == 200
    assert first.json()["metadata"]["source"]["licence"] == "ODbL-1.0"
    assert first.headers["cache-control"] == "public, max-age=3600"
    assert first.content == client.get("/api/v1/map/mobility/evCharging.geojson?zoom=17").content
    assert client.get("/api/v1/map/mobility/unknown.geojson").status_code == 404
