import copy
import io
import os
from datetime import UTC, date, datetime
from decimal import Decimal

import psycopg
import pytest
from fastapi.testclient import TestClient

from atlas.api import app
from atlas.companies import discovery_signals
from atlas.core.db import psycopg_url
from atlas.jobs import nva_vacancies, vacancies
from atlas.jobs.vacancies import VacancySnapshotError, publish, validate_snapshot

NOW = datetime(2026, 10, 10, 6, tzinfo=UTC)
client = TestClient(app)


def csv_bytes(rows):
    out = io.StringIO()
    out.write(",".join(f'"{h}"' for h in nva_vacancies.COLUMNS) + "\n")
    for row in rows:
        out.write(
            ",".join(
                '"' + str(row.get(h, "")).replace('"', '""') + '"' for h in nva_vacancies.COLUMNS
            )
            + "\n"
        )
    return ("﻿" + out.getvalue()).encode()


def row(number="261003-2", company="40003900011", **values):
    return {
        'Vakances_Nr': number, 'Aktualizacijas_datums': '2026-10-06', 'Iestades_registracijas_numurs': company,
        'Vakances_nosaukums': 'PASTNIEKS', 'Vakances_kategorija': 'Transports / Loģistika', 'Alga_no': '820.000',
        'Alga_lidz': '990.000', 'Slodzes_tips': 'Viena vesela slodze', 'Darba_laika_veids': 'Summētais darba laiks',
        'Darba_stundas_nedela': '', 'Pieteiksanas_termins': '2026-10-16', 'Vieta': 'Slokparauga iela 146, Rīga',
        'Vakances_paplasinats_apraksts': 'https://cvvp.nva.gov.lv/#/pub/vakances/465194311', **values,
    }  # fmt: skip


def test_parse_keeps_the_published_fields_and_derives_only_marked_ones():
    records, diagnostics = nva_vacancies.parse(csv_bytes([row()]))
    (record,) = records
    assert record["id"] == "nva:vacancies:261003-2" and record["company_number"] == "40003900011"
    assert (record["salary_from"], record["salary_to"], record["salary_unit"]) == (
        820,
        990,
        "month",
    )
    assert (
        record["category"] == "Transports / Loģistika"
        and record["workload"] == "Viena vesela slodze"
    )
    assert record["valid_until"] == date(2026, 10, 16) and record["updated_on"] == date(2026, 10, 6)
    assert record["posted_on"] == date(2026, 10, 3)  # from the number's yymmdd prefix
    assert record["url"].startswith("https://cvvp.nva.gov.lv/") and record["hours_per_week"] is None
    assert diagnostics == {"rows": 1, "not_legal_entity": 0, "no_posting_link": 0}


def test_hourly_rates_and_unstated_pay_are_told_apart():
    records, _ = nva_vacancies.parse(csv_bytes([
        row('261003-3', Alga_no='4.760', Alga_lidz='5.250', Darba_stundas_nedela='40'),
        row('261003-4', Alga_no='0.000', Alga_lidz='0.000'),
        row('261003-5', Alga_no='', Alga_lidz='2100'),
    ]))  # fmt: skip
    assert [(r["salary_from"], r["salary_unit"]) for r in records] == [
        (Decimal("4.76"), "hour"),
        (None, None),
        (None, "month"),
    ]
    assert records[0]["hours_per_week"] == 40


def test_rows_without_a_legal_entity_number_are_not_stored():
    records, diagnostics = nva_vacancies.parse(csv_bytes([
        row('261003-6', company='2919902697'),  # ten digits
        row('261003-7', company='29019012345'),  # personal-code shape
        row('261003-8', company='90000027165'),
    ]))  # fmt: skip
    assert [r["company_number"] for r in records] == ["90000027165"]
    assert diagnostics["not_legal_entity"] == 2


def test_parse_rejects_schema_changes_duplicates_and_bad_values():
    with pytest.raises(ValueError, match="schema changed"):
        nva_vacancies.parse(csv_bytes([row()]).replace(b"Pieteiksanas_termins", b"Termins"))
    with pytest.raises(ValueError, match="duplicate"):
        nva_vacancies.parse(csv_bytes([row(), row()]))
    with pytest.raises(ValueError, match="Alga_no"):
        nva_vacancies.parse(csv_bytes([row(Alga_no="abc")]))
    with pytest.raises(ValueError, match="Pieteiksanas_termins"):
        nva_vacancies.parse(csv_bytes([row(Pieteiksanas_termins="16.10.2026")]))
    with pytest.raises(ValueError, match="Empty"):
        nva_vacancies.parse(csv_bytes([]))
    # A posting link outside NVA's portal is dropped, not followed.
    records, diagnostics = nva_vacancies.parse(
        csv_bytes([row(Vakances_paplasinats_apraksts="http://x.example/a")])
    )
    assert records[0]["url"] is None and diagnostics["no_posting_link"] == 1


