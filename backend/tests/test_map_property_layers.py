import json
from io import BytesIO

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from atlas.maps.realestate import energy_certificates, property_source
from atlas.maps.realestate import layers as layer


@pytest.fixture
def client(monkeypatch):
    layer._CACHE.clear()
    monkeypatch.setattr(layer, "_snapshot_result", lambda *a: None)
    app = FastAPI()
    app.include_router(layer.router)
    app.include_router(energy_certificates.router)
    return TestClient(app)


def record(**extra):
    return {
        "_id": 1,
        property_source._LNG: 24.12,
        property_source._LAT: 56.95,
        "Buves_nosaukums": "Test ēka",
        "Buvniecibas_lietas_numurs": "BIS-1-1",
        **extra,
    }


@pytest.mark.parametrize(
    "bbox", ["nan,56.9,24.2,57", "24,57,24.1,56.9", "1,2,3", "24;DROP TABLE,56,24.1,56.1"]
)
def test_invalid_bbox_never_fetch(client, monkeypatch, bbox):
    monkeypatch.setattr(layer, "fetch_features", lambda *a: pytest.fail("unexpected fetch"))
    assert (
        client.get("/api/v1/map/property-layers/newBuildings", params={"bbox": bbox}).status_code
        == 400
    )


def test_allowed_fields_coordinates_and_truncation(client, monkeypatch):
    monkeypatch.setattr(
        layer,
        "fetch_features",
        lambda *a: [record(ownerName="private", phone="private"), record(_id=2)],
    )
    reply = client.get(
        "/api/v1/map/property-layers/newBuildings",
        params={"bbox": "24.1,56.94,24.14,56.97", "limit": 1},
    )
    assert reply.status_code == 200
    body = reply.json()
    assert body["limited"] is True
    assert len(body["features"]) == 1
    assert body["features"][0]["geometry"]["coordinates"] == [24.12, 56.95]
    assert body["features"][0]["properties"] == {
        "id": "1",
        "title": "Test ēka",
        "caseNumber": "BIS-1-1",
    }
    assert body["source"]["licence"] == "CC0-1.0"


def test_missing_invalid_outside_coordinates_are_not_invented():
    rows = [
        record(**{property_source._LNG: None}),
        record(**{property_source._LNG: True}),
        record(**{property_source._LAT: float("nan")}),
        record(**{property_source._LNG: 25}),
    ]
    assert (
        property_source.feature_collection(rows, (24.1, 56.94, 24.14, 56.97), 500)["features"] == []
    )


def test_success_cached_failure_not_cached(client, monkeypatch):
    calls = []

    def fetch(*args):
        calls.append(1)
        if len(calls) == 1:
            raise TimeoutError
        return [record()]

    monkeypatch.setattr(layer, "fetch_features", fetch)
    params = {"bbox": "24.1,56.94,24.14,56.97"}
    assert client.get("/api/v1/map/property-layers/newBuildings", params=params).status_code == 502
    assert client.get("/api/v1/map/property-layers/newBuildings", params=params).status_code == 200
    assert client.get("/api/v1/map/property-layers/newBuildings", params=params).status_code == 200
    assert len(calls) == 2


def test_offshore_no_fetch(client, monkeypatch):
    monkeypatch.setattr(layer, "fetch_features", lambda *a: pytest.fail("unexpected fetch"))
    assert (
        client.get(
            "/api/v1/map/property-layers/newBuildings", params={"bbox": "10,40,10.1,40.1"}
        ).json()["features"]
        == []
    )


def test_fetch_byte_bound_and_source_failure(monkeypatch):
    class Reply:
        def __init__(self, payload):
            self.payload = payload

        def open(self, *args, **kwargs):
            return BytesIO(self.payload)

    monkeypatch.setattr(property_source, "HTTP", Reply(b"x" * (property_source._MAX_BYTES + 1)))
    with pytest.raises(ValueError):
        property_source.fetch_features((24.1, 56.94, 24.14, 56.97), 500)
    monkeypatch.setattr(property_source, "HTTP", Reply(json.dumps({"success": False}).encode()))
    with pytest.raises(ValueError):
        property_source.fetch_features((24.1, 56.94, 24.14, 56.97), 500)


