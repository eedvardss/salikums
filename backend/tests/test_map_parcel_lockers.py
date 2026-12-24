import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from atlas.maps.mobility import import_parcel_lockers as importer
from atlas.maps.mobility import parcel_lockers as lockers

# Rows shaped like each carrier feed (9 October 2026), with invented streets.
OMNIVA = [
    {
        "ZIP": "9595",
        "NAME": "Aglonas Testveikala pakomāts",
        "TYPE": "0",
        "A0_NAME": "LV",
        "A1_NAME": "Preiļu novads",
        "A2_NAME": "Aglonas pagasts",
        "A3_NAME": "Aglona",
        "A5_NAME": "Somerparauga iela",
        "A6_NAME": "",
        "A7_NAME": "33",
        "X_COORDINATE": "27.007230",
        "Y_COORDINATE": "56.131607",
        "SERVICE_HOURS": "",
        "comment_lav": "Pa kreisi no ieejas, aiz stūra",
        "MODIFIED": "2026-08-27T17:29:32.913+03:00",
    },
    {
        "ZIP": "9101",
        "NAME": "Rīgas T/C Testcentrs pakomāts",
        "TYPE": "0",
        "A0_NAME": "LV",
        "A1_NAME": "Rīga",
        "A2_NAME": "",
        "A3_NAME": "",
        "A5_NAME": "Latparauga iela",
        "A7_NAME": "257",
        "X_COORDINATE": "24.17",
        "Y_COORDINATE": "56.92",
        "comment_lav": "",
        "MODIFIED": "2026-10-08T15:17:33.027+03:00",
    },
    {
        "ZIP": "96001",
        "NAME": "Tallinna pakiautomaat",
        "TYPE": "0",
        "A0_NAME": "EE",
        "X_COORDINATE": "24.75",
        "Y_COORDINATE": "59.43",
    },
]
VENIPAK_HOURS = json.dumps(
    [{"dayOfWeek": d, "openTime": "09:00", "closeTime": "21:00"} for d in range(1, 7)]
    + [{"dayOfWeek": 7, "openTime": "10:00", "closeTime": "19:00"}]
)
VENIPAK = [
    {
        "id": 3041,
        "name": "Venipak locker, Testmarkets Venipak pakomāts",
        "code": "40103900018",
        "address": "Rīgparauga gatve 51",
        "city": "Ādaži",
        "zip": "2164",
        "country": "LV",
        "display_name": "Ādažu Rīgparauga gatves Testmarkets Venipak pakomāts",
        "description": "Pakomāts atrodas labajā pusē pie ieejas veikalā; 24/7",
        "lat": "57.0798560",
        "lng": "24.3174738",
        "type": 3,
        "working_hours": json.dumps(
            [{"dayOfWeek": d, "openTime": "00:00", "closeTime": "23:59"} for d in range(1, 8)]
        ),
    },
    {
        "id": 1067,
        "name": "Venipak Pickup, TC Testcentrs Testkosmētika",
        "code": "40103900018",
        "address": "Upesparauga iela 13",
        "city": "Ādaži",
        "zip": "2164",
        "country": "LV",
        "display_name": "Ādažu TC Testcentrs Testkosmētika Venipak Pickup punkts",
        "description": "",
        "lat": "57.07",
        "lng": "24.32",
        "type": 1,
        "working_hours": VENIPAK_HOURS,
    },
]


def smartposti_row(ident=3696022, availability="OPEN", **changes):
    row = {
        "id": ident,
        "type": "LOCKER",
        "countryCode": "LV",
        "availability": availability,
        "pupCode": "010013202",
        "postalCode": "1001",
        "address": {
            "en": {"address": "Matparauga iela 23", "municipality": "RĪGA", "postalCode": "1001"}
        },
        "publicName": {"en": "SmartPosti pakomāts Testveikals Matparauga"},
        "additionalInfo": None,
        "openingTimes": [
            {"weekday": d, "timeFrom": "08:00", "timeTo": "22:00"} for d in range(1, 8)
        ],
        "location": {"lat": 56.95735, "lon": 24.13322},
        "lastUpdatedAt": "2026-10-08T21:00:29Z",
    }
    return row | changes


