"""De minimis (state aid) import: parsing, natural-person exclusion, provenance, read side and chronology."""

import csv
import io
import json
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from atlas import api
from atlas.companies import chronology
from atlas.funding import deminimis
from atlas.funding import import_deminimis as importer

client = TestClient(api.app)
ALTUM = 'AS "Attīstības finanšu institūcija Altum"'
LIAA = "Latvijas Investīciju un attīstības aģentūra"


def export(*rows):
    out = io.StringIO()
    writer = csv.writer(out, quoting=csv.QUOTE_ALL)
    writer.writerow(deminimis.HEADER)
    writer.writerows(rows)
    return out.getvalue().encode("utf-8-sig")


def line(number="40000000001", on="2026-03-01", institution=ALTUM, programme="Aizdevumu garantijas",
         amount="1200.5", instrument="03 Galvojums/garantija", project="Garantija",
         regulation="2023/2831 Vispārējā tautsaimniecība (2023/2831)", name="X SIA"):  # fmt: skip
    return [on, number, name, project, institution, programme, amount, regulation, instrument]


def test_only_legal_entity_numbers_are_kept_and_personal_codes_never_reach_a_record():
    body = export(
        line("150590-10000", name="JĀNIS PARAUDZIŅŠ"),  # old personal code
        line("32134512345", name="PERSONA"),  # new-format personal code
        line("T12345-67890", name="CITIZEN"),
        line("15059010000"),  # personal code written without the dash
        line(""),
        line("40000000001"),
        line("50000000002"),
        line("90000000003"),
    )
    records, counters = deminimis.parse(body)
    assert [r["company_number"] for r in records] == ["40000000001", "50000000002", "90000000003"]
    assert counters["dropped_natural_or_unknown_identifier"] == 5 and counters["rows"] == 8
    # Names and codes of dropped rows appear nowhere in what is kept.
    assert "GEISTERS" not in json.dumps(records, default=str) and "111297" not in json.dumps(
        records, default=str
    )
    assert all("name" not in r and "person_title" not in r for r in records)


def test_labels_are_latvian_without_list_codes_and_the_listing_window_is_three_fiscal_years():
    (record,), _ = deminimis.parse(
        export(line(instrument="01 Tiešais maksājums (grants)", programme="  Programma \n  A "))
    )
    assert record["instrument"] == "Tiešais maksājums (dotācija)"
    assert (record["regulation_code"], record["regulation"]) == (
        "2023/2831",
        "Vispārējā tautsaimniecība",
    )
    assert record["programme"] == "Programma A"
    assert record["amount"] == Decimal("1200.50") and record["assigned_on"] == date(2026, 3, 1)
    assert record["listed_until"] == date(2028, 12, 31)
    assert deminimis.instrument_label("15 Citi") == "Citi"
    assert deminimis.regulation("Cits teksts") == (None, "Cits teksts")
    assert deminimis.short_name(ALTUM) == "ALTUM" and deminimis.short_name(LIAA) == "LIAA"
    assert deminimis.short_name("Cēsu novada pašvaldība") is None


def test_record_ids_are_stable_unique_and_independent_of_row_order_and_recipient_name():
    first, _ = deminimis.parse(
        export(line(), line(), line(amount="5"), line(name="OTHER NAME SIA"))
    )
    again, _ = deminimis.parse(export(line(amount="5"), line(), line(), line()))
    ids = [r["id"] for r in first]
    assert len(set(ids)) == 4 and all(i.startswith("fm:deminimis:") for i in ids)
    assert sorted(ids) == sorted(r["id"] for r in again)
    assert sum(1 for i in ids if i.endswith(("-2", "-3"))) == 2


def test_unexpected_headers_and_mostly_unreadable_exports_fail_closed():
    with pytest.raises(ValueError, match="header"):
        deminimis.parse(b'"a","b"\n"1","2"\n')
    with pytest.raises(ValueError, match="unreadable"):
        deminimis.parse(export(*[line(on="not a date") for _ in range(20)]))
    records, counters = deminimis.parse(export(*[line() for _ in range(300)], line(amount="abc")))
    assert len(records) == 300 and counters["unreadable"] == 1