def test_fixed_source_query_and_limit():
    query = property_source.feature_query((24.1, 56.94, 24.14, 56.97), 10)
    assert f'FROM "{property_source._CASES_RESOURCE}"' in query
    assert query.endswith('ORDER BY "_id" LIMIT 11')
    assert "BETWEEN 24.10000000 AND 24.14000000" in query


@pytest.mark.parametrize(
    "kind, expected", [("reconstruction", "Pārbūve"), ("demolition", "Nojaukšana")]
)
def test_object_categories_use_exact_official_classification(client, monkeypatch, kind, expected):
    query = property_source.feature_query((24.1, 56.94, 24.14, 56.97), 10, kind)
    assert f'FROM "{property_source._OBJECTS_RESOURCE}"' in query
    assert f""""Buvniecibas_veids" = '{expected}' """ in query
    assert '"Buves_objekta_adreses_teksts" AS "Buves_adreses_teksts"' in query
    monkeypatch.setattr(layer, "fetch_features", lambda *a: [record()])
    body = client.get(
        f"/api/v1/map/property-layers/{kind}", params={"bbox": "24.1,56.94,24.14,56.97"}
    ).json()
    assert body["features"][0]["properties"]["constructionType"] == expected
    assert body["source"]["url"] == property_source._OBJECTS_SOURCE


def test_unknown_layer_rejected(client, monkeypatch):
    monkeypatch.setattr(layer, "fetch_features", lambda *a: pytest.fail("unexpected fetch"))
    assert (
        client.get(
            "/api/v1/map/property-layers/arbitrary", params={"bbox": "24.1,56.94,24.14,56.97"}
        ).status_code
        == 422
    )


@pytest.mark.parametrize("kind", ["apartmentTransactions", "landTransactions", "houseTransactions"])
def test_transaction_joins_and_numeric_coordinates(kind):
    query = property_source.feature_query((24.1, 56.94, 24.14, 56.97), 10, kind)
    assert 'CASE WHEN c."DdE"::text' in query
    assert 'THEN c."DdE"::numeric END BETWEEN 24.10000000 AND 24.14000000' in query
    assert 'ON c."DeaId" = d."DeaId"' in query
    if kind == "landTransactions":
        assert """replace(d."ParCadNrList", ' ', '')""" in query
        assert """LIKE ('%,' || c."ParCadNr" || ',%')""" in query
    elif kind == "houseTransactions":
        assert """LTRIM(c."BuiCadNr", '0') = d."BuiCadNr"::text""" in query
    else:
        assert 'c."PregCadNr" = d."PregCadNr"' in query
        assert """d."ObjType" = 'Dz' """ in query
    assert query.endswith("LIMIT 11")


def test_transactions_source_coordinates_total_amount_scope_no_person_fields():
    rows = [
        {
            "_id": 3,
            "DeaId": 123,
            "DdE": "24.12",
            "DdN": "56.95",
            "Std": "Adrese",
            "DeaAmount": 100,
            "DeaDate": "2020-01-02T00:00:00",
            "cadastralDesignation": "01000000001",
            "CuprPersType": "private",
        }
    ]
    result = property_source.feature_collection(
        rows, (24.1, 56.94, 24.14, 56.97), 500, "landTransactions"
    )
    props = result["features"][0]["properties"]
    assert props["id"] == "123-3"
    assert props["transactionAmount"] == "100"
    assert "CuprPersType" not in props
    assert "visa darījuma summa" in props["amountScope"].lower()
    assert result["features"][0]["geometry"]["coordinates"] == [24.12, 56.95]
    assert result["source"]["licence"] == "CC-BY-4.0"


def test_transaction_invalid_coordinates_skipped():
    rows = [
        {"DdE": "", "DdN": "56.95"},
        {"DdE": "nan", "DdN": "56.95"},
        {"DdE": "25", "DdN": "56.95"},
    ]
    assert not property_source.feature_collection(
        rows, (24.1, 56.94, 24.14, 56.97), 500, "landTransactions"
    )["features"]


def energy_csv(rows):
    import csv
    from io import StringIO

    output = StringIO()
    writer = csv.DictWriter(
        output,
        fieldnames=[
            *energy_certificates._FIELDS,
            "Objektu_identificejosie_kadastra_apzimejumi",
            "Neatkarigais_eksperts",
        ],
    )
    writer.writeheader()
    writer.writerows(rows)
    output.seek(0)
    return output


