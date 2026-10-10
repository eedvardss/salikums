from datetime import UTC, datetime
import json

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from atlas import map_meteo as meteo

NOW = datetime(2026, 10, 9, 22, 0, tzinfo=UTC)
STATIONS = (
    "STATION_ID,NAME,WMO_ID,BEGIN_DATE,END_DATE,LATITUDE,LONGITUDE,GAUSS1,GAUSS2,GEOGR1,GEOGR2,ELEVATION\n"
    '"RIVE99PA","Ventspils","26314","1873.01.01 00:00:00","3999.12.31 23:59:00","572344","0213214","1","2","21.5372","57.3956","2.33"\n'
    '"OLD","Slēgta","","1873.01.01 00:00:00","2001.01.01 00:00:00","0","0","1","2","24.0","57.0","1"\n'
    '"EMPTY","Bez datiem","","1873.01.01 00:00:00","3999.12.31 23:59:00","0","0","1","2","24.0","57.0","1"\n'
    '"BAD","Ārpus Latvijas","","1873.01.01 00:00:00","3999.12.31 23:59:00","0","0","1","2","0.0","0.0","1"\n'
)
PARAMETERS = (
    "ABBREVIATION,EN_DESCRIPTION,LV_DESCRIPTION,SCALE,LOWER_LIMIT,UPPER_LIMIT,MEASUREMENT_UNIT\n"
    '"HTDRY","","","0.01","-50","50","°C"\n"HPRAB","","","0.1","0","250","mm"\n"TDRY","","","0.1","-50","50","°C"\n'
    '"HWNDS","","","0.1","0","60","m/s"\n'
)


def observations(*rows):
    lines = ["STATION_ID,ABBREVIATION,DATETIME,VALUE"]
    lines += [f'"{sid}","{code}","2026.10.09 {hour:02d}:00:00","{value}"' for sid, code, hour, value in rows]
    return "\n".join(lines).encode()


def air(values=None):
    values = values or [
        {"datums": "2026-09-30 00:00:00", "vertiba": 12.0},
        {"datums": "2026-09-29 23:00:00", "vertiba": -2.0},
        {"datums": "2026-09-29 22:00:00", "vertiba": 9.0},
    ]
    return json.dumps(
        [
            {
                "nosaukums": "Rīga-Kronvalda bulvāris",
                "geom": {"type": "Point", "coordinates": [506371.3, 312364.7], "crs": {"properties": {"name": "EPSG:3059"}}},
                "noverojumi": [
                    {"kods": "PM2.5_60min", "merijumi": values},
                    {"kods": "As_PM10", "merijumi": []},
                ],
            }
        ]
    ).encode()


def sources(rows=None, **changes):
    rows = rows or [
        ("RIVE99PA", "HTDRY", 19, 9.1),
        ("RIVE99PA", "HTDRY", 20, 8.4),
        ("RIVE99PA", "HTDRY", 21, 7.9),
        ("RIVE99PA", "HPRAB", 21, 0.3),
        ("RIVE99PA", "HWNDS", 21, 999),
        ("OLD", "HTDRY", 21, 5),
        ("BAD", "HTDRY", 21, 5),
    ]
    return {
        "stations": STATIONS.encode(),
        "parameters": PARAMETERS.encode(),
        "observations": observations(*rows),
        "air": air(),
        **changes,
    }


def test_snapshot_has_latest_values_and_a_series_per_station():
    snapshot, series = meteo.build(sources(), NOW)
    stations = {item["id"]: item["properties"] for item in snapshot["features"]}
    ventspils = stations["meteo:RIVE99PA"]
    assert ventspils["temperature"] == 7.9 and ventspils["precipitation"] == 0.3
    assert ventspils["observedAt"] == "2026-10-09T21:00:00Z"
    # A wind speed beyond the published parameter limit is a faulty reading, not data.
    assert "wind" not in ventspils
    assert series["meteo:RIVE99PA"]["series"]["temperature"] == [
        ["2026-10-09T19:00:00Z", 9.1],
        ["2026-10-09T20:00:00Z", 8.4],
        ["2026-10-09T21:00:00Z", 7.9],
    ]


def test_closed_unobserved_and_out_of_country_stations_are_left_out():
    snapshot, _ = meteo.build(sources(), NOW)
    assert [item["properties"]["title"] for item in snapshot["features"] if item["properties"]["stationType"] == "meteo"] == ["Ventspils"]


def test_observation_time_parameter_is_used_when_no_hourly_one_exists():
    rows = [("RIVE99PA", "TDRY", 20, 6.5)]
    snapshot, _ = meteo.build(sources(rows), NOW)
    assert snapshot["features"][0]["properties"]["temperature"] == 6.5


def test_air_quality_keeps_its_own_date_and_drops_negative_readings():
    snapshot, series = meteo.build(sources(), NOW)
    station = next(item for item in snapshot["features"] if item["properties"]["stationType"] == "air")
    assert station["properties"]["pm25"] == 12.0
    assert station["properties"]["observedAt"] == "2026-09-30T00:00:00"
    assert [value for _, value in series[station["id"]]["series"]["pm25"]] == [9.0, 12.0]
    assert 56.9 < station["geometry"]["coordinates"][1] < 57.1
    assert snapshot["metadata"]["airStations"] == 1


def test_empty_meteo_data_cannot_replace_a_good_snapshot(tmp_path):
    good, series = meteo.build(sources(), NOW)
    meteo.publish(good, series, tmp_path)
    before = (tmp_path / "stations.geojson").read_bytes()
    with pytest.raises(ValueError, match="Empty meteo"):
        meteo.refresh(tmp_path, sources([("OLD", "HTDRY", 21, 5)]))
    assert (tmp_path / "stations.geojson").read_bytes() == before


def test_catalogue_must_still_declare_cc0(monkeypatch):
    monkeypatch.setattr(
        meteo, "fetch", lambda url: json.dumps({"success": True, "result": {"license_id": "CC-BY-4.0"}}).encode()
    )
    with pytest.raises(ValueError, match="licence changed"):
        meteo.package(meteo.METEO_PACKAGE)


def test_api_serves_local_files_and_refreshes_a_stale_snapshot_in_the_background(tmp_path, monkeypatch):
    monkeypatch.setattr(meteo, "ROOT", tmp_path)
    started = []
    monkeypatch.setattr(meteo.threading, "Thread", lambda **kwargs: type("T", (), {"start": lambda self: started.append(1)})())
    monkeypatch.setattr(meteo, "_ATTEMPT", {"at": 0.0})
    app = FastAPI()
    app.include_router(meteo.router)
    client = TestClient(app)
    missing = client.get("/api/v1/map/meteo/stations.geojson")
    assert missing.status_code == 503 and missing.headers["retry-after"] == "20" and started == [1]
    meteo._REFRESH.release()
    snapshot, series = meteo.build(sources(), NOW)
    meteo.publish(snapshot, series, tmp_path)
    monkeypatch.setenv("ATLAS_METEO_REFRESH_MINUTES", "0")
    assert client.get("/api/v1/map/meteo/stations.geojson").json()["metadata"]["count"] == 2
    detail = client.get("/api/v1/map/meteo/stations/meteo:RIVE99PA").json()
    assert detail["title"] == "Ventspils" and detail["parameters"]["temperature"]["unit"] == "°C"
    assert client.get("/api/v1/map/meteo/stations/none").status_code == 404
    assert started == [1]