def smartposti(*rows):
    return {
        "status": "ok",
        "code": 200,
        "last_updated_at": "2026-10-08T21:15:53Z",
        "locations": list(rows) or [smartposti_row()],
    }


def lp_row(code="LV6850", owner="LP", **changes):
    row = {
        "id": "1",
        "code": code,
        "name": "Rīga Biķerparauga iela Paraugveikals",
        "owner": owner,
        "location": "T/C telpās",
        "additional_information": "Veikala ieeja pa kreisi",
        "city": "Rīga",
        "street": "Biķerparauga iela",
        "house": "160",
        "zipcode": "2130",
        "address": "Biķerparauga iela 160, Rīga, LV-2130",
        "lat": "56.9569545479",
        "long": "24.2539054442",
        **{
            f"working_{day}": "8:00-22:00"
            for day in (
                "monday",
                "tuesday",
                "wednesday",
                "thursday",
                "friday",
                "saturday",
                "sunday",
            )
        },
    }
    return row | changes


def raw(value):
    return json.dumps(value, ensure_ascii=False).encode()


def test_omniva_keeps_latvia_and_does_not_invent_postal_codes():
    records, rejected, extra = lockers.normalize_omniva(raw(OMNIVA))
    assert rejected == 0 and len(records) == 2
    aglona = records[0]
    assert aglona == aglona | {
        "carrier": "omniva",
        "id": "9595",
        "kind": "locker",
        "address": "Somerparauga iela 33",
        "city": "Aglona",
        "postalCode": None,
        "lng": 27.00723,
        "lat": 56.131607,
        "hours": None,
        "note": "Pa kreisi no ieejas, aiz stūra",
    }
    assert records[1]["city"] == "Rīga"
    assert extra["updatedAt"] == "2026-10-08T15:17:33.027+03:00"


def test_venipak_distinguishes_lockers_from_staffed_pickup_points():
    records, rejected, _ = lockers.normalize_venipak(raw(VENIPAK))
    assert rejected == 0
    locker, pickup = records
    assert (locker["kind"], locker["id"], locker["postalCode"]) == ("locker", "3041", "LV-2164")
    assert locker["name"] == "Ādažu Rīgparauga gatves Testmarkets Venipak pakomāts"
    assert locker["hours"] == "P–Sv visu diennakti"
    assert pickup["kind"] == "pickupPoint"
    assert pickup["hours"] == "P–S 9:00–21:00 · Sv 10:00–19:00"


def test_smartposti_drops_closed_points_and_splits_breaks():
    lunch = smartposti_row(
        3,
        pupCode="x",
        openingTimes=[
            {"weekday": 1, "timeFrom": "09:00", "timeTo": "13:00"},
            {"weekday": 1, "timeFrom": "14:00", "timeTo": "18:00"},
            {"weekday": 2, "timeFrom": "00:00", "timeTo": "00:00"},
        ],
    )
    records, rejected, extra = lockers.normalize_smartposti(
        raw(smartposti(smartposti_row(), smartposti_row(2, availability="CLOSED"), lunch))
    )
    assert rejected == 0 and extra["inactive"] == 1
    assert [r["id"] for r in records] == ["3696022", "3"]
    assert (
        records[0]
        | {"city": "Rīga", "postalCode": "LV-1001", "hours": "P–Sv 8:00–22:00", "active": True}
        == records[0]
    )
    # Tuesday's 00:00–00:00 is ambiguous: unknown, not "closed" and not 24 h.
    assert records[1]["hours"] == "P 9:00–13:00, 14:00–18:00"


