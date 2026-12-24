import copy
import csv
import io
import json
import os
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from atlas.api import app
from atlas.registers import licences, ptac_licences
from atlas.registers.licences import (
    LicenceSnapshotError,
    publish_register,
    validate_snapshot,
)
from atlas.registers.ptac_licences import (
    FEEDS,
    columns,
    fetch_snapshot,
    holder_identifier,
    parse_feed,
)

NOW = datetime(2026, 10, 9, 12, tzinfo=UTC)
client = TestClient(app)


def feed_csv(feed, rows, drop=()):
    extra = ["Komersanta e-pasts", "Komersanta tālrunis"]
    header = [c for c in dict.fromkeys([*columns(feed), *extra]) if c not in drop]
    out = io.StringIO()
    writer = csv.DictWriter(out, header)
    writer.writeheader()
    for row in rows:
        writer.writerow({k: v for k, v in row.items() if k in header})
    return ("﻿" + out.getvalue()).encode()


def row(feed, **values):
    config = FEEDS[feed]
    base = {
        "Komersanta nosaukums": 'SIA "Paraugfirma"',
        "Komersanta reģistrācijas numurs": "40000000001",
        "Komersanta juridiskā adrese": "Piemēru iela 1, Rīga, LV-1010",
        "Komersanta e-pasts": "info@example.lv",
        "Komersanta tālrunis": "20000000",
        config["record_number"]: "NK-2020-1",
        config["status"]: next(iter(config["statuses"])),
        config["dates"]["granted_on"]: "2020-01-02",
    }
    if config["premises_address"]:
        base[config["premises_address"]] = "Skolparauga iela 2, Cēsis, LV-4101"
    base.update(values)
    return base


def test_records_keep_source_ids_labels_dates_and_holder_versus_premises():
    body = feed_csv('debt_recovery', [
        row('debt_recovery', **{
            'Licences reģistrācijas numurs': 'PA-2018-001', 'Licences statuss': 'Anulēta',
            'Licences beigu datums': '2021-01-22', 'Licences anulēšanas datums': '2025-03-12',
            'Pārlicencēšanas reģistrācijas numurs': 'PA-2024-1', 'Spēkā no': '2024-01-23',
        }),
        row('debt_recovery', **{'Licences reģistrācijas numurs': 'PA-2019-012', 'Licences statuss': 'Neaktīva'}),
    ])  # fmt: skip
    records, diagnostics = parse_feed("debt_recovery", body)
    first, second = records
    assert first["id"] == "ptac:debt_recovery:PA-2018-001" and first["source_row"] == 2
    assert first["status"] == "cancelled" and first["status_label"] == "Anulēta"
    assert str(first["valid_until"]) == "2021-01-22" and str(first["cancelled_on"]) == "2025-03-12"
    assert first["suspended_on"] is None and first["kind"] == "licence"
    assert first["holder_address"] == "Piemēru iela 1, Rīga, LV-1010"
    assert first["premises_address"] == "Skolparauga iela 2, Cēsis, LV-4101"
    assert first["holder_country"] == "LV" and first["holder_identifier"] == "40000000001"
    assert first["details"] == [
        {"label": "Pārlicencēšanas reģistrācijas numurs", "value": "PA-2024-1", "type": "text"},
        {"label": "Pārlicencēšana spēkā no", "value": "2024-01-23", "type": "date"},
    ]
    # "Neaktīva" (expired) is not collapsed into cancellation.
    assert second["status"] == "inactive"
    # Contact details are never imported.
    assert "info@example.lv" not in json.dumps(records, default=str)
    assert "Komersanta e-pasts" in diagnostics["columns_not_imported"]


def test_registration_register_and_published_record_numbers_kept_exactly():
    body = feed_csv('mortgage_credit_intermediaries', [
        row('mortgage_credit_intermediaries', **{
            'Reģistrācijas numurs': 'Pārpublikācija-3', 'Licences statuss': 'Izslēgts no reģistra',
            'Izslēgšanas no reģistra datums': '2021-08-30', 'Kredītstarpniecības veids': 'Piesaistītais kredīta starpnieks',
        }),
    ])  # fmt: skip
    (record,), _ = parse_feed("mortgage_credit_intermediaries", body)
    assert record["kind"] == "registration" and record["status"] == "removed"
    assert (
        record["record_number"] == "Pārpublikācija-3" and str(record["removed_on"]) == "2021-08-30"
    )
    body = feed_csv(
        "consumer_credit", [row("consumer_credit", **{"Reģistrācijas numurs": "NK-2016–029"})]
    )
    assert parse_feed("consumer_credit", body)[0][0]["record_number"] == "NK-2016–029"


@pytest.mark.parametrize(
    "value,expected",
    [
        ("40003900036", ("40003900036", "LV", False)),
        ("90000068854", ("90000068854", "LV", False)),
        ("11483929", ("11483929", None, False)),  # Estonian number: no guessed country
        ("0436.941.250", ("0436.941.250", None, False)),
        ("-", (None, None, False)),
        ("", (None, None, False)),
        ("010190-12345", (None, None, True)),
        ("01019012345", (None, None, True)),
        ("32123456789", (None, None, True)),
    ],
)
def test_holder_identifiers_are_country_qualified_only_by_format(value, expected):
    assert holder_identifier(value) == expected


