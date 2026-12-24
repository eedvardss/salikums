import math
from io import BytesIO
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from PIL import Image

from atlas.maps.context import environment as env

CSV = (
    "Vietas reģistrācijas numurs;Vietas nosaukums;Pilna adrese;Kategorija;Piesārņotās vietas tips;Koordinātas Zpl;Koordinātas Ag\n"
    "123;Testa vieta;Adrese;Piesārņota vieta;Ražošana;56.96;24.12\n"
).encode()
KML = """<kml xmlns="http://www.opengis.net/kml/2.2"><Document><Placemark><ExtendedData><SimpleData name="id">1</SimpleData><SimpleData name="statuss">Vidi degradējošs objekts</SimpleData><SimpleData name="adrese">Test</SimpleData><SimpleData name="klasifikacija">A</SimpleData><SimpleData name="piederiba">Secret owner</SimpleData></ExtendedData><Polygon><outerBoundaryIs><LinearRing><coordinates>24.1,56.9 24.2,56.9 24.2,57.0 24.1,57.0 24.1,56.9</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark></Document></kml>""".encode()


@pytest.fixture(autouse=True)
def clear(monkeypatch, tmp_path):
    monkeypatch.setattr(env, "_SNAPSHOT_DIR", tmp_path)
    env._DATA.clear()
    env._FAILURES.clear()
    env._TILES.clear()
    env._FETCHED.clear()
    env._REFRESHING.clear()


def test_pollution_keeps_coordinates_and_explicit_history():
    records = env.parse_records("pollutionHistorical", CSV)
    assert len(records) == 1 and len(records[0].coordinates) == 1
    assert ("Datu periods", "2024. gada oktobris") in records[0].facts
    assert records[0].coordinates[0] == env.mercator(24.12, 56.96)


def test_degraded_filters_unclassified_and_omits_owner_fields():
    records = env.parse_records("degradedBuildings", KML)
    assert len(records) == 1
    assert "Secret owner" not in str(records)
    with pytest.raises(ValueError):
        env.parse_records(
            "degradedBuildings", KML.replace("Vidi degradējošs objekts".encode(), b"Izvertejams")
        )


def test_polygon_click_and_no_hit_are_distinct():
    with patch.object(env, "records_for", return_value=env.parse_records("degradedBuildings", KML)):
        assert len(env.environment_inspect("degradedBuildings", 24.15, 56.95)["items"]) == 1
        assert env.environment_inspect("degradedBuildings", 24.25, 56.95)["items"] == []


def test_source_download_is_cached_and_size_bounded():
    class Reply(BytesIO):
        pass

    with patch.object(env._HTTP, "open", return_value=Reply(CSV)) as fetch:
        assert env.records_for("pollutionHistorical") is env.records_for("pollutionHistorical")
        assert fetch.call_count == 1
    env._DATA.clear()
    (env._SNAPSHOT_DIR / "pollutionHistorical-v1.json").unlink()
    with patch.object(env._HTTP, "open", return_value=Reply(b"x" * (env.MAX_BYTES + 1))):
        with pytest.raises(HTTPException) as error:
            env.records_for("pollutionHistorical")
        assert error.value.status_code == 502


def test_marker_tile_is_nonempty_and_tile_validation_precedes_fetch():
    z = 14
    x = int((24.12 + 180) / 360 * 2**z)
    y = int((1 - math.asinh(math.tan(math.radians(56.96))) / math.pi) / 2 * 2**z)
    with patch.object(
        env, "records_for", return_value=env.parse_records("pollutionHistorical", CSV)
    ):
        image = Image.open(BytesIO(env.render_tile("pollutionHistorical", z, x, y)))
        assert image.size == (256, 256) and image.getchannel("A").getbbox()
    for args in [
        ("unknown", z, x, y),
        ("pollutionHistorical", 30, 0, 0),
        ("pollutionHistorical", z, -1, 0),
    ]:
        with pytest.raises(HTTPException):
            env.environment_tile(*args)


def test_xml_entities_rejected():
    with pytest.raises(ValueError):
        env.parse_records("degradedBuildings", b"<!DOCTYPE x>" + KML)


def test_coordinates_rejected_without_network():
    for lat in [float("nan"), 90, 0]:
        with pytest.raises(HTTPException):
            env.environment_inspect("pollutionHistorical", 24, lat)


def test_pollution_hit_radius_uses_ground_distance_and_deduplicates_id():
    records = env.parse_records("pollutionHistorical", CSV)
    with patch.object(env, "records_for", return_value=records * 2):
        assert len(env.environment_inspect("pollutionHistorical", 24.12, 56.96)["items"]) == 1
        assert env.environment_inspect("pollutionHistorical", 24.12, 56.97)["items"] == []