def test_smartposti_rejects_error_status():
    with pytest.raises(ValueError):
        lockers.normalize_smartposti(raw({"status": "error", "locations": []}))


def test_latvijas_pasts_hours_and_partner_owner():
    rows = [
        lp_row(),
        lp_row(
            "LVUGC1", "Unisend", working_sunday="-", working_monday="00:00-24:00", location="Ārpusē"
        ),
    ]
    records, rejected, _ = lockers.normalize_latvijas_pasts(raw(rows))
    assert rejected == 0
    own, partner = records
    assert own["hours"] == "P–Sv 8:00–22:00" and "owner" not in own
    assert own["placement"] == "tirdzniecības centra telpās" and own["postalCode"] == "LV-2130"
    assert partner["owner"] == "Unisend"
    assert partner["hours"] == "P visu diennakti · O–S 8:00–22:00"


def test_format_hours_leaves_unlisted_days_unknown():
    assert (
        lockers.format_hours({1: "9:00–18:00", 2: "9:00–18:00", 5: "9:00–18:00"})
        == "P–O 9:00–18:00 · Pk 9:00–18:00"
    )
    assert lockers.format_hours({}) is None
    assert lockers._range("22:00", "08:00") is None
    assert lockers._range("25:00", "26:00") is None


def test_snapshot_validation():
    bad = OMNIVA + [{**OMNIVA[0], "ZIP": f"x{i}", "X_COORDINATE": "99"} for i in range(5)]
    with pytest.raises(ValueError, match="failed validation"):
        lockers.carrier_snapshot("omniva", raw(bad))
    with pytest.raises(ValueError, match="conflicting"):
        lockers.carrier_snapshot("omniva", raw([OMNIVA[0], {**OMNIVA[0], "NAME": "Cits"}]))
    duplicate = lockers.carrier_snapshot("omniva", raw([OMNIVA[0], OMNIVA[0]]))
    assert duplicate["count"] == 1 and duplicate["duplicatesDropped"] == 1
    with pytest.raises(ValueError, match="partial"):
        lockers.carrier_snapshot("omniva", raw(OMNIVA), previous_count=100)
    with pytest.raises(ValueError, match="schema"):
        lockers.carrier_snapshot("omniva", raw([{"NAME": "x"}]))


def feeds(**overrides):
    payloads = {
        lockers.CARRIERS["omniva"]["url"]: raw(OMNIVA),
        lockers.CARRIERS["venipak"]["url"]: raw(VENIPAK),
        lockers.CARRIERS["smartposti"]["url"]: raw(smartposti()),
        lockers.CARRIERS["latvijasPasts"]["url"]: raw([lp_row()]),
    }
    payloads.update({lockers.CARRIERS[key]["url"]: value for key, value in overrides.items()})

    def fetch(url):
        value = payloads[url]
        if isinstance(value, Exception):
            raise value
        return value, {"url": url, "fetchedAt": "2026-10-09T10:00:00+00:00"}

    return fetch


def test_import_publishes_combined_layer_with_carrier_sources(tmp_path):
    layer, failures = importer.run(root=tmp_path, fetcher=feeds(), log=lambda _: None)
    assert failures == {}
    meta = layer["metadata"]
    assert meta["count"] == 6
    assert meta["kinds"] == {"locker": 5, "pickupPoint": 1, "postOffice": 0}
    assert set(meta["carriers"]) == set(lockers.CARRIERS)
    assert meta["carriers"]["omniva"]["source"]["fetchedAt"] == "2026-10-09T10:00:00+00:00"
    assert len(meta["carriers"]["venipak"]["source"]["sha256"]) == 64
    assert "dpd" in meta["excluded"]
    ids = [f["id"] for f in layer["features"]]
    assert len(ids) == len(set(ids)) and "venipak:1067" in ids
    on_disk = json.loads((tmp_path / lockers.LAYER_FILE).read_text())
    assert on_disk["metadata"]["count"] == 6
    manifest = json.loads((tmp_path / lockers.MANIFEST_FILE).read_text())
    assert len(manifest["layerSha256"]) == 64 and "features" not in manifest