def snapshot(numbers, company="40003900011"):
    records, _ = nva_vacancies.parse(csv_bytes([row(n, company=company) for n in numbers]))
    source = {
        'source_key': nva_vacancies.SOURCE_KEY, 'register': 'nva', 'family': 'vacancies', 'kind': 'list',
        'title': 'Vakances', 'publisher': 'NVA', 'dataset_url': 'https://data.gov.lv/dati/dataset/vakances',
        'package_name': 'vakances', 'resource_id': 'r', 'resource_url': 'https://data.gov.lv/x.csv',
        'licence_id': 'CC0-1.0', 'source_modified_at': NOW, 'metadata_modified_at': NOW, 'acquired_at': NOW,
        'sha256': '0' * 64, 'byte_size': 1, 'row_count': len(records), 'labels': nva_vacancies.LABELS,
    }  # fmt: skip
    return {"sources": [source], "vacancies": records}


def test_validation_rejects_partial_misplaced_or_inconsistent_snapshots():
    good = snapshot(["261003-2", "261003-3"])
    assert validate_snapshot(good) == 2
    for change in (
        lambda s: s["vacancies"][0].update(id="nva:vacancies:other"),
        lambda s: s["vacancies"].append(copy.deepcopy(s["vacancies"][0])),
        lambda s: s["sources"][0].update(row_count=5),
        lambda s: s["sources"][0].update(source_key="vid:min_wage"),
        lambda s: s["vacancies"].clear(),
    ):
        bad = copy.deepcopy(good)
        change(bad)
        with pytest.raises(VacancySnapshotError):
            validate_snapshot(bad)


@pytest.mark.skipif(not os.environ.get("ATLAS_INTEGRATION"), reason="Requires local PostgreSQL")
def test_publication_keeps_history_closes_missing_vacancies_and_refuses_drops():
    # Session temp tables only; the connection is rolled back and closed.
    with psycopg.connect(psycopg_url()) as conn:
        first = publish(
            conn, snapshot(["261003-2", "261003-3", "261003-4", "261003-5"]), schema="pg_temp"
        )
        assert (first["open_vacancies"], first["employers"], first["closed_since_previous"]) == (
            4,
            1,
            0,
        )
        conn.execute(
            "UPDATE pg_temp.vacancies SET first_seen_on='2026-09-01' WHERE record_number='261003-2'"
        )
        second = publish(conn, snapshot(["261003-2", "261003-3", "261003-6"]), schema="pg_temp")
        assert second["closed_since_previous"] == 2
        states = dict(
            conn.execute("SELECT record_number, in_latest FROM pg_temp.vacancies").fetchall()
        )
        assert states == {
            "261003-2": True,
            "261003-3": True,
            "261003-4": False,
            "261003-5": False,
            "261003-6": True,
        }
        kept = conn.execute(
            "SELECT first_seen_on, closed_on FROM pg_temp.vacancies WHERE record_number IN ('261003-2','261003-4') "
            "ORDER BY record_number"
        ).fetchall()
        assert (
            kept[0][0] == date(2026, 9, 1) and kept[0][1] is None
        )  # first sighting survives the update
        assert kept[1][1] is not None
        # A vacancy that returns is open again.
        publish(conn, snapshot(["261003-2", "261003-4"]), schema="pg_temp")
        assert conn.execute(
            "SELECT in_latest, closed_on FROM pg_temp.vacancies WHERE record_number='261003-4'"
        ).fetchone() == (True, None)
        publish(
            conn,
            snapshot(["261003-2", "261003-3", "261003-4", "261003-5", "261003-6"]),
            schema="pg_temp",
        )
        with pytest.raises(VacancySnapshotError, match="previously published"):
            publish(conn, snapshot(["261003-9", "261003-8"]), schema="pg_temp")
        assert conn.execute("SELECT count(*) FROM pg_temp.vacancy_snapshots").fetchone()[0] == 4
        counts = conn.execute(
            "SELECT snapshot_id, open_count FROM pg_temp.vacancy_company_counts ORDER BY 1"
        ).fetchall()
        assert [c[1] for c in counts] == [4, 3, 2, 5]
        conn.rollback()


def test_discovery_flag_is_an_exact_number_predicate_on_open_vacancies():
    predicate, table = discovery_signals.register_flag_predicate("open_vacancies")
    assert table == "csp_vacancies" and "v.company_number=c.registration_number" in predicate
    assert "in_latest" in predicate and "valid_until" in predicate
    assert "FROM vacancies v" in predicate and "FROM csp_vacancies v" in predicate


def test_item_view_is_plain_json_with_stable_ids_and_source():
    record = snapshot(["261003-2"])["vacancies"][0]
    item = vacancies.item_view(
        {**record, "first_seen_on": date(2026, 10, 10), "source": record["source_key"]}
    )
    assert item["id"] == "nva:vacancies:261003-2" and item["record_number"] == "261003-2"
    assert (
        item["salary_from"] == 820.0
        and item["posted_on"] == "2026-10-03"
        and item["source"] == "nva:vacancies"
    )
    assert "company_number" not in vacancies._ITEM_COLUMNS


def test_vacancies_endpoint_validates_and_reports_unimported(monkeypatch):
    assert client.get("/api/v1/companies/123/vacancies").status_code == 422

    class Conn:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

        def execute(self, *_args, **_kwargs):
            return type(
                "R", (), {"scalar": lambda self: False, "one": lambda self: (False, False)}
            )()

    monkeypatch.setattr(
        vacancies, "engine", lambda: type("E", (), {"connect": lambda self: Conn()})()
    )
    body = client.get("/api/v1/companies/40003900011/vacancies").json()
    assert (
        body["available"] is False
        and body["items"] == []
        and body["history"] == []
        and body["notes"]
    )