def test_only_registered_companies_are_linked_and_sole_traders_are_flagged():
    records, _ = deminimis.parse(
        export(line("40000000001"), line("40000000002"), line("40000000009"))
    )
    kept, counters = deminimis.link(records, {"40000000001": "SIA", "40000000002": "IK"})
    assert [(r["company_number"], r["sole_trader"]) for r in kept] == [
        ("40000000001", False),
        ("40000000002", True),
    ]
    assert counters == {"dropped_not_in_register": 1, "kept": 2}
    assert deminimis.link(records, {"40000000001": "IND"})[0][0]["sole_trader"] is True


def catalogue(**changes):
    result = {
        "name": importer.PACKAGE, "license_id": "CC0-1.0",
        "organization": {"name": importer.ORGANISATION, "title": "Finanšu ministrija"},
        "resources": [
            {"format": "HTML", "url": "https://deminimis.fm.gov.lv/public/mekletajs"},
            {"format": "CSV", "url": "https://deminimis.fm.gov.lv/public/mekletajs/export_csv"},
        ],
    }  # fmt: skip
    return json.dumps({"result": {**result, **changes}}).encode()


def test_publisher_licence_dataset_and_export_url_are_verified_on_every_run():
    publisher, licence, url = importer.catalogue_entry(catalogue())
    assert (publisher, licence) == ("Finanšu ministrija", "CC0-1.0")
    assert url == "https://deminimis.fm.gov.lv/public/mekletajs/export_csv"
    for changes in (
        {"license_id": "CC-BY-4.0"},
        {"organization": {"name": "cita-organizacija", "title": "Cita"}},
        {"name": "cits-datu-kopums"},
        {
            "resources": [
                {
                    "format": "XLSX",
                    "url": "https://deminimis.fm.gov.lv/public/mekletajs/export_xlsx",
                }
            ]
        },
    ):
        with pytest.raises(ValueError):
            importer.catalogue_entry(catalogue(**changes))


def test_download_hosts_are_allow_listed(monkeypatch):
    for url in (
        "http://deminimis.fm.gov.lv/x",
        "https://evil.example/x",
        "https://user@deminimis.fm.gov.lv/x",
        "https://deminimis.fm.gov.lv:8443/x",
    ):
        with pytest.raises(ValueError, match="Unexpected"):
            importer.fetch(url)


def test_collect_logs_provenance_archives_the_raw_file_and_keeps_stable_ids(tmp_path):
    body = export(line("40000000001"), line("40000000001", on="2025-05-05", institution=LIAA, amount="10"),
                  line("150590-10000"), line("40000000002"))  # fmt: skip
    modified = datetime(2026, 10, 10, 13, 20, tzinfo=UTC)

    def fetcher(url):
        return (catalogue(), None) if url == importer.CATALOGUE else (body, modified)

    snapshot = importer.collect(tmp_path, {"40000000001": "SIA"}, fetcher)
    source = snapshot["source"]
    assert source["licence_id"] == "CC0-1.0" and source["publisher"] == "Finanšu ministrija"
    assert (
        source["resource_url"].endswith("/export_csv") and source["source_modified_at"] == modified
    )
    assert (
        source["row_count"] == 2
        and len(source["sha256"]) == 64
        and source["byte_size"] == len(body)
    )
    assert (source["window_start"], source["latest_assigned_on"]) == (
        date(2025, 5, 5),
        date(2026, 3, 1),
    )
    assert source["counters"] == {"rows": 4, "dropped_natural_or_unknown_identifier": 1, "dropped_not_in_register": 1, "kept": 2}  # fmt: skip
    assert len(list(tmp_path.iterdir())) == 1
    again = importer.collect(tmp_path, {"40000000001": "SIA"}, fetcher)
    assert [r["id"] for r in again["awards"]] == [r["id"] for r in snapshot["awards"]]
    report = importer.summary(snapshot)
    assert (
        report["companies"] == 1 and report["institutions"] == 2 and report["amount_eur"] == 1210.5
    )
    with pytest.raises(ValueError, match="linked"):
        importer.collect(tmp_path, {}, fetcher)