def test_holder_without_number_keeps_name_but_no_address():
    body = feed_csv('tourism', [
        row('tourism', **{'Komersanta reģistrācijas numurs': '-', 'Komersanta nosaukums': 'Testa Persona',
                          'Reģistrācijas numurs': 'T-2024-3'}),
        row('tourism', **{'Reģistrācijas numurs': 'T-2024-4', 'Darbības veids': 'Tūrisma aģents , Tūrisma operators',
                          'Nodrošinājuma apjoms (kopsumma EUR)': '0.0'}),
    ])  # fmt: skip
    (person, company), diagnostics = parse_feed("tourism", body)
    assert person["holder_name"] == "Testa Persona" and person["holder_identifier"] is None
    assert person["holder_address"] is None and person["holder_country"] is None
    assert diagnostics["without_identifier"] == 1
    assert company["scope"] == "Tūrisma aģents, Tūrisma operators"
    # A published zero amount is a value, not a missing one.
    assert {"label": "Nodrošinājuma apjoms", "value": 0.0, "type": "eur"} in company["details"]


def test_revoked_tourism_licence_uses_the_december_2026_wording():
    revoked = {"Licences statuss": "Atcelta", "Licences atcelšanas datums": "2026-12-15"}
    (licence,), _ = parse_feed("tourism", feed_csv("tourism", [row("tourism", **revoked)]))
    assert (licence["status"], licence["status_label"]) == ("cancelled", "Atcelta")
    assert str(licence["cancelled_on"]) == "2026-12-15"


@pytest.mark.parametrize(
    "feed,rows,drop",
    [
        ("consumer_credit", [], ()),
        ("consumer_credit", [row("consumer_credit")], ("Licences statuss",)),
        ("consumer_credit", [row("consumer_credit", **{"Licences statuss": "Pagaidu"})], ()),
        ("consumer_credit", [row("consumer_credit", **{"Licences spēkā no": "01.02.2020"})], ()),
        ("consumer_credit", [row("consumer_credit", **{"Reģistrācijas numurs": ""})], ()),
        ("consumer_credit", [row("consumer_credit", **{"Komersanta nosaukums": " "})], ()),
        ("tourism", [row("tourism", **{"Nodrošinājuma apjoms (kopsumma EUR)": "daudz"})], ()),
    ],
)
def test_malformed_feeds_fail_closed(feed, rows, drop):
    with pytest.raises(ValueError):
        parse_feed(feed, feed_csv(feed, rows, drop))


def catalogue(feed, licence="CC0-1.0", organization="ptac", resources=None):
    return {
        'success': True,
        'result': {
            'title': FEEDS[feed]['package'],
            'license_id': licence,
            'organization': {'name': organization},
            'metadata_modified': '2026-10-09T00:02:22',
            'resources': resources
            or [
                {'id': 'old', 'format': 'CSV', 'url': f'https://data.gov.lv/{feed}-old.csv',
                 'last_modified': '2026-10-01T00:00:00'},
                {'id': 'new', 'format': 'CSV', 'url': f'https://data.gov.lv/{feed}-09-10-2026.csv',
                 'last_modified': '2026-10-09T00:02:22'},
            ],
        },
    }  # fmt: skip


def reader(**overrides):
    calls = []

    def read(url, maximum):
        calls.append(url)
        if "package_show" in url:
            feed = next(f for f, c in FEEDS.items() if c["package"] in url)
            return json.dumps(catalogue(feed, **overrides.get(feed, {}))).encode()
        feed = next(f for f in FEEDS if f"/{f}-" in url)
        assert url.endswith("-09-10-2026.csv"), "the newest catalogue resource is used"
        number = {
            "debt_recovery": "PA-1",
            "tourism": "T-1",
            "mortgage_credit_intermediaries": "KS-1",
        }
        return feed_csv(
            feed, [row(feed, **{FEEDS[feed]["record_number"]: number.get(feed, "NK-1")})]
        )

    return read, calls


def test_snapshot_resolves_current_resources_and_archives_raw_files(tmp_path):
    read, calls = reader()
    snapshot = fetch_snapshot(read, NOW, tmp_path)
    assert [s["source_key"] for s in snapshot["sources"]] == [f"ptac:{f}" for f in FEEDS]
    assert all(
        s["resource_id"] == "new" and s["licence_id"] == "CC0-1.0" for s in snapshot["sources"]
    )
    assert all(len(s["sha256"]) == 64 and s["row_count"] == 1 for s in snapshot["sources"])
    assert snapshot["sources"][0]["source_modified_at"] == datetime(
        2026, 10, 9, 0, 2, 22, tzinfo=UTC
    )
    assert len(list(tmp_path.rglob("*.csv"))) == 4
    assert validate_snapshot("ptac", snapshot) == {f"ptac:{f}": 1 for f in FEEDS}
    assert len(calls) == 8


