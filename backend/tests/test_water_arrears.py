"""Historical Rīgas ūdens arrears layer: import validation, matching, publication, API and place lookup.

Every PDF here is generated synthetic test data (TESTA DATI); nothing is a real report.
"""

import json
import sqlite3
from datetime import date
from decimal import Decimal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from atlas.addresses.context import BUILDING_RESOURCE
from atlas.maps.context import building_identity, utilities, water_arrears
from atlas.maps.context import import_water_arrears as importer
from atlas.maps.context import water_arrears_fixture as fixture
from atlas.maps.context import water_arrears_report as report

URL = "https://www.rigasudens.lv/sites/default/files/02.12.2026.pdf"
HEADING = "Parādi (pēc stāvokļa 01.12.2026)"
REGISTER = [
    ("1", "Testupes iela 14, Rīga, LV-1004"),
    ("2", "Maketa iela 10 k-1, Rīga, LV-1057"),
    ("3", "Paraugzemes prospekts 10, Rīga, LV-1067"),
    ("4", "Kārļa Valdemāriņa iela 77, Rīga, LV-1013"),
    ("5", "Izdomu iela 3, Rīga, LV-1016"),
    ("6", "Testa iela 5, Rīga, LV-1001"),
    ("7", "Testa iela 5, Rīga, LV-1002"),  # two register addresses share one building key
    ("8", "Testupes iela 3, Rīga, LV-1004"),
    ("9", "Testupes iela 14, Kandava, Tukuma nov., LV-3120"),
]


def _register(path, rows=REGISTER, retired=("Testupes iela 30, Rīga, LV-1004",)):
    db = sqlite3.connect(path)
    db.execute(
        "CREATE TABLE addresses(resource TEXT, code TEXT, data TEXT, PRIMARY KEY(resource, code))"
    )
    db.execute("CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT)")
    entries = [(code, std, "") for code, std in rows] + [
        (f"r{i}", std, "2020.01.01") for i, std in enumerate(retired)
    ]
    for index, (code, std, ended) in enumerate(entries):
        data = {"KODS": code, "TIPS_CD": "108", "STATUSS": "EKS", "STD": std, "DAT_BEIG": ended,
                "DD_E": f"{24.1 + index / 100:.6f}", "DD_N": f"{56.9 + index / 100:.6f}"}  # fmt: skip
        db.execute(
            "INSERT INTO addresses VALUES (?, ?, ?)",
            (BUILDING_RESOURCE, code, json.dumps(data, ensure_ascii=False)),
        )
    meta = {
        "schema_version": 1,
        "imported_at": "2026-10-04T15:44:52+00:00",
        "resources": [{"source_modified_at": "2026-09-30"}],
    }
    db.execute("INSERT INTO metadata VALUES ('snapshot', ?)", (json.dumps(meta),))
    db.commit()
    db.close()


@pytest.fixture
def env(tmp_path, monkeypatch):
    """Isolated address register, snapshot folders and environment."""
    _register(tmp_path / "addresses.sqlite")
    monkeypatch.setenv("ATLAS_ADDRESS_REGISTER_PATH", str(tmp_path / "addresses.sqlite"))
    monkeypatch.setattr(water_arrears, "SNAPSHOT_DIR", tmp_path / "real")
    monkeypatch.setattr(water_arrears, "FIXTURE_DIR", tmp_path / "fixture")
    for name in ("ATLAS_PUBLIC_MODE", "ATLAS_ALLOW_FIXTURE_LAYERS", "ATLAS_UTILITY_DEBTS_APPROVED"):
        monkeypatch.delenv(name, raising=False)
    return tmp_path


def _pdf(tmp_path, name="02.12.2026.pdf", rows=fixture.DEBT_ROWS, **kwargs):
    path = tmp_path / name
    path.write_bytes(fixture.debt_pdf(rows, **kwargs))
    return path


def _import(tmp_path, *extra, url=URL, rows=fixture.DEBT_ROWS, **kwargs):
    pdf = _pdf(tmp_path, rows=rows, **kwargs)
    return importer.main(["--pdf", str(pdf), "--source-url", url, *extra])


def _client():
    app = FastAPI()
    app.include_router(water_arrears.router)
    app.include_router(utilities.router)
    return TestClient(app)


# Amounts and dates


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("1 234,56", "1234.56"),
        ("1 234.56", "1234.56"),
        ("1234.56", "1234.56"),
        ("1 234 567,89", "1234567.89"),
        ("0.00", "0.00"),
    ],
)
def test_amounts_are_eur_with_cents_in_latvian_formats(text, value):
    assert utilities.parse_amount(text) == Decimal(value)