class Recorder:
    """Connection that records SQL and answers the read-side statements from fixed rows."""

    def __init__(self, items=(), present=True):
        self.statements, self.items, self.present = [], list(items), present

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, statement, params=None):
        sql = str(statement)
        self.statements.append(sql)
        rows, scalar = [], self.present
        if "FROM deminimis_sources" in sql:
            rows = [{"source_key": "fm:deminimis", "title": "Piešķirtais de minimis atbalsts Latvijā",
                     "publisher": "Finanšu ministrija", "dataset_url": "https://data.gov.lv/dati/dataset/x",
                     "resource_url": "https://deminimis.fm.gov.lv/public/mekletajs/export_csv",
                     "licence_id": "CC0-1.0", "source_modified_at": datetime(2026, 10, 10, tzinfo=UTC),
                     "acquired_at": datetime(2026, 10, 10, tzinfo=UTC), "published_at": datetime(2026, 10, 10, tzinfo=UTC),
                     "row_count": 5, "window_start": date(2023, 1, 1), "latest_assigned_on": date(2026, 10, 10)}]  # fmt: skip
        elif "GROUP BY 1, 2" in sql:
            rows = [{"institution": ALTUM, "programme": "Aizdevumu garantijas", "records": 2, "amount": Decimal(1200),
                     "first": date(2025, 1, 2), "latest": date(2026, 3, 1)},
                    {"institution": ALTUM, "programme": None, "records": 1, "amount": Decimal(10),
                     "first": date(2024, 1, 2), "latest": date(2024, 1, 2)},
                    {"institution": LIAA, "programme": "ESF", "records": 1, "amount": Decimal(5000),
                     "first": date(2026, 1, 1), "latest": date(2026, 1, 1)}]  # fmt: skip
        elif "GROUP BY 1 ORDER BY 1" in sql:
            rows = [{"year": 2024, "records": 1, "amount": Decimal(10)}, {"year": 2026, "records": 3, "amount": Decimal(6200)}]  # fmt: skip
        elif "ORDER BY assigned_on DESC" in sql:
            rows = self.items
        elif "GROUP BY 1" in sql:
            rows = [{"company_number": "40000000001", "records": 4, "amount": Decimal(6210),
                     "latest": date(2026, 3, 1), "institutions": [ALTUM, "Cēsu novada pašvaldība"]}]  # fmt: skip
        elif "count(*)" in sql:
            scalar = 4

        class Result:
            def scalar(self_):
                return scalar

            def scalar_one(self_):
                return scalar

            def mappings(self_):
                return type(
                    "M", (list,), {"all": lambda s: list(s), "first": lambda s: s[0] if s else None}
                )(rows)

        return Result()


ITEM = {"id": "fm:deminimis:a", "assigned_on": date(2026, 3, 1), "listed_until": date(2028, 12, 31),
        "institution": ALTUM, "programme": "Aizdevumu garantijas", "project": "Garantija", "amount": Decimal(1200),
        "instrument": "Galvojums/garantija", "regulation_code": "2023/2831", "regulation": "Vispārējā tautsaimniecība"}  # fmt: skip


def use(monkeypatch, conn):
    monkeypatch.setattr(
        deminimis, "engine", lambda: type("E", (), {"connect": lambda self: conn})()
    )