def energy_record(**extra):
    return {
        "Dokumenta_numurs": "BIS/ĒED-test",
        "Dokumenta_veids": "Ēkas energosertifikāts",
        "Statuss": "Ir spēkā",
        "Izdosanas_datums": "2024-02-03",
        "Deriguma_termins": "2034-02-03",
        "Ekas_energoefektivitates_klase": "A",
        "Novertejuma_veids": "Aprēķinātā",
        "Objektu_identificejosie_kadastra_apzimejumi": "01000852143001",
        **extra,
    }


def test_energy_exact_building_identity_no_parcel_or_room_or_people():
    index = energy_certificates._parse_certificates(
        energy_csv(
            [
                energy_record(
                    Neatkarigais_eksperts="Never expose",
                    Objektu_identificejosie_kadastra_apzimejumi="01000852143001; 01000852143002;01000852143;01000852143001001",
                ),
            ]
        )
    )
    assert set(index) == {"01000852143001", "01000852143002"}
    assert index["01000852143001"][0]["energyClass"] == "A"
    assert "Neatkarigais_eksperts" not in index["01000852143001"][0]
    assert "Never expose" not in json.dumps(index)


def test_energy_assessments_not_conflated_and_latest_first():
    index = energy_certificates._parse_certificates(
        energy_csv(
            [
                energy_record(Izdosanas_datums="2022-01-01"),
                energy_record(Dokumenta_numurs="BIS/new", Izdosanas_datums="2025-01-01"),
                energy_record(Novertejuma_veids="Izmērītā", Ekas_energoefektivitates_klase="C"),
            ]
        )
    )
    records = index["01000852143001"]
    assert len(records) == 3
    assert records[0]["documentNumber"] == "BIS/new"
    assert {r["energyClass"] for r in records} == {"A", "C"}


def test_energy_expired_overrides_stale_source_status():
    from datetime import date

    today = date(2026, 10, 1)
    assert (
        energy_certificates._validity(
            {"expiresAt": "2020-01-01", "sourceStatus": "Ir spēkā"}, today
        )
        == "expired"
    )
    assert (
        energy_certificates._validity(
            {"expiresAt": "2030-01-01", "sourceStatus": "Zaudējis spēku"}, today
        )
        == "notCurrent"
    )
    assert (
        energy_certificates._validity(
            {"expiresAt": "2030-01-01", "sourceStatus": "Ir spēkā"}, today
        )
        == "current"
    )
    assert (
        energy_certificates._validity({"expiresAt": "", "sourceStatus": "Ir spēkā"}, today)
        == "unknown"
    )


def test_energy_route_rejects_partial_id_and_limits_results(client, monkeypatch):
    index = energy_certificates._parse_certificates(
        energy_csv([energy_record(Dokumenta_numurs=f"BIS/{i}") for i in range(8)])
    )
    monkeypatch.setattr(
        energy_certificates,
        "_certificate_index",
        lambda: {"buildings": index, "fetchedAt": "now", "sourceModifiedAt": "yesterday"},
    )
    assert client.get("/api/v1/map/property-layers/building-energy/01000852143").status_code == 400
    body = client.get("/api/v1/map/property-layers/building-energy/01000852143001").json()
    assert len(body["items"]) == 5
    assert body["total"] == 8 and body["limited"] is True
    assert body["source"]["licence"] == "CC0-1.0"


def test_energy_source_error_not_empty_success(client, monkeypatch):
    def fail():
        raise TimeoutError

    monkeypatch.setattr(energy_certificates, "_certificate_index", fail)
    assert (
        client.get("/api/v1/map/property-layers/building-energy/01000852143001").status_code == 502
    )


def test_energy_schema_and_row_limits(monkeypatch):
    from io import StringIO

    with pytest.raises(ValueError):
        energy_certificates._parse_certificates(StringIO("wrong,columns\nx,y"))
    monkeypatch.setattr(energy_certificates, "_MAX_ROWS", 1)
    with pytest.raises(ValueError):
        energy_certificates._parse_certificates(energy_csv([energy_record(), energy_record()]))


def test_energy_metadata_rejects_offsite_url(monkeypatch):
    data = {
        "success": True,
        "result": {
            "id": energy_certificates._RESOURCE,
            "package_id": energy_certificates._PACKAGE,
            "url": "https://attacker.example/data.csv",
        },
    }

    class Reply:
        def open(self, *args, **kwargs):
            return BytesIO(json.dumps(data).encode())

    monkeypatch.setattr(energy_certificates, "HTTP", Reply())
    with pytest.raises(ValueError):
        energy_certificates._download_url()


