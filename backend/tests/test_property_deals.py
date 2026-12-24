"""Per-building/per-parcel VZD deal timeline: import, de-duplication and display rules."""

import csv
from datetime import date

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from atlas.api import app
from atlas.maps.realestate import deals
from atlas.maps.realestate import import_deals as importer

BUILDING = "01000890267001"
PERSON = {
    "CuprPersCount": "1",
    "CuprPersType": "Fiziskā(s) persona(s)",
    "CuprPersKind": "LR pilsonis",
    "PrevPersCount": "1",
    "PrevPersType": "Fiziskā(s) persona(s)",
    "PrevPersKind": "ārvalstnieks",
}


def flat(deal, day, amount, number, **extra):
    return {
        "DeaId": str(deal),
        "ObjType": "Dz",
        "Std": f"Ārpasaku iela 24 - {number}, Rīga, LV-1006",
        "DeaDate": day,
        "DeaAmount": str(amount),
        "ParCadNrList": "01000890267",
        "ParShareParts": "34",
        "ParNrOfShares": "297",
        "ParTotalArea": "96.62",
        "PurCode": "07",
        "BuiCadNr": BUILDING,
        "BuiUtCode": "1122",
        "BuiUtKind": "Triju vai vairāku dzīvokļu mājas",
        "PregCount": "0",
        "PregCadNr": f"{BUILDING}{number:03d}",
        "PregShareParts": "1",
        "PregNrOfShares": "1",
        "PregUtCode": "1122",
        "PregFloorMin": "1",
        "PregFloorMax": "1",
        "PregTotalArea": "50",
        "FlatCount": "1",
        "FlatTotalArea": "50",
        "PreCount": "2",
        **PERSON,
        **extra,
    }


APARTMENTS = [
    flat(799327, "2017-05-16", 53000, 1),
    flat(1108529, "2022-10-11", 85000, 1),
    flat(1305900, "2026-06-17", 86000, 1),
    flat(1305900, "2026-06-17", 86000, 1),  # repeated source row
    flat(
        1282687,
        "2026-01-05",
        60000,
        3,
        CuprPersType="Juridiskā(s) persona(s)",
        CuprPersKind="LR reģistrēta uzņēmējsabiedrība",
        PrevPersCount="2",
        PrevPersKind="LR pilsonis, LR pilsonis",
    ),
    flat(1282529, "2025-01-05", 40000, 4, PregShareParts="1", PregNrOfShares="2"),
    *[
        flat(
            1261285,
            "2025-08-07",
            300000,
            n,
            FlatCount="3",
            Std="Ārpasaku iela 24 - 6, Rīga, LV-1006",
            PrevPersType="Juridiskā(s) persona(s)",
            PrevPersKind="sabiedriska organizācija, biedrība, nodibinājums",
        )
        for n in (6, 7, 8)
    ],
    flat(
        1250000,
        "2024-03-01",
        9000,
        9,
        ObjType="T",
        PregUtCode="1242",
        FlatCount="0",
        PregCount="1",
        FlatTotalArea="",
        PregTotalArea="18",
    ),
]
HOUSES = [
    {
        "DeaId": "1048997",
        "ObjType": "ZE",
        "Std": "Piemēru iela 40, Rēzekne, LV-4601",
        "DeaDate": "2021-09-30",
        "DeaAmount": "80000",
        "ParCadNrList": "21000110101",
        "ParShareParts": "1",
        "ParNrOfShares": "1",
        "ParTotalArea": "1040",
        "PurCode": "0801",
        "ParCount": "1",
        "BuiCount": "2",
        "BuiCadNr": f"2100011010100{n}",
        "BuiShareParts": "1",
        "BuiNrOfShares": "1",
        "BuiUtCode": code,
        "BuiUtKind": kind,
        "BuiGroundFloor": "2",
        "BuiTotalArea": area,
        **PERSON,
    }
    for n, code, kind, area in (
        (1, "1220", "Biroju ēkas", "385.9"),
        (2, "1242", "Garāžu ēkas", "208"),
    )
]
LANDS = [
    {
        "DeaId": "1242772",
        "ObjType": "Z",
        "Std": "Rīga",
        "DeaDate": "2024-10-11",
        "DeaAmount": "900",
        "ParCadNrList": "21000110101",
        "ParShareParts": "1",
        "ParNrOfShares": "1",
        "ParTotalArea": "50",
        "PurCode": "TR",
        "ParCount": "1",
        **PERSON,
        "PrevPersType": "Pašvaldība",
        "PrevPersKind": "pašvaldība",
    }
]