def test_company_aid_is_clean_json_with_provider_programme_year_and_source(monkeypatch):
    use(monkeypatch, Recorder([ITEM]))
    body = client.get("/api/v1/companies/40000000001/state-aid").json()
    assert body["available"] and body["total"] == 4 and body["amount"] == 6210
    assert (body["first_assigned_on"], body["latest_assigned_on"]) == ("2024-01-02", "2026-03-01")
    liaa, altum = body["institutions"]  # largest first
    assert (altum["institution_short"], altum["records"], altum["amount"]) == ("ALTUM", 3, 1210)
    assert [p["programme"] for p in altum["programmes"]] == ["Aizdevumu garantijas", None]
    assert (liaa["institution_short"], liaa["programmes"][0]["programme"]) == ("LIAA", "ESF")
    item = body["items"][0]
    # The register publishes no removal date; a derived one was already contradicted by its exports.
    assert (
        item["id"] == "fm:deminimis:a" and item["listed_until"] is None and item["amount"] == 1200
    )
    assert not any("divos iepriekšējos" in note for note in body["notes"])
    assert item["currency"] == "EUR" and item["regulation_code"] == "2023/2831"
    assert body["source"]["licence_id"] == "CC0-1.0" and body["source"][
        "source_modified_at"
    ].startswith("2026-10-10")
    assert [y["year"] for y in body["years"]] == [2024, 2026] and body["notes"]
    # Clean JSON: no recipient name, no personal-code field anywhere.
    assert not {"person_title", "person_reg_nr", "name"} & set(json.dumps(body))


def test_company_only_mode_withholds_sole_traders_but_local_mode_does_not(monkeypatch):
    conn = Recorder()
    use(monkeypatch, conn)
    monkeypatch.delenv("ATLAS_PUBLIC_MODE", raising=False)
    deminimis.company_aid("40000000001")
    assert not any("NOT sole_trader" in s for s in conn.statements)
    conn.statements.clear()
    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "true")
    monkeypatch.setenv("ATLAS_PUBLIC_LAUNCH_APPROVED", "true")
    deminimis.company_aid("40000000001")
    queries = [s for s in conn.statements if "company_number=:reg" in s]
    assert len(queries) == 3 and all("NOT sole_trader" in s for s in queries)
    conn.statements.clear()
    assert deminimis.aid_count(conn, "40000000001") == 4
    assert "NOT sole_trader" in conn.statements[-1]
    conn.statements.clear()
    deminimis.company_rows(conn, "40000000001", 5, persons=True)
    assert not any("NOT sole_trader" in s for s in conn.statements)
    deminimis.company_rows(conn, "40000000001", 5, persons=False)
    assert "NOT sole_trader" in conn.statements[-1]
    conn.statements.clear()
    summaries, source = deminimis.batch_summary(conn, ["40000000001"])
    assert any("NOT sole_trader" in s for s in conn.statements)
    assert (
        summaries["40000000001"]["institutions"] == ["ALTUM", "Cēsu novada pašvaldība"]
        and source["key"] == "fm:deminimis"
    )


def test_endpoint_is_empty_without_tables_validates_the_number_and_respects_the_gate(monkeypatch):
    use(monkeypatch, Recorder(present=False))
    body = client.get("/api/v1/companies/40000000001/state-aid").json()
    assert (
        body["available"] is False and body["total"] == 0 and body["items"] == [] and body["notes"]
    )
    assert deminimis.aid_count(Recorder(present=False), "40000000001") is None
    assert deminimis.batch_summary(Recorder(present=False), ["40000000001"]) == ({}, None)
    assert client.get("/api/v1/companies/4000000001/state-aid").status_code == 422
    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "true")
    monkeypatch.delenv("ATLAS_PUBLIC_LAUNCH_APPROVED", raising=False)
    assert client.get("/api/v1/companies/40000000001/state-aid").status_code == 503