@pytest.mark.parametrize(
    "text", ["1.234,56", "1,234.56", "12 34.56", "12.3", "12", "-5.00", "1 2345.00"]
)
def test_malformed_amounts_are_refused(text):
    with pytest.raises(ValueError):
        utilities.parse_amount(text)


def test_report_date_must_fit_the_file_name():
    as_of = date(2026, 5, 5)
    assert (
        report.date_problem(as_of, "https://www.rigasudens.lv/sites/default/files/06.05.2026.pdf")
        is None
    )
    assert (
        report.date_problem(
            as_of, "https://www.rigasudens.lv/sites/default/files/06.05.2026_MP.pdf"
        )
        is None
    )
    assert "file name is dated 2026-06-04" in report.date_problem(
        as_of, "https://www.rigasudens.lv/x/04.06.2026.pdf"
    )
    assert "file name is dated 2026-05-04" in report.date_problem(
        as_of, "https://www.rigasudens.lv/x/04.05.2026.pdf"
    )
    assert "no DD.MM.YYYY" in report.date_problem(
        as_of, "https://www.rigasudens.lv/app/uploads/2026/05/paradi.pdf"
    )


def test_date_mismatch_is_refused_unless_forced(env, capsys):
    url = "https://www.rigasudens.lv/sites/default/files/04.11.2026.pdf"
    assert _import(env, url=url) == 1
    assert "file name is dated 2026-11-04" in capsys.readouterr().out
    assert not (env / "real" / "active.json").exists()
    assert _import(env, "--force-date", url=url) == 0
    published = json.loads((env / "real" / "active.json").read_text())
    assert published["reports"][0]["date_check"] == "forced"


# Completeness accounting


def test_every_data_looking_line_is_parsed_or_accounted_for():
    lines = (
        HEADING,
        "Objekta nosaukums          Parāds (EUR)",
        "Testupes iela 14, Rīga, LV-1004        1 234.56",
        "Izdomu iela 3, Rīga, LV-1016          12.00",
        "Izdomu iela 3, Rīga, LV-1016          14.00",
        "Testupes iela 20, Rīga, LV-1004        0.00",
        "Testupes iela 22, Rīga, LV-1004        -50.00",
        "Mazā Testrobežu iela 2, Ulbroka, Stopiņu pag., Ropažu nov., LV-2130     5.00",
    )
    text = "\n".join(lines)
    rows = report.account(text, "reported-debt")
    assert [row.category for row in rows] == [
        "parsed",
        "duplicate",
        "duplicate",
        "non_positive",
        "non_positive",
        "outside_riga",
    ]
    assert report.buildings(rows)["testupes iela 14"].amount == Decimal("1234.56")
    assert report.unparsed_problems(rows) == []
    # The import's accounting and the publication parser agree on every building.
    assert report.parser_disagreement(rows, utilities.parse_debts(text, URL, "ru")) is None


@pytest.mark.parametrize(
    "line",
    [
        "Testupes iela 14, Rīga, LV-1004 123.45",  # one space only
        "Testupes iela 14, Rīga, LV-1004        1.234,56",  # dot thousands separator
        "Kopā        2 000.00",  # a total line is not a building
        "Testupes iela 14, Rīga, LV-1004        12.00   Kavē",  # flag on a debt report
        "Piemēru gatve 1 - Rīga        12.00",
    ],
)
def test_an_unparsed_data_looking_line_fails_the_import(line):
    rows = report.account(
        f"{HEADING}\nTestupes iela 3, Rīga, LV-1004        10.00\n{line}", "reported-debt"
    )
    assert [row.category for row in rows] == ["parsed", "unparsed"]
    assert report.unparsed_problems(rows) == [
        f"Line 3 looks like a data row but was not parsed: {line}"
    ]


def test_import_with_an_unparsed_line_publishes_nothing(env, capsys):
    rows = (*fixture.DEBT_ROWS, ("Kopā", "4 888.87 EUR"))
    assert _import(env, rows=rows) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["reports"][0]["statistics"]["unparsed_rows"] == 1
    assert "Kopā" in out["reports"][0]["unparsed_lines"][0]["text"]
    assert not (env / "real" / "active.json").exists()


def test_every_page_must_yield_text(env, capsys):
    assert _import(env, empty_page=True) == 1
    assert "Page 2 has no extractable text" in capsys.readouterr().out


