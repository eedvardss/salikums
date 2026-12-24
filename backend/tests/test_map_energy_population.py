import csv
import io
import json
import sqlite3
from datetime import date

import pytest
from pyproj import Transformer
from shapely import to_wkb
from shapely.geometry import box
from shapely.ops import transform

from atlas.maps.context.energy_population import (
    building_energy_collection,
    population_density_collection,
    publish,
)
from atlas.maps.context.import_energy_population import download


def csv_stream(rows):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    stream.seek(0)
    return stream


def certificate(**changes):
    return {
        "Dokumenta_numurs": "CERT-1",
        "Dokumenta_veids": "Ēkas energosertifikāts",
        "Statuss": "Ir spēkā",
        "Izdosanas_datums": "2026-01-01",
        "Deriguma_termins": "2036-01-01",
        "Objekta_veids": "Visa ēka",
        "Objektu_identificejosie_kadastra_apzimejumi": "01000010003001",
        "Ekas_energoefektivitates_klase": "B",
        "Energoefektivitates_novertesanas_veids": "Esošās ēkas",
        "Energija_apkurei_kwh_m_2_gada": "42.6",
        "Novertejuma_veids": "Ēkas energoefektivitātes novērtējums un rādītāji",
        **changes,
    }


def relation(document="CERT-1", kind="Ēka", reference="01000010003001"):
    return {
        "Energosertifikata_numurs": document,
        "Kadastra_objekta_veids": kind,
        "Kadastra_objekta_apzimejums": reference,
    }


@pytest.fixture
def cadastre(tmp_path):
    path = tmp_path / "cadastre.sqlite"
    with sqlite3.connect(path) as db:
        db.executescript(
            "CREATE TABLE metadata(key TEXT,value TEXT); CREATE TABLE features(kind TEXT,reference TEXT,geometry BLOB);"
        )
        db.executemany(
            "INSERT INTO metadata VALUES (?,?)", [("complete", "true"), ("generation", "test")]
        )
        geom = transform(
            Transformer.from_crs(4326, 3857, always_xy=True).transform,
            box(24.1, 56.9, 24.101, 56.901),
        )
        db.execute(
            "INSERT INTO features VALUES ('buildings',?,?)", ("01000010003001", to_wkb(geom))
        )
    return path


def energy(cadastre, certs, links=None):
    return building_energy_collection(
        csv_stream(certs),
        csv_stream(links or [relation()]),
        cadastre,
        {"publisher": "BIS", "url": "https://data.gov.lv"},
        today=date(2026, 10, 4),
    )


def test_energy_requires_an_exact_published_building_footprint(cadastre):
    data = energy(cadastre, [certificate()])
    item = data["features"][0]
    assert item["geometry"]["type"] == "Polygon"
    assert item["properties"]["energyClass"] == "B"
    assert item["properties"]["heatingKwhM2Year"] == 42.6
    assert item["geometry"]["coordinates"][0][0] == [24.101, 56.9]
    assert data["metadata"]["geometrySource"]["licence"] == "CC BY 4.0"
    with pytest.raises(ValueError, match="empty"):
        energy(
            cadastre,
            [certificate(Objektu_identificejosie_kadastra_apzimejumi="01000010003002")],
            [relation(reference="01000010003002")],
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"Objekta_veids": "Ēkas vienība"},
        {"Objekta_veids": ""},
        {"Dokumenta_veids": "Ēkas pagaidu energosertifikāts"},
        {"Statuss": "Zaudējis spēku"},
        {"Deriguma_termins": "2026-10-03"},
        {"Izdosanas_datums": "2026-10-05"},
        {"Energoefektivitates_novertesanas_veids": "Atjaunotas/pārbūvētas ēkas projektēšana"},
    ],
)
def test_energy_does_not_colour_parts_proposals_or_expired_certificates(cadastre, changes):
    with pytest.raises(ValueError, match="empty"):
        energy(cadastre, [certificate(**changes)])