def test_failed_feed_keeps_last_good_snapshot(tmp_path):
    importer.run(root=tmp_path, fetcher=feeds(), log=lambda _: None)
    before = (tmp_path / "sources" / "venipak.json").read_bytes()
    messages = []
    layer, failures = importer.run(
        root=tmp_path,
        fetcher=feeds(
            venipak=OSError("timeout"),
            omniva=raw([{**OMNIVA[0], "NAME": "Jauns nosaukums"}, *OMNIVA[1:]]),
        ),
        log=messages.append,
    )
    assert set(failures) == {"venipak"}
    assert (tmp_path / "sources" / "venipak.json").read_bytes() == before
    venipak = layer["metadata"]["carriers"]["venipak"]
    assert venipak["status"] == "stale" and "timeout" in venipak["error"] and venipak["count"] == 2
    # The healthy carriers were still refreshed.
    assert "Jauns nosaukums" in {f["properties"]["title"] for f in layer["features"]}
    assert any("venipak" in message for message in messages)


def test_shrunken_feed_is_treated_as_partial(tmp_path):
    many = [{**OMNIVA[0], "ZIP": str(9000 + i)} for i in range(10)]
    importer.run(root=tmp_path, fetcher=feeds(omniva=raw(many)), log=lambda _: None)
    layer, failures = importer.run(
        root=tmp_path, carriers=("omniva",), fetcher=feeds(omniva=raw(many[:3])), log=lambda _: None
    )
    assert "partial" in failures["omniva"]
    assert layer["metadata"]["carriers"]["omniva"]["count"] == 10


def test_first_import_without_any_feed_publishes_nothing(tmp_path):
    broken = {key: OSError("down") for key in lockers.CARRIERS}
    with pytest.raises(RuntimeError):
        importer.run(root=tmp_path, fetcher=feeds(**broken), log=lambda _: None)
    assert not (tmp_path / lockers.LAYER_FILE).exists()


def test_missing_carrier_is_reported_unavailable(tmp_path):
    layer, _ = importer.run(
        root=tmp_path, fetcher=feeds(smartposti=ValueError("schema")), log=lambda _: None
    )
    assert "smartposti" not in layer["metadata"]["carriers"]
    assert layer["metadata"]["unavailable"]["smartposti"]["status"] == "missing"


def test_cached_input_requires_matching_metadata(tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "omniva.json").write_bytes(raw(OMNIVA))
    with pytest.raises(ValueError):
        importer.load_input("omniva", cache, feeds())
    (cache / "omniva-download.json").write_text(json.dumps({"url": "https://example.com/x.json"}))
    with pytest.raises(ValueError):
        importer.load_input("omniva", cache, feeds())


def test_only_official_feed_urls_are_fetched():
    for url in (
        "https://www.pakomati.net/lockers.json",
        "http://www.omniva.ee/locations.json",
        "https://www.omniva.ee/locations.json?x=1",
    ):
        with pytest.raises(ValueError):
            importer.validate_url(url)
    assert importer.validate_url(lockers.CARRIERS["omniva"]["url"])


def test_routes_serve_local_files_only(tmp_path, monkeypatch):
    app = FastAPI()
    app.include_router(lockers.router)
    client = TestClient(app)
    monkeypatch.setattr(lockers, "ROOT", tmp_path)
    assert client.get("/api/v1/map/parcel-lockers/parcelLockers.geojson").status_code == 503
    importer.run(root=tmp_path, fetcher=feeds(), log=lambda _: None)
    response = client.get("/api/v1/map/parcel-lockers/parcelLockers.geojson")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/geo+json")
    assert response.json()["metadata"]["count"] == 6
    assert client.get("/api/v1/map/parcel-lockers/manifest.json").json()["count"] == 6