def test_non_pdf_and_unofficial_sources_are_refused(env, capsys):
    fake = env / "02.12.2026.pdf"
    fake.write_text("not a pdf")
    assert importer.main(["--pdf", str(fake), "--source-url", URL]) == 2
    assert "is not a PDF" in capsys.readouterr().err
    assert _import(env, url="https://example.com/02.12.2026.pdf") == 1
    assert _import(env, url=fixture.FIXTURE_URL) == 1  # a .invalid URL never passes as real
    assert _import(env, "--fixture", url=URL) == 1  # and a fixture never carries the official host


def test_new_rīga_street_types_have_building_keys():
    key = building_identity.building_key
    assert key("Paraugzemes prospekts 10, Rīga, LV-1067", True) == "paraugzemes prospekts 10"
    assert key("Paraugrīvas šoseja 1B, Rīga", True) == "paraugrīvas šoseja 1b"
    assert key("11. parauga krastmala 35, Rīga", True) == "11. parauga krastmala 35"
    assert key("Jāņparauga sēta 5, Rīga", True) == "jāņparauga sēta 5"
    assert key("Paraugzemes prospekts 10, Jelgava", True) is None


def test_repayment_flag_is_read_in_either_case():
    for flag in ("kavē", "Kavē"):
        reading = utilities.read_debt_line(
            f"Testupes iela 14, Rīga, LV-1004    40.50   {flag}", "ru", "repayment-agreement"
        )
        assert reading.delayed is True and reading.amount == Decimal("40.50")


# Matching and statistics


def test_dry_run_counts_exact_key_ambiguous_unmatched_and_excluded_rows(env, capsys):
    rows = (*fixture.DEBT_ROWS, ("Testa iela 5, Rīga", "123.00"))
    assert _import(env, "--dry-run", rows=rows) == 0
    stats = json.loads(capsys.readouterr().out)["reports"][0]["statistics"]
    assert stats == {
        "total_rows": 10,
        "parsed_buildings": 6,
        "matched_exact": 3,  # Testupes 14, Maketa 10 k-1, Paraugzemes prospekts 10
        "matched_key": 1,  # Kārļa Valdemāriņa 77 without postcode
        "ambiguous": 1,  # Testa iela 5: two register addresses share the key
        "unmatched": 1,  # Testa iela 999
        "excluded_duplicate_rows": 2,
        "excluded_duplicate_buildings": 1,
        "outside_riga_rows": 1,
        "non_positive_rows": 1,
        "unparsed_rows": 0,
        "sum_parsed_eur": 5011.87,
        "sum_matched_eur": 4111.10,
    }
    assert not (env / "real").exists()  # a dry run publishes nothing


def test_matching_never_guesses():
    index = importer.RigaIndex(
        {"testupes iela 14, rīga, lv-1004": [{"code": "1"}]},
        {"testupes iela 14": [{"code": "1"}], "testa iela 5": [{"code": "6"}, {"code": "7"}]},
    )

    def row(address):
        return report.Row(
            1,
            address,
            "parsed",
            address,
            building_identity.building_key(address, True),
            Decimal(1),
            False,
        )

    assert importer.match(row("TESTUPES  iela 14, Rīga, LV-1004"), index) == (
        "exact",
        {"code": "1"},
    )
    assert importer.match(row("Testupes iela 14, Rīga, LV-1099"), index) == ("key", {"code": "1"})
    assert importer.match(row("Testa iela 5, Rīga"), index) == ("ambiguous", None)
    assert importer.match(row("Testupes iela 15, Rīga, LV-1004"), index) == ("unmatched", None)


def test_register_index_uses_only_active_rīga_building_addresses(env):
    with importer.open_snapshot() as (db, _):
        index = importer.load_riga_buildings(db)
    assert "testupes iela 30" not in index.by_key  # retired
    assert [place["code"] for place in index.by_key["testupes iela 14"]] == [
        "1"
    ]  # Kandava is not Rīga
    assert len(index.by_key["testa iela 5"]) == 2


# Publication


def test_publication_is_atomic_and_keeps_the_previous_snapshot(env):
    assert _import(env) == 0
    first = (env / "real" / "active.json").read_bytes()
    assert _import(env, rows=fixture.DEBT_ROWS[:2]) == 0
    assert (env / "real" / "previous.json").read_bytes() == first
    assert sorted(path.name for path in (env / "real").iterdir()) == [
        "active.json",
        "previous.json",
    ]
    current = (env / "real" / "active.json").read_bytes()
    with pytest.raises(TypeError):
        importer.publish({"unserialisable": object()}, env / "real")
    assert (env / "real" / "active.json").read_bytes() == current
    assert sorted(path.name for path in (env / "real").iterdir()) == [
        "active.json",
        "previous.json",
    ]