def test_chronology_dates_each_record_by_its_grant_with_provider_programme_and_amount():
    rows = [
        {**deminimis._item({**ITEM}), "assigned_on": "2026-03-01"},
        {**deminimis._item({**ITEM, "id": "fm:deminimis:b", "institution": "Cēsu novada pašvaldība",
                            "programme": None, "assigned_on": date(2025, 1, 5)})},
    ]  # fmt: skip
    first, second = chronology.aid_events(rows)
    assert (first["type"], first["category"], first["label"]) == (
        "state_aid",
        "support",
        "De minimis atbalsts",
    )
    assert (first["date"], first["date_label"], first["amount"], first["currency"]) == (
        "2026-03-01",
        "Piešķirts",
        1200,
        "EUR",
    )
    assert first["detail"] == "ALTUM · Aizdevumu garantijas" and first["source"] == {"table": "deminimis", "record_id": "fm:deminimis:a"}  # fmt: skip
    assert second["detail"] == "Cēsu novada pašvaldība" and first["id"] != second["id"]
    assert chronology.order([second, first])[0] is first


class Cursor:
    def __init__(self, log):
        self.log = log

    def copy(self, statement):
        log = self.log
        log.append(("copy", statement))
        return type("Copy", (), {"__enter__": lambda s: s, "__exit__": lambda s, *a: False,
                                 "write_row": lambda s, row: log.append(("row", row))})()  # fmt: skip


class Database:
    """psycopg stand-in: records statements, reports `previous` published awards and 7 stale register rows."""

    def __init__(self, previous):
        self.log, self.previous = [], previous

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def cursor(self):
        return Cursor(self.log)

    def execute(self, statement, params=None):
        self.log.append(("sql", str(statement)))
        previous = self.previous
        return type("R", (), {"fetchone": lambda s: (previous,), "rowcount": 7})()


def snapshot_for(count):
    records, _ = deminimis.parse(export(*[line(amount=str(i)) for i in range(count)]))
    kept, counters = deminimis.link(records, {"40000000001": "SIA"})
    dates = [r["assigned_on"] for r in kept]
    source = {"source_key": "fm:deminimis", "title": "t", "publisher": "Finanšu ministrija", "dataset_url": "d",
              "resource_url": "r", "licence_id": "CC0-1.0", "source_modified_at": None,
              "acquired_at": datetime(2026, 10, 10, tzinfo=UTC), "sha256": "0" * 64, "byte_size": 1,
              "row_count": len(kept), "window_start": min(dates), "latest_assigned_on": max(dates),
              "counters": dict(counters)}  # fmt: skip
    return {"source": source, "awards": kept}


def test_publish_replaces_awards_and_the_stale_register_copy_in_one_transaction_and_logs_the_snapshot(
    monkeypatch,
):
    db = Database(previous=10)
    monkeypatch.setattr(importer.psycopg, "connect", lambda url: db)
    result = importer.publish(snapshot_for(10))
    assert result == {"awards": 10, "replaced_previous": 10, "removed_stale_register_rows": 7}
    statements = [s for kind, s in db.log if kind == "sql"]
    assert "advisory" in statements[0]
    assert any("DELETE FROM source_records WHERE table_name='deminimis'" in s for s in statements)
    copies = [s for kind, s in db.log if kind == "copy"]
    assert [c.split("(")[0].strip() for c in copies] == [
        "COPY deminimis_sources", "COPY deminimis_snapshots", "COPY deminimis_awards"
    ]  # fmt: skip


def test_a_sharp_coverage_drop_keeps_the_last_good_copy_untouched(monkeypatch):
    db = Database(previous=1000)
    monkeypatch.setattr(importer.psycopg, "connect", lambda url: db)
    with pytest.raises(ValueError, match="coverage drop"):
        importer.publish(snapshot_for(10))
    assert not any("DELETE" in s for kind, s in db.log if kind == "sql")
    assert not any(kind == "copy" for kind, _ in db.log)
    db = Database(previous=1000)
    monkeypatch.setattr(importer.psycopg, "connect", lambda url: db)
    assert importer.publish(snapshot_for(10), allow_coverage_drop=True)["awards"] == 10