def test_polygon_hole_remains_unselected():
    kml = KML.replace(
        b"</outerBoundaryIs>",
        b"</outerBoundaryIs><innerBoundaryIs><LinearRing><coordinates>24.14,56.94 24.16,56.94 24.16,56.96 24.14,56.96 24.14,56.94</coordinates></LinearRing></innerBoundaryIs>",
    )
    records = env.parse_records("degradedBuildings", kml)
    assert len(records[0].holes) == 1
    with patch.object(env, "records_for", return_value=records):
        assert env.environment_inspect("degradedBuildings", 24.15, 56.95)["items"] == []
        assert len(env.environment_inspect("degradedBuildings", 24.12, 56.92)["items"]) == 1


def test_unknown_pollution_category_is_not_relabelled_potential():
    with pytest.raises(ValueError):
        env.parse_records(
            "pollutionHistorical", CSV.replace("Piesārņota vieta".encode(), b"Unknown")
        )


@pytest.mark.parametrize("kind", ["pollutionHistorical", "degradedBuildings"])
def test_national_overview_preserves_tiny_object_locations(kind):
    points = (
        [(24.12, 56.96)]
        if kind == "pollutionHistorical"
        else [(24.12, 56.96), (24.12001, 56.96), (24.12001, 56.96001), (24.12, 56.96)]
    )
    record = env._record("example", "Example", "Piesārņota vieta", points, [])
    with patch.object(env, "records_for", return_value=(record,)):
        response = env.environment_tile(kind, 4, 9, 4)
    image = Image.open(BytesIO(response.body))
    assert image.getchannel("A").getbbox()
    with pytest.raises(HTTPException):
        env.environment_tile(kind, 3, 4, 2)


@pytest.mark.parametrize("kind,raw", [("pollutionHistorical", CSV), ("degradedBuildings", KML)])
def test_parsed_snapshot_survives_restart_without_csv_xml_parse(kind, raw, monkeypatch):
    records = env.parse_records(kind, raw)
    env._write_snapshot(kind, records, __import__("time").time())
    monkeypatch.setattr(env, "parse_records", lambda *a: pytest.fail("restart reparsed source"))
    monkeypatch.setattr(
        env._HTTP, "open", lambda *a, **k: pytest.fail("restart redownloaded source")
    )
    assert env.records_for(kind) == records
    assert not env.snapshot_status(kind)["stale"]


def test_expired_environment_snapshot_returns_while_refresh_is_running(monkeypatch):
    import threading
    import time

    records = env.parse_records("pollutionHistorical", CSV)
    env._write_snapshot("pollutionHistorical", records, time.time() - 7200)
    entered = threading.Event()
    release = threading.Event()
    calls = []

    def fetch(*a, **k):
        calls.append(1)
        entered.set()
        release.wait(2)
        return BytesIO(CSV)

    monkeypatch.setattr(env._HTTP, "open", fetch)
    start = time.perf_counter()
    assert env.records_for("pollutionHistorical") == records
    assert time.perf_counter() - start < 0.15 and entered.wait(1)
    for _ in range(5):
        assert env.records_for("pollutionHistorical") == records
    assert len(calls) == 1 and env.snapshot_status("pollutionHistorical")["stale"]
    assert env.snapshot_status("pollutionHistorical")["sourcePeriod"] == "2024-10"
    release.set()
    for _ in range(100):
        if "pollutionHistorical" not in env._REFRESHING:
            break
        time.sleep(0.005)
    assert not env.snapshot_status("pollutionHistorical")["stale"]


def test_failed_environment_refresh_preserves_old_data_and_date(monkeypatch):
    import time

    records = env.parse_records("degradedBuildings", KML)
    fetched = time.time() - 7200
    env._write_snapshot("degradedBuildings", records, fetched)
    before = (env._SNAPSHOT_DIR / "degradedBuildings-v1.json").read_bytes()
    monkeypatch.setattr(
        env._HTTP, "open", lambda *a, **k: (_ for _ in ()).throw(OSError("offline"))
    )
    assert env.records_for("degradedBuildings") == records
    for _ in range(100):
        if "degradedBuildings" not in env._REFRESHING:
            break
        time.sleep(0.005)
    assert env.records_for("degradedBuildings") == records
    assert env.snapshot_status("degradedBuildings")["fetchedAt"] == fetched
    assert env.snapshot_status("degradedBuildings")["stale"]
    assert (env._SNAPSHOT_DIR / "degradedBuildings-v1.json").read_bytes() == before


def test_truncated_pollution_row_is_skipped_like_other_malformed_rows():
    # csv fills a short row's missing columns with None; float(None) is a TypeError.
    short = CSV + "124;Īsā rinda;Adrese;Piesārņota vieta\n".encode()
    assert [record.id for record in env.parse_records("pollutionHistorical", short)] == ["123"]