def test_snapshot_records_provenance_features_and_unresolved_addresses(env):
    assert _import(env) == 0
    snapshot = json.loads((env / "real" / "active.json").read_text())
    assert snapshot["fixture"] is False and snapshot["provider"] == "Rīgas ūdens"
    section = snapshot["reports"][0]
    assert (
        section["as_of"] == "2026-12-01" and section["pages"] == 1 and len(section["sha256"]) == 64
    )
    feature = next(f for f in section["features"] if f["code"] == "1")
    assert feature["std"] == "Testupes iela 14, Rīga, LV-1004" and feature["match"] == "exact"
    assert (
        feature["amount"] == 111.11
        and feature["currency"] == "EUR"
        and feature["scope"] == "building-total"
    )
    assert section["unmatched"] == ["Testa iela 999, Rīga, LV-1001"]
    assert section["excluded_duplicates"] == ["Izdomu iela 3, Rīga, LV-1016"] * 2


def test_remove_unpublishes(env):
    assert _import(env) == 0
    assert importer.main(["--remove"]) == 0
    assert not (env / "real" / "active.json").exists()
    assert water_arrears.lookup("Testupes iela 14, Rīga, LV-1004") is None


# API


def _publish_fixture(env):
    debt = _pdf(env, name="d.pdf")
    repayment = env / "r.pdf"
    repayment.write_bytes(fixture.repayment_pdf())
    args = [
        "--fixture",
        "--pdf",
        str(debt),
        "--source-url",
        fixture.FIXTURE_URL,
        "--repayment-pdf",
        str(repayment),
    ]
    assert importer.main([*args, "--repayment-source-url", fixture.FIXTURE_REPAYMENT_URL]) == 0


def test_fixture_is_served_only_with_the_explicit_development_switch(env, monkeypatch):
    _publish_fixture(env)
    client = _client()
    body = client.get("/api/v1/map/utilities/water-arrears.geojson").json()
    assert body["features"] == [] and body["metadata"] == {
        "available": False,
        "reason": "not-loaded",
        "provider": "Rīgas ūdens",
    }
    monkeypatch.setenv("ATLAS_ALLOW_FIXTURE_LAYERS", "true")
    response = client.get("/api/v1/map/utilities/water-arrears.geojson")
    assert response.json()["metadata"]["fixture"] is True and response.json()["total"] == 4
    assert response.headers["cache-control"] == "no-store"
    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "true")
    monkeypatch.setenv("ATLAS_UTILITY_DEBTS_APPROVED", "true")
    assert client.get("/api/v1/map/utilities/water-arrears.geojson").json()["features"] == []


def test_snapshot_in_the_wrong_folder_is_never_served(env, monkeypatch):
    _publish_fixture(env)
    (env / "real").mkdir()
    (env / "fixture" / "active.json").rename(env / "real" / "active.json")
    assert water_arrears.active() is None  # test data cannot pass as the real import


def test_geojson_shape_metadata_and_bbox(env):
    assert _import(env) == 0
    client = _client()
    response = client.get("/api/v1/map/utilities/water-arrears.geojson")
    assert response.headers["cache-control"] == "public, max-age=300"
    body = response.json()
    assert body["type"] == "FeatureCollection" and body["total"] == 4 and body["limited"] is False
    meta = body["metadata"]
    assert meta["available"] is True and meta["fixture"] is False and meta["asOf"] == "2026-12-01"
    assert meta["sourceUrl"] == URL and meta["statistics"]["matched_exact"] == 3
    feature = next(f for f in body["features"] if f["properties"]["code"] == "1")
    assert feature["geometry"] == {"type": "Point", "coordinates": [24.1, 56.9]}
    assert "kind" not in feature["properties"]  # the map dispatches inspections on `kind`
    assert (
        feature["properties"]["reportKind"] == "reported-debt"
        and feature["properties"]["amount"] == 111.11
    )
    clipped = client.get(
        "/api/v1/map/utilities/water-arrears.geojson", params={"bbox": "24.09,56.89,24.105,56.905"}
    )
    assert [f["properties"]["code"] for f in clipped.json()["features"]] == ["1"]
    assert (
        client.get(
            "/api/v1/map/utilities/water-arrears.geojson", params={"bbox": "25,56,24,57"}
        ).status_code
        == 400
    )
    assert (
        client.get(
            "/api/v1/map/utilities/water-arrears", params={"kind": "repayment-agreement"}
        ).json()["reason"]
        == "kind-not-loaded"
    )