@pytest.mark.parametrize(
    "kind",
    [
        "newBuildings",
        "reconstruction",
        "demolition",
        "apartmentTransactions",
        "landTransactions",
        "houseTransactions",
    ],
)
def test_national_overview_exact_counts_and_bounded_payload(client, monkeypatch, kind):
    calls = []

    def fetch(query, limit, timeout=8):
        calls.append(query)
        return [{"x": 96, "y": 379, "count": 1201}, {"x": 97, "y": 380, "count": 77}]

    monkeypatch.setattr(property_source, "fetch_sql", fetch)
    monkeypatch.setattr(
        layer, "fetch_features", lambda *a: pytest.fail("detail query for national view")
    )
    body = client.get(
        f"/api/v1/map/property-layers/{kind}", params={"bbox": "19,54,30,60", "zoom": 6}
    ).json()
    assert body["mode"] == "overview" and body["aggregates"] is True
    assert body["countScope"] == "objects" and body["total"] == 1278
    assert len(body["features"]) == 2 and body["limited"] is False
    feature = body["features"][0]
    assert feature["properties"]["point_count"] == 1201
    assert feature["properties"]["expansionZoom"] == 12
    assert feature["properties"]["cellWest"] == 24
    assert feature["geometry"]["coordinates"] == [24.125, 56.925]
    assert "address" not in feature["properties"]
    assert "GROUP BY 1, 2" in calls[0] and "LIMIT 5001" in calls[0]
    # Reuse national aggregates for a different viewport and requested detail limit.
    again = client.get(
        f"/api/v1/map/property-layers/{kind}", params={"bbox": "23,56,25,57", "zoom": 7, "limit": 1}
    )
    assert again.json() == body and len(calls) == 1


def test_overview_uses_exact_transaction_identity_and_category():
    for kind in property_source.TRANSACTIONS:
        query = property_source.overview_query(kind, (0.25, 0.15))
        assert 'SELECT DISTINCT c."_id"' in query
        assert 'ON c."DeaId" = d."DeaId"' in query
        assert "DeaAmount" not in query
        if kind == "apartmentTransactions":
            assert "d.\"ObjType\" = 'Dz' " in query
        elif kind == "landTransactions":
            assert "ParCadNrList" in query
        else:
            assert "LTRIM" in query


def test_wide_bounds_auto_overview_and_resolutions_cached_separately(client, monkeypatch):
    queries = []
    monkeypatch.setattr(
        property_source, "fetch_sql", lambda query, *a, **kw: queries.append(query) or []
    )
    for zoom in (6, 7, 8, 11, 14):
        result = client.get(
            "/api/v1/map/property-layers/newBuildings",
            params={"bbox": "20.9,55.6,28.3,58.15", "zoom": zoom},
        )
        assert result.status_code == 200 and result.json()["mode"] == "overview"
    assert len(queries) == 2
    assert "lng / 0.25" in queries[0] and "lng / 0.1" in queries[1]


@pytest.mark.parametrize(
    "rows",
    [
        [{"x": 96, "y": 379, "count": 0}],
        [{"x": 96, "y": 379, "count": 1.5}],
        [{"x": True, "y": 379, "count": 2}],
        [{"x": 1, "y": 1, "count": 2}],
        [{"x": 96, "y": 379, "count": 1}] * 2,
    ],
)
def test_overview_never_silently_accepts_bad_aggregates(rows):
    with pytest.raises(ValueError):
        property_source.overview_collection(rows, "newBuildings", (0.25, 0.15))


def test_failed_overview_retries_and_releases_singleflight(client, monkeypatch):
    calls = []

    def fetch(*a, **kw):
        calls.append(1)
        if len(calls) == 1:
            raise TimeoutError
        return []

    monkeypatch.setattr(property_source, "fetch_sql", fetch)
    params = {"bbox": "20.9,55.6,28.3,58.15", "zoom": 6}
    assert client.get("/api/v1/map/property-layers/newBuildings", params=params).status_code == 502
    assert client.get("/api/v1/map/property-layers/newBuildings", params=params).status_code == 200
    assert len(calls) == 2