def test_energy_does_not_promote_a_room_group_or_building_complex(cadastre):
    with pytest.raises(ValueError, match="empty"):
        energy(
            cadastre,
            [certificate()],
            [relation(), relation(kind="Telpu grupa", reference="01000010003001001")],
        )
    with pytest.raises(ValueError, match="empty"):
        energy(
            cadastre,
            [
                certificate(
                    Objektu_identificejosie_kadastra_apzimejumi="01000010003001;01000010003002"
                )
            ],
            [relation(), relation(reference="01000010003002")],
        )


def test_energy_chooses_latest_current_certificate_without_combining_ratings(cadastre):
    data = energy(
        cadastre,
        [
            certificate(),
            certificate(
                Dokumenta_numurs="CERT-2",
                Izdosanas_datums="2026-08-01",
                Ekas_energoefektivitates_klase="C",
            ),
        ],
        [relation(), relation(document="CERT-2")],
    )
    facts = data["features"][0]["properties"]
    assert facts["energyClass"] == "C"
    assert facts["documentNumber"] == "CERT-2"
    assert facts["certificateCount"] == 2


def test_energy_conflicting_assessments_are_not_arbitrarily_coloured(cadastre):
    with pytest.raises(ValueError, match="empty"):
        energy(cadastre, [certificate(), certificate(Ekas_energoefektivitates_klase="D")])


def population(values=("5", "20")):
    geometries = [
        box(24.1 + i / 100, 56.9, 24.11 + i / 100, 56.91).__geo_interface__
        for i in range(len(values))
    ]
    return {
        "codes": [f"1kmX50{i}Y300" for i in range(len(values))],
        "geoms": [json.dumps(g) for g in geometries],
        "data": list(values),
        "cnt": "67342",
    }


def density(payload):
    return population_density_collection(
        payload,
        {"su_id": "20", "name": "Režģis 1 km² (sauszeme)"},
        {"publisher": "CSP", "referenceDate": "2026-01-01"},
    )


def test_population_keeps_published_geometry_and_confidentiality_intervals():
    payload = population()
    result = density(payload)
    first, second = result["features"]
    assert first["geometry"] == json.loads(payload["geoms"][0])
    props = first["properties"]
    assert props["populationLabel"] == "1–10"
    assert props["populationLow"] == 1 and props["populationHigh"] == 10
    assert props["densityHigh"] == 10
    assert "population" not in props and "densityPerKm2" not in props
    assert second["properties"]["population"] == 20
    assert result["metadata"]["suppressedCount"] == 1
    assert result["metadata"]["year"] == 2026


def test_population_missing_or_changed_values_are_not_coerced_into_residents():
    for value in ("..", "", "-1", "3", "Infinity"):
        with pytest.raises(ValueError):
            density(population((value,)))
    payload = population()
    payload["geoms"].pop()
    with pytest.raises(ValueError, match="Mismatched"):
        density(payload)


def test_population_rejects_wrong_geometry_and_duplicates():
    payload = population()
    payload["codes"][1] = payload["codes"][0]
    with pytest.raises(ValueError, match="duplicate"):
        density(payload)
    payload = population()
    payload["geoms"][0] = json.dumps({"type": "Point", "coordinates": [24.1, 56.9]})
    with pytest.raises(ValueError, match="polygon"):
        density(payload)


def test_failed_publish_preserves_previous_snapshot(tmp_path):
    path = tmp_path / "density.geojson"
    result = density(population())
    publish(result, path)
    before = path.read_bytes()
    result["metadata"]["broken"] = float("nan")
    with pytest.raises(ValueError):
        publish(result, path)
    assert path.read_bytes() == before


@pytest.mark.parametrize(
    "url",
    [
        "http://data.gov.lv/",
        "https://localhost/",
        "https://data.gov.lv.evil.test/",
        "https://user:password@data.gov.lv/",
    ],
)
def test_download_rejects_unapproved_sources_before_network(url):
    with pytest.raises(ValueError, match="Unapproved"):
        download(url, 100)