def test_no_snapshot_says_not_loaded_never_zero(env):
    client = _client()
    response = client.get("/api/v1/map/utilities/water-arrears")
    assert response.json() == {
        "available": False,
        "reason": "not-loaded",
        "provider": "Rīgas ūdens",
    }
    assert response.headers["cache-control"] == "no-store"


def test_public_deployment_needs_the_recorded_permission(env, monkeypatch):
    assert _import(env) == 0
    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "true")
    assert water_arrears.metadata()["reason"] == "not-approved"
    monkeypatch.setenv("ATLAS_UTILITY_DEBTS_APPROVED", "true")
    assert water_arrears.metadata()["available"] is True


# Place panel


@pytest.mark.parametrize(
    ("address", "status", "reason", "amount"),
    [
        ("Testupes iela 14, Rīga, LV-1004", "listed", None, 111.11),
        (
            "Testupes iela 14 - 3, Rīga, LV-1004",
            "listed",
            None,
            111.11,
        ),  # an apartment resolves to its building
        ("Rīga, Kārļa Valdemāriņa iela 77", "listed", None, 444.44),
        ("Testupes iela 3, Rīga, LV-1004", "not-listed", None, None),
        ("Izdomu iela 3, Rīga, LV-1016", "not-attributable", "ambiguous", None),
        ("Testa iela 999, Rīga, LV-1001", "not-attributable", "unmatched", None),
        (
            "Testupes iela 14, Kandava, Tukuma nov., LV-3120",
            "not-attributable",
            "outside-riga",
            None,
        ),
        ("Rīga, Testa iela 3, 3A", "not-attributable", "unrecognised-address", None),
    ],
)
def test_place_lookup_outcomes(env, address, status, reason, amount):
    assert _import(env) == 0
    result = water_arrears.lookup(address)
    assert result["status"] == status and result.get("reason") == reason
    assert (
        result["asOf"] == "2026-12-01" and result["sourceUrl"] == URL and result["fixture"] is False
    )
    assert [record["amount"] for record in result["records"]] == ([amount] if amount else [])


def test_place_lookup_marks_vzd_key_ambiguity(env):
    assert (
        _import(
            env,
            rows=(
                ("Testa iela 5, Rīga, LV-1001", "10.00"),
                ("Testupes iela 14, Rīga, LV-1004", "1.00"),
            ),
        )
        == 0
    )
    # The exact address is listed; the other address sharing its key cannot be attributed.
    assert water_arrears.lookup("Testa iela 5, Rīga, LV-1001")["status"] == "listed"
    assert water_arrears.lookup("Testa iela 5, Rīga, LV-1002")["reason"] == "ambiguous"


def test_utility_response_carries_the_historical_report_separately(env, monkeypatch):
    _publish_fixture(env)
    monkeypatch.setenv("ATLAS_ALLOW_FIXTURE_LAYERS", "true")
    monkeypatch.setattr(utilities, "_tariffs", lambda: {"records": [], "source": {"name": "SPRK"}})
    monkeypatch.setattr(
        utilities, "_debts", lambda provider: {"snapshots": [], "source": {"name": provider}}
    )
    body = (
        _client()
        .get("/api/v1/map/utilities", params={"address": "Testupes iela 14, Rīga, LV-1004"})
        .json()
    )
    assert body["debts"] == []  # live debts are untouched
    assert utilities.DEBT_PROVIDERS == ("rs",)
    history = body["historicalWaterArrears"]
    assert history["status"] == "listed" and history["fixture"] is True
    debt, repayment = history["records"]
    assert (debt["kind"], debt["amount"], debt["scope"]) == (
        "reported-debt",
        111.11,
        "building-total",
    )
    assert (repayment["kind"], repayment["amount"], repayment["repaymentDelayed"]) == (
        "repayment-agreement",
        99.99,
        True,
    )
    assert (
        _client()
        .get("/api/v1/map/utilities", params={"address": "Testupes iela 3, Rīga, LV-1004"})
        .json()["historicalWaterArrears"]["status"]
        == "not-listed"
    )


def test_no_loaded_report_leaves_the_place_panel_field_empty(env, monkeypatch):
    monkeypatch.setattr(utilities, "_tariffs", lambda: {"records": [], "source": {"name": "SPRK"}})
    monkeypatch.setattr(
        utilities, "_debts", lambda provider: {"snapshots": [], "source": {"name": provider}}
    )
    assert (
        utilities.utilities_for_address("Testupes iela 14, Rīga, LV-1004")["historicalWaterArrears"]
        is None
    )