def write(path, kind, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, sorted(importer.REQUIRED[kind]), restval="")
        writer.writeheader()
        writer.writerows(rows)
    return path


def catalogues(files):
    return {
        kind: {
            "name": slug,
            "license_id": "CC-BY-4.0",
            "resources": [
                {
                    "id": rid,
                    "size": files[kind].stat().st_size,
                    "last_modified": "2026-09-10T08:23:34",
                    "url": f"https://data.gov.lv/dati/dataset/x/resource/{rid}/download/{kind}.csv",
                }
            ],
        }
        for kind, (slug, rid, _) in importer.DATASETS.items()
    }


@pytest.fixture
def snapshot(tmp_path):
    files = {
        kind: write(tmp_path / f"{kind}.csv", kind, rows)
        for kind, rows in (("apartment", APARTMENTS), ("house", HOUSES), ("land", LANDS))
    }
    path = tmp_path / "deals.sqlite"
    info = importer.publish_snapshot(files, catalogues(files), path, minimum=1)
    assert [item["kept_rows"] for item in info["resources"]] == [len(APARTMENTS), 2, 1]
    return path, files


def timeline(path, kind, reference, unit=None, today=date(2026, 10, 9)):
    import sqlite3

    with sqlite3.connect(path) as db:
        return deals.timeline_from(db, kind, reference, unit, today)


def test_building_lists_every_deal_once_newest_first_with_flat_details(snapshot):
    result = timeline(snapshot[0], "building", BUILDING)
    assert [deal["id"] for deal in result["deals"]] == [
        "1305900",
        "1282687",
        "1261285",
        "1282529",
        "1250000",
        "1108529",
        "799327",
    ]
    latest = result["deals"][0]
    assert (
        latest["date"] == "2026-06-17" and latest["amount"] == 86000 and latest["priceM2"] == 1720
    )
    assert latest["objects"] == [
        {
            "type": "Dzīvoklis",
            "areaM2": 50.0,
            "reference": f"{BUILDING}001",
            "label": "Dz. 1",
            "rooms": 2,
            "floor": "1",
            "land": {"share": "34/297", "areaM2": 96.62},
        }
    ]
    assert latest["seller"] == {
        "count": 1,
        "type": "Fiziskā persona",
        "kinds": [{"label": "LR pilsonis", "count": 1}],
    }
    assert latest["buyer"]["kinds"] == [{"label": "ārvalstnieks", "count": 1}]
    assert result["units"][0] == {"reference": f"{BUILDING}001", "label": "Dz. 1", "count": 3}


def test_bundled_deal_appears_once_without_price_per_m2(snapshot):
    bundle = next(
        deal
        for deal in timeline(snapshot[0], "building", BUILDING)["deals"]
        if deal["id"] == "1261285"
    )
    assert (
        bundle["objectCount"] == 3
        and bundle["composition"] == "3 objekti"
        and bundle["priceM2"] is None
    )
    # The shared property address does not name each flat in a bundle.
    assert [item["label"] for item in bundle["objects"]] == [
        "Telpu grupa 6",
        "Telpu grupa 7",
        "Telpu grupa 8",
    ]
    assert bundle["buyer"] == {
        "count": 1,
        "type": "Juridiskā persona",
        "kinds": [{"label": "sabiedriska organizācija, biedrība, nodibinājums", "count": 1}],
    }