@pytest.mark.parametrize(
    "override",
    [
        {"licence": "CC-BY-4.0"},
        {"organization": "other"},
        {"resources": [{"format": "XLSX", "url": "x"}]},
    ],
)
def test_changed_catalogue_stops_before_any_file_download(tmp_path, override):
    read, calls = reader(tourism=override)
    with pytest.raises(ValueError):
        fetch_snapshot(read, NOW, tmp_path)
    assert not any(url.endswith(".csv") and "tourism" in url for url in calls)


def test_resource_host_is_allowlisted():
    with pytest.raises(ValueError, match="host"):
        ptac_licences.read_url("https://example.com/data.csv")


def sample_snapshot(tmp_path):
    return fetch_snapshot(reader()[0], NOW, tmp_path)


def test_partial_or_inconsistent_snapshots_are_refused(tmp_path):
    snapshot = sample_snapshot(tmp_path)
    partial = copy.deepcopy(snapshot)
    partial["sources"].pop()
    with pytest.raises(LicenceSnapshotError, match="every source"):
        validate_snapshot("ptac", partial)
    duplicate = copy.deepcopy(snapshot)
    duplicate["licences"].append(dict(duplicate["licences"][0]))
    with pytest.raises(LicenceSnapshotError):
        validate_snapshot("ptac", duplicate)
    outside = copy.deepcopy(snapshot)
    outside["licences"][0]["id"] = "vvd:permits:1"
    with pytest.raises(LicenceSnapshotError):
        validate_snapshot("ptac", outside)
    with pytest.raises(LicenceSnapshotError):
        validate_snapshot("vvd", snapshot)


class FakeResult:
    def __init__(self, value):
        self.value = value

    def scalar(self):
        return self.value


class FakeConnection:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, statement, params=None):
        assert "to_regclass" in str(statement), "only the availability check runs"
        return FakeResult(False)


def test_endpoint_reports_unavailable_when_tables_do_not_exist(monkeypatch):
    monkeypatch.setattr(
        licences, "engine", lambda: type("E", (), {"connect": lambda self: FakeConnection()})()
    )
    body = client.get("/api/v1/companies/40003900036/licences").json()
    assert body["available"] is False and body["items"] == [] and body["total"] == 0
    assert body["notes"]
    assert licences.licence_count(FakeConnection(), "40003900036") is None


def test_endpoint_validates_number_and_respects_publication_gate(monkeypatch):
    assert client.get("/api/v1/companies/4000390003/licences").status_code == 422
    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "true")
    monkeypatch.delenv("ATLAS_PUBLIC_LAUNCH_APPROVED", raising=False)
    assert client.get("/api/v1/companies/40003900036/licences").status_code == 503


# Writes tables: runs only against an explicitly named throwaway database.
THROWAWAY = os.environ.get("ATLAS_LICENCE_TEST_DATABASE_URL")


@pytest.mark.skipif(
    not THROWAWAY, reason="Set ATLAS_LICENCE_TEST_DATABASE_URL to a throwaway PostgreSQL"
)
def test_publication_is_atomic_preserves_previous_snapshot_and_logs_history(tmp_path):
    import psycopg

    snapshot = sample_snapshot(tmp_path)
    with psycopg.connect(THROWAWAY) as conn:
        conn.execute("DROP SCHEMA IF EXISTS licence_test CASCADE")
        conn.execute("CREATE SCHEMA licence_test")
        conn.commit()
        try:
            first = publish_register(conn, "ptac", snapshot, schema="licence_test")
            assert first["rows"] == {f"ptac:{f}": 1 for f in FEEDS}
            bigger = copy.deepcopy(snapshot)
            for index in range(2, 6):
                record = dict(
                    bigger["licences"][-1], id=f"ptac:tourism:T-{index}", record_number=f"T-{index}"
                )
                bigger["licences"].append(record)
            bigger["sources"][-1]["row_count"] = 5
            publish_register(conn, "ptac", bigger, schema="licence_test")
            # A refresh losing over half of a source keeps the previous rows.
            with pytest.raises(LicenceSnapshotError, match="previously published"):
                publish_register(conn, "ptac", snapshot, schema="licence_test")
            count = conn.execute(
                "SELECT count(*) FROM licence_test.licences WHERE family='tourism'"
            ).fetchone()
            assert count == (5,)
            # An invalid record refuses the whole refresh.
            broken = copy.deepcopy(bigger)
            broken["licences"][0]["kind"] = "permit"
            with pytest.raises(LicenceSnapshotError):
                publish_register(conn, "ptac", broken, schema="licence_test")
            assert conn.execute("SELECT count(*) FROM licence_test.licences").fetchone() == (8,)
            publish_register(conn, "ptac", snapshot, schema="licence_test", allow_drop=True)
            assert conn.execute("SELECT count(*) FROM licence_test.licences").fetchone() == (4,)
            history = conn.execute(
                "SELECT count(*), count(DISTINCT published_at) FROM licence_test.licence_source_snapshots"
            ).fetchone()
            assert history == (12, 3)
        finally:
            conn.rollback()
            conn.execute("DROP SCHEMA licence_test CASCADE")
            conn.commit()