def test_party_counts_partial_shares_and_premises_groups(snapshot):
    by_id = {deal["id"]: deal for deal in timeline(snapshot[0], "building", BUILDING)["deals"]}
    assert by_id["1282687"]["seller"]["type"] == "Juridiskā persona"
    assert by_id["1282687"]["buyer"] == {
        "count": 2,
        "type": "Fiziskās personas",
        "kinds": [{"label": "LR pilsonis", "count": 2}],
    }
    assert by_id["1282529"]["priceM2"] is None and by_id["1282529"]["objects"][0]["share"] == "1/2"
    assert by_id["1250000"]["objects"][0]["type"] == "Telpu grupa · Garāžu ēkas"
    assert by_id["1250000"]["objects"][0]["label"] == "Telpu grupa 9"


def test_median_uses_single_whole_flats_and_needs_three_sales(snapshot):
    summary = timeline(snapshot[0], "building", BUILDING)["summary"]
    assert summary["basis"] == "flats"
    assert summary["recent"] == {"from": "2023-10-09", "count": 2, "medianPriceM2": None}
    assert summary["all"] == {"count": 4, "medianPriceM2": 1450.0}


def test_unit_filter_keeps_building_summary(snapshot):
    result = timeline(snapshot[0], "building", BUILDING, f"{BUILDING}001")
    assert result["count"] == 3 and {deal["id"] for deal in result["deals"]} == {
        "799327",
        "1108529",
        "1305900",
    }
    assert result["summary"]["all"]["count"] == 4 and len(result["units"]) == 7


def test_parcel_shows_land_and_bundled_house_deals_once(snapshot):
    result = timeline(snapshot[0], "parcel", "21000110101")
    land, house = result["deals"]  # newest first
    assert (
        house["composition"] == "1 zemes vienība · 2 būves"
        and house["priceM2"] is None
        and len(house["objects"]) == 2
    )
    assert land["priceM2"] == 18 and land["buyer"]["type"] == "Pašvaldība"
    building = timeline(snapshot[0], "building", "21000110101001")["deals"]
    assert len(building) == 1 and [item["type"] for item in building[0]["objects"]] == [
        "Biroju ēkas"
    ]


def test_schema_change_preserves_previous_snapshot(snapshot, tmp_path):
    path, files = snapshot
    before = path.read_bytes()
    broken = tmp_path / "broken.csv"
    broken.write_text('"DeaId","DeaDate"\n"1","2026-01-01"\n', encoding="utf-8")
    files = {**files, "land": broken}
    with pytest.raises(ValueError):
        importer.publish_snapshot(files, catalogues(files), path, minimum=1)
    assert path.read_bytes() == before


def test_api_validates_references_and_reports_missing_snapshot(snapshot, monkeypatch, tmp_path):
    client = TestClient(app)
    assert client.get(f"/api/v1/map/property-deals/building/{BUILDING}0").status_code == 422
    assert (
        client.get(
            "/api/v1/map/property-deals/parcel/21000110101?unit=21000110101001001"
        ).status_code
        == 422
    )
    assert (
        client.get(
            f"/api/v1/map/property-deals/building/{BUILDING}?unit=01000000000001001"
        ).status_code
        == 422
    )
    monkeypatch.setattr(deals, "SNAPSHOT", tmp_path / "missing.sqlite")
    assert client.get(f"/api/v1/map/property-deals/building/{BUILDING}").status_code == 503
    monkeypatch.setattr(deals, "SNAPSHOT", snapshot[0])
    response = client.get(f"/api/v1/map/property-deals/building/{BUILDING}")
    assert response.status_code == 200 and response.json()["count"] == 7
    with pytest.raises(HTTPException):
        deals.timeline("building", "../../etc")


def test_blank_building_code_never_becomes_a_phantom_building():
    house = {**HOUSES[0]}
    assert (
        importer.parse("house", {**house, "BuiCadNr": "2100011010101"}, {}, {})[0][6]
        == "02100011010101"
    )
    for code in ("", "5", "123456789012"):
        assert importer.parse("house", {**house, "BuiCadNr": code}, {}, {}) is None
    assert importer.parse("apartment", {**APARTMENTS[0], "BuiCadNr": ""}, {}, {}) is None
