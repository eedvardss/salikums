import copy
import io
import json
import os
from datetime import UTC, date, datetime
from decimal import Decimal

import psycopg
import pytest
from fastapi.testclient import TestClient

from atlas.api import app
from atlas.companies import (
    chronology,
    discovery_signals,
    register_facts,
    ur_interest_representatives,
)
from atlas.companies.register_facts import (
    FactSnapshotError,
    publish_register,
    validate_snapshot,
)
from atlas.core import open_data
from atlas.core.db import psycopg_url
from atlas.procurement import iub_complaints
from atlas.registers import ptac_records, vid_registers

NOW = datetime(2026, 10, 9, 12, tzinfo=UTC)
client = TestClient(app)


def csv_bytes(header, rows, delimiter=","):
    out = io.StringIO()
    out.write(delimiter.join(f'"{h}"' for h in header) + "\n")
    for row in rows:
        out.write(
            delimiter.join('"' + str(row.get(h, "")).replace('"', '""') + '"' for h in header)
            + "\n"
        )
    return ("﻿" + out.getvalue()).encode()


# --- VID ----------------------------------------------------------------------

MIN_WAGE_HEADER = vid_registers.MIN_WAGE["columns"]


def min_wage_row(code, name="Paraugfirma SIA", year="", start=" 01.07.2026 ", end=" 31.07.2026 "):
    return dict(zip(MIN_WAGE_HEADER, (code, year, name, start, end), strict=True))


def test_min_wage_keeps_only_legal_entities_and_their_period():
    body = csv_bytes(MIN_WAGE_HEADER, [
        min_wage_row("'40103900023'"),
        # A natural-person employer: birth year and half a personal code.
        min_wage_row("'12345'", 'Paraudziņš Jānis', '1970'),
        min_wage_row("''", 'NEZINĀMS'),
        min_wage_row("'50103900001'", start=' 01.04.2025 ', end=' 30.04.2025 '),
    ])  # fmt: skip
    facts, diagnostics = vid_registers.parse_min_wage(body)
    assert [f["company_number"] for f in facts] == ["40103900023", "50103900001"]
    assert facts[0]["id"] == "vid:min_wage:40103900023:2026-07-01"
    assert facts[0]["start_on"] == date(2026, 7, 1) and facts[0]["end_on"] == date(2026, 7, 31)
    assert diagnostics["not_legal_entity"] == 2
    assert "Paraudziņš" not in json.dumps(facts, default=str)


def test_min_wage_rejects_a_changed_schema_or_bad_dates():
    with pytest.raises(ValueError, match="schema changed"):
        vid_registers.parse_min_wage(csv_bytes(MIN_WAGE_HEADER[:-1], []))
    with pytest.raises(ValueError, match="Invalid VID date"):
        vid_registers.parse_min_wage(
            csv_bytes(MIN_WAGE_HEADER, [min_wage_row("'40103900023'", start="2026-07-01")])
        )


SLO_HEADER = vid_registers.PUBLIC_BENEFIT["columns"]


def slo_row(
    decision,
    number,
    decided,
    effective,
    status="Spēkā esošs           ",
    area="",
    area_since="  ",
    **extra,
):
    values = (
        '"Fonds"', '40008900003', 'Nodibinājums', status, ' 19.07.2007 ', extra.get('until', '  '), decided,
        number, decision, effective, area, area_since,
    )  # fmt: skip
    return dict(zip(SLO_HEADER, values, strict=True))


def test_public_benefit_is_one_record_per_organisation_with_decisions_and_areas():
    body = csv_bytes(SLO_HEADER, [
        slo_row('Piešķirt SLO statusu', '82', ' 12.07.2007 ', ' 19.07.2007 ', area='Labdarība', area_since=' 19.07.2007 '),
        slo_row('Piešķirt SLO statusu', '82', ' 12.07.2007 ', ' 19.07.2007 ', area='Sporta atbalstīšana',
                area_since=' 25.02.2025 '),
        slo_row('Piešķirt papildu jomu', '9', ' 20.02.2025 ', ' 25.02.2025 '),
    ])  # fmt: skip
    (fact,), _ = vid_registers.parse_public_benefit(body)
    assert fact["id"] == "vid:public_benefit:40008900003" and fact["status"] == "active"
    assert (
        fact["status_label"] == "Spēkā esošs"
        and fact["start_on"] == date(2007, 7, 19)
        and fact["end_on"] is None
    )
    assert [d["decision"] for d in fact["details"]["decisions"]] == [
        "Piešķirt SLO statusu",
        "Piešķirt papildu jomu",
    ]
    assert fact["details"]["areas"] == [
        {"name": "Labdarība", "since": "2007-07-19"},
        {"name": "Sporta atbalstīšana", "since": "2025-02-25"},
    ]
    with pytest.raises(ValueError, match="review required"):
        vid_registers.parse_public_benefit(
            csv_bytes(SLO_HEADER, [slo_row("X", "1", "  ", "  ", status="Jauns")])
        )


EXCISE_HEADER = (*vid_registers.EXCISE["columns"], "Darba_laiks")


def excise_row(
    number,
    code,
    site,
    status="Spēkā",
    kind="TM  Speciāla atļauja (licence) tabakas izstrādājumu mazumtirdzniecībai",
):
    return {
        'Licences_serija_un_numurs': number, 'Statuss': status, 'Licences_veids': kind,
        'Nodoklu_maksatajs': 'PARAUGA KOMERSANTS SIA', 'NMR_kods': f"'{code}'", 'Licence_izsniegta': ' 17.06.2004 ',
        'Licence_deriga_no': ' 18.06.2004 ', 'Licence_deriga_lidz': '  ', 'Licence_anuleta': '  ',
        'Licences_darbiba_aptureta': '  ', 'Licences_darbiba_atjaunota': '  ', 'Darbibas_vietas_adrese': site,
        'Akcizes_precu_veidi_ar_kuriem_atlauta_darbiba_LV1_LV2_LV3': '', 'Darba_laiks': '9-20',
    }  # fmt: skip


def test_excise_permits_group_sites_and_withhold_personal_codes():
    body = csv_bytes(EXCISE_HEADER, [
        excise_row('TM 00000001596', '40003900012', 'Brīvības iela 1, Rīga'),
        excise_row('TM 00000001596', '40003900012', 'Skolas iela 2, Cēsis'),
        excise_row('AM 00000000001', '41502900001', 'Brīvības iela 16, Līvāni', status='Anulēta'),
        excise_row('MT 00000000002', '01017012345', 'Mājas iela 1'),
    ])  # fmt: skip
    records, diagnostics = vid_registers.parse_excise(io.StringIO(body.decode("utf-8-sig")))
    chain, single = records
    assert chain["id"] == "vid:excise:TM 00000001596" and chain["holder_country"] == "LV"
    assert chain["scope"] == "Speciāla atļauja (licence) tabakas izstrādājumu mazumtirdzniecībai"
    assert (
        chain["premises_address"] is None
        and {"label": "Darbības vietas", "value": "2", "type": "text"} in chain["details"]
    )
    assert chain["granted_on"] == date(2004, 6, 18) and chain["status"] == "active"
    assert (
        single["premises_address"] == "Brīvības iela 16, Līvāni" and single["status"] == "cancelled"
    )
    assert diagnostics["personal_identifier_withheld"] == 1
    assert "Mājas iela" not in json.dumps(records, default=str)
    from atlas.registers.licences import validate_snapshot as validate_licences

    source = {"source_key": "vid:excise", "register": "vid", "row_count": 2}
    assert validate_licences("vid", {"sources": [source], "licences": records}) == {"vid:excise": 2}


def test_excise_permits_of_six_prefixed_companies_are_kept():
    # SIA "TESTTRANSPORTS" (62402900001, a 6-prefixed number) holds two valid VID permits.
    body = csv_bytes(EXCISE_HEADER, [
        excise_row('MT 00000000405', '62402900001', 'Raiņa iela 2A, Kārsava'),
        excise_row('TM 00000000567', '62402900001', 'Raiņa iela 2A, Kārsava'),
    ])  # fmt: skip
    records, diagnostics = vid_registers.parse_excise(io.StringIO(body.decode("utf-8-sig")))
    assert [(r["record_number"], r["holder_identifier"]) for r in records] == [
        ("MT 00000000405", "62402900001"),
        ("TM 00000000567", "62402900001"),
    ]
    assert diagnostics["other_identifier"] == 0


# --- PTAC ---------------------------------------------------------------------


def ptac_body(feed, rows):
    return csv_bytes(ptac_records.FEEDS[feed]["columns"] + ("Komersanta juridiskā adrese",), rows)


def test_ptac_decisions_keep_fines_and_drop_natural_and_foreign_traders():
    rows = [
        {'Komersanta nosaukums': 'AS "Paraugkredīts"', 'Komersanta reģistrācijas numurs': '40103900014',
         'Lēmuma numurs': '15-pk', 'Lēmuma datums': '2026-07-16', 'Lēmuma statuss': 'Izdots',
         'Joma': 'Lēmums par patērētāju tiesību pārkāpumiem', 'Soda nauda': '8048,8',
         'Notikuma apraksts': 'PTAC nolemj:\n1. uzlikt  naudas sodu', 'Komersanta juridiskā adrese': 'Rīga'},
        {'Komersanta nosaukums': 'Jānis Paraudziņš', 'Komersanta reģistrācijas numurs': '', 'Lēmuma numurs': '2-pk',
         'Lēmuma datums': '2026-01-02'},
        {'Komersanta nosaukums': 'Paraugcom Group OU', 'Komersanta reģistrācijas numurs': '12345678',
         'Lēmuma numurs': '3-pd', 'Lēmuma datums': '2026-01-03'},
    ]  # fmt: skip
    (fact,), diagnostics = ptac_records.parse_feed("decisions", ptac_body("decisions", rows))
    assert fact["id"] == "ptac:decisions:2026-07-16:15-pk:40103900014"
    assert fact["amount"] == Decimal("8048.8") and fact["currency"] == "EUR"
    assert fact["title"] == "Patērētāju tiesību pārkāpumi" and fact["status_label"] == "Izdots"
    assert fact["details"] == {
        "reference": "15-pk",
        "description": "PTAC nolemj:\n1. uzlikt naudas sodu",
    }
    assert diagnostics == {
        "natural_person_or_unnumbered": 1,
        "foreign_or_other_identifier": 1,
        "duplicates": 0,
    }
    assert "Paraudziņš" not in json.dumps(fact, default=str) and "Rīga" not in json.dumps(
        fact, default=str
    )


def test_ptac_blacklist_skips_natural_persons_and_identical_duplicates():
    base = {'Komersanta nosaukums': 'SIA "TESTISSIMO"', 'Komersanta reģistrācijas numurs': '40103900023',
            'Komersanta veids': 'Juridiska persona', 'Lēmuma numurs': '2026/167-psrk', 'Lēmuma datums': '2026-06-16',
            'Lēmuma statuss': 'Izdots', 'Notikuma apraksts': 'Nav atgriezta nauda.'}  # fmt: skip
    person = {
        **base,
        "Komersanta veids": "Fiziska persona",
        "Komersanta reģistrācijas numurs": "010170-12345",
    }
    facts, diagnostics = ptac_records.parse_feed(
        "blacklist", ptac_body("blacklist", [base, base, person])
    )
    assert (
        len(facts) == 1
        and diagnostics["duplicates"] == 1
        and diagnostics["natural_person_or_unnumbered"] == 1
    )
    with pytest.raises(ValueError, match="Invalid PTAC date"):
        ptac_records.parse_feed(
            "blacklist", ptac_body("blacklist", [{**base, "Lēmuma datums": "16.06.2026"}])
        )


def catalogue(name, organization, licence="CC0-1.0", resources=None):
    return json.dumps({'success': True, 'result': {
        'name': name, 'title': name.title(), 'license_id': licence, 'organization': {'name': organization},
        'metadata_modified': '2026-10-09T00:02:27',
        'resources': resources or [
            {'id': 'old', 'format': 'CSV', 'url': f'https://data.gov.lv/{name}-old.csv', 'last_modified': '2026-09-01T00:00:00'},
            {'id': 'new', 'format': 'CSV', 'url': f'https://data.gov.lv/{name}-new.csv', 'last_modified': '2026-10-09T00:02:22'},
        ],
    }}).encode()  # fmt: skip


def test_ptac_snapshot_checks_catalogue_and_reads_newest_resources(tmp_path):
    calls = []
    bodies = {
        'melnais-saraksts': ptac_body('blacklist', [{'Komersanta nosaukums': 'SIA A', 'Komersanta reģistrācijas numurs':
                                                      '40103900023', 'Lēmuma datums': '2026-06-16', 'Lēmuma numurs': '1'}]),
        'ptac-lemumi': ptac_body('decisions', [{'Komersanta nosaukums': 'AS B', 'Komersanta reģistrācijas numurs':
                                                 '40103900014', 'Lēmuma datums': '2026-07-16', 'Lēmuma numurs': '2'}]),
        'rakstveida-apnemsanas': ptac_body('commitments', []),
    }  # fmt: skip

    def read(url, maximum):
        calls.append(url)
        package = next(name for name in bodies if name in url)
        if "package_show" in url:
            return catalogue(package, "ptac")
        assert url.endswith("-new.csv")
        return bodies[package]

    snapshot = ptac_records.fetch_snapshot(read, NOW, tmp_path)
    assert validate_snapshot("ptac", snapshot) == {
        "ptac:blacklist": 1,
        "ptac:decisions": 1,
        "ptac:commitments": 0,
    }
    assert (
        snapshot["sources"][0]["resource_id"] == "new" and len(list(tmp_path.rglob("*.csv"))) == 3
    )

    def wrong_licence(url, maximum):
        return catalogue("melnais-saraksts", "ptac", "CC-BY-4.0") if "package_show" in url else b""

    with pytest.raises(ValueError, match="Licence changed"):
        ptac_records.fetch_snapshot(wrong_licence, NOW, tmp_path)


def test_downloads_only_from_fixed_https_hosts():
    for url in ("http://data.gov.lv/x", "https://evil.example/x", "https://user:pw@data.gov.lv/x"):
        with pytest.raises(ValueError, match="Unexpected source host"):
            open_data.read_url(url, 10)
    with pytest.raises(ValueError):
        open_data.read_url("https://open.iub.gov.lv/data", 10)


# --- UR interest representatives ------------------------------------------------

UR_HEADER = (*ur_interest_representatives.COLUMNS, *ur_interest_representatives.PERSON_COLUMNS, 'natural_person_country',
             'issuer')  # fmt: skip


def test_interest_representatives_keep_legal_entities_only():
    body = csv_bytes(UR_HEADER, [
        {'date_created': '2026-10-07 23:05:57.249339+03', 'registration_number': '40203900009',
         'legal_name': 'SIA PARAUGSAN', 'legal_form': 'Sabiedrība ar ierobežotu atbildību'},
        {'date_created': '2026-02-01 10:00:00+02', 'natural_person_name': 'Agnese', 'natural_person_surname': 'Testauce',
         'identity_number': '010101-00000'},
    ], ';')  # fmt: skip
    (fact,), diagnostics = ur_interest_representatives.parse(body)
    assert fact["company_number"] == "40203900009" and fact["start_on"] == date(2026, 10, 7)
    assert diagnostics["natural_person"] == 1 and "010101-00000" not in json.dumps(
        fact, default=str
    )


# --- IUB ----------------------------------------------------------------------


def complaint(identifier, buyer, complainant, **extra):
    return {
        'id': identifier, 'procurementIdentifier': 'RNP 2024/75', 'procurementName': 'Transports',
        'name': complainant, 'complaintDate': '06/01/2025', 'organizationName': buyer, 'status': 'ready',
        'category': 'other', 'type': 'evaluation', 'meetingDate': '29/01/2025', 'meetingTime': None,
        'meetingId': None,
        'decisions': [{'type': 'allow_sign_contract', 'date': '06/02/2025', 'keywords': ['other'],
                       'file': 'https://eformsb.pvs.iub.gov.lv/external/complaint-decision/1/2'}],
        **extra,
    }  # fmt: skip


def test_iub_links_only_unique_names_and_never_names_unlinked_complainants():
    files = [
        (
            date(2025, 1, 6),
            [complaint("1efcc390-0000", 'SIA "Rīgas ūdens"', "SIA Testlines", status="pending")],
        ),
        (date(2025, 1, 7), [complaint("1efcc391-0000", 'SIA "Rīgas ūdens"', "Jānis Paraudziņš")]),
        # A later file republishes the first complaint with its outcome.
        (date(2025, 2, 6), [complaint("1efcc390-0000", 'SIA "Rīgas ūdens"', "SIA Testlines")]),
    ]
    numbers = {'SIA "Rīgas ūdens"': "40003394071", "SIA Testlines": "40003900045"}
    seen = []

    def resolve(names, require_form):
        seen.append((tuple(names), require_form))
        return {name: numbers[name] for name in names if name in numbers}

    facts, diagnostics = iub_complaints.build_facts(
        iub_complaints.latest_complaints(files), resolve
    )
    assert seen == [(('SIA "Rīgas ūdens"',), False), (("Jānis Paraudziņš", "SIA Testlines"), True)]
    by_id = {fact["id"]: fact for fact in facts}
    assert set(by_id) == {
        'iub:complaints:1efcc390-0000:buyer', 'iub:complaints:1efcc390-0000:complainant',
        'iub:complaints:1efcc391-0000:buyer',
    }  # fmt: skip
    first = by_id["iub:complaints:1efcc390-0000:complainant"]
    assert first["status_label"] == "Lēmums pieņemts" and first["event_on"] == date(2025, 1, 6)
    assert first["details"]["counterpart_number"] == "40003394071"
    assert first['details']['decisions'] == [
        {'type': 'Atļauts slēgt līgumu', 'date': '2025-02-06',
         'url': 'https://eformsb.pvs.iub.gov.lv/external/complaint-decision/1/2'}]  # fmt: skip
    # The buyer page does not name an unlinked (possibly natural-person) complainant.
    assert "counterpart_name" not in by_id["iub:complaints:1efcc391-0000:buyer"]["details"]
    assert "Paraudziņš" not in json.dumps(facts, default=str)
    assert diagnostics["buyers_linked"] == 1 and diagnostics["complainants_linked"] == 1


def test_iub_listing_and_decision_links():
    page = b'<a href="/data/complaint/2026/09/30-09-2026.json"></a><a href="/data/complaint/2026">x</a>'
    assert iub_complaints.listing(page, r"2026/\d{2}/\d{2}-\d{2}-2026\.json") == [
        "/data/complaint/2026/09/30-09-2026.json"
    ]
    assert iub_complaints.decision_url("https://evil.example/x") is None
    assert iub_complaints.complaint_date("30/09/2026") == date(2026, 9, 30)


# --- Snapshot validation and publication ----------------------------------------


def fact(source_key, number, company="40103900023", **values):
    register, family = source_key.split(":")
    return {
        'id': f'{source_key}:{number}', 'source_key': source_key, 'register': register, 'family': family,
        'record_number': number, 'company_number': company, 'subject_name': 'SIA A', 'role': None,
        'event_on': date(2026, 7, 1), 'start_on': None, 'end_on': None, 'status': None, 'status_label': None,
        'title': None, 'amount': None, 'currency': None, 'url': None, 'details': {}, **values,
    }  # fmt: skip


def source(source_key, rows):
    register, family = source_key.split(":")
    return {
        'source_key': source_key, 'register': register, 'family': family, 'kind': 'list', 'title': family,
        'publisher': 'VID', 'dataset_url': 'https://data.gov.lv/dati/dataset/x', 'package_name': 'x',
        'resource_id': 'r', 'resource_url': 'https://data.gov.lv/x.csv', 'licence_id': 'CC0-1.0',
        'source_modified_at': NOW, 'metadata_modified_at': NOW, 'acquired_at': NOW, 'sha256': '0' * 64,
        'byte_size': 1, 'row_count': rows, 'labels': {'family': family},
    }  # fmt: skip


def vid_snapshot(min_wage, public_benefit=1):
    return {
        "sources": [
            source("vid:min_wage", len(min_wage)),
            source("vid:public_benefit", public_benefit),
        ],
        "facts": [fact("vid:min_wage", n, start_on=date.fromisoformat(n[-10:])) for n in min_wage]
        + [
            fact("vid:public_benefit", f"4000890000{i}", company=f"4000890000{i}")
            for i in range(public_benefit)
        ],
    }


def test_validation_rejects_partial_misplaced_or_unidentified_snapshots():
    good = vid_snapshot(["40103900023:2026-07-01"])
    assert validate_snapshot("vid", good) == {"vid:min_wage": 1, "vid:public_benefit": 1}
    partial = {**good, "sources": good["sources"][:1]}
    with pytest.raises(FactSnapshotError, match="every source"):
        validate_snapshot("vid", partial)
    for change in (
        {"company_number": "010170-12345"},
        {"id": "vid:min_wage:other"},
        {"register": "ptac"},
    ):
        bad = copy.deepcopy(good)
        bad["facts"][0].update(change)
        with pytest.raises(FactSnapshotError):
            validate_snapshot("vid", bad)
    with pytest.raises(FactSnapshotError, match="Unknown"):
        validate_snapshot("lursoft", good)


@pytest.mark.skipif(not os.environ.get("ATLAS_INTEGRATION"), reason="Requires local PostgreSQL")
def test_publication_accumulates_monthly_lists_and_refuses_drops():
    # Session temp tables only; the connection is rolled back and closed.
    with psycopg.connect(psycopg_url()) as conn:
        first = vid_snapshot(["40103900023:2026-06-01", "40203900006:2026-06-01"], public_benefit=4)
        publish_register(conn, "vid", first, schema="pg_temp")
        second = vid_snapshot(
            ["40103900023:2026-07-01", "40203900006:2026-07-01"], public_benefit=4
        )
        result = publish_register(conn, "vid", second, schema="pg_temp")
        assert result["stored_rows"] == {"vid:min_wage": 4, "vid:public_benefit": 4}
        latest = conn.execute(
            "SELECT record_number FROM pg_temp.register_facts WHERE family='min_wage' AND in_latest ORDER BY 1"
        ).fetchall()
        assert [r[0] for r in latest] == ["40103900023:2026-07-01", "40203900006:2026-07-01"]
        with pytest.raises(FactSnapshotError, match="previously published"):
            publish_register(
                conn,
                "vid",
                vid_snapshot(["40103900023:2026-08-01"], public_benefit=1),
                schema="pg_temp",
            )
        assert conn.execute("SELECT count(*) FROM pg_temp.register_facts").fetchone()[0] == 8
        assert (
            conn.execute("SELECT count(*) FROM pg_temp.register_fact_snapshots").fetchone()[0] == 4
        )
        conn.rollback()


# --- Read side: chronology, discovery, API --------------------------------------


def view(record, **values):
    item = {**record, **values}
    item["source"] = item.pop("source_key")
    for key in ("event_on", "start_on", "end_on"):
        item[key] = item[key].isoformat() if item[key] else None
    return item


def test_chronology_events_from_register_facts():
    events = chronology.fact_events([
        view(fact('vid:min_wage', '40103900023:2026-07-01', start_on=date(2026, 7, 1), end_on=date(2026, 7, 31))),
        view(fact('ptac:decisions', 'd', amount=285000.0, currency='EUR', title='Patērētāju tiesību pārkāpumi',
                  details={'reference': '15-pk'})),
        view(fact('iub:complaints', 'c:complainant', role='complainant', title='Transports',
                  status_label='Lēmums pieņemts', details={'counterpart_role': 'Pasūtītājs',
                  'counterpart_name': 'SIA "Rīgas ūdens"', 'counterpart_number': '40003394071'})),
        view(fact('vid:public_benefit', '40008900003', details={'decisions': [
            {'number': '82', 'decided_on': '2007-07-12', 'effective_on': '2007-07-19', 'decision': 'Piešķirt SLO statusu'}]})),
    ])  # fmt: skip
    wage, decision, complaint_event, status = events
    assert (
        wage["category"] == "tax"
        and wage["date"] == "2026-07-01"
        and wage["other_dates"][0]["date"] == "2026-07-31"
    )
    assert decision["category"] == "authority" and decision["amount"] == 285000.0
    assert decision["detail"] == "Patērētāju tiesību pārkāpumi · Nr. 15-pk"
    assert (
        complaint_event["label"] == "Iesniegta sūdzība (IUB)"
        and complaint_event["role"] == "pasūtītājs"
    )
    assert complaint_event["party"]["registration_number"] == "40003394071"
    assert status["date"] == "2007-07-19" and status["other_dates"][0]["label"] == "Lēmuma datums"
    assert {e["type"] for e in events} <= set(chronology.TYPE_ORDER)


def test_discovery_flags_are_exact_number_predicates():
    predicate, table = discovery_signals.register_flag_predicate("min_wage")
    assert (
        table == "register_facts"
        and "r.company_number=c.registration_number" in predicate
        and "in_latest" in predicate
    )
    assert discovery_signals.register_flag_predicate("") == ("", None)
    with pytest.raises(ValueError):
        discovery_signals.register_flag_predicate("x' OR TRUE")
    assert client.get("/api/v1/discovery?flag=unknown").status_code == 422


def test_records_endpoint_validates_and_reports_unimported(monkeypatch):
    assert client.get("/api/v1/companies/123/records").status_code == 422

    class Conn:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

        def execute(self, *_args, **_kwargs):
            return type("R", (), {"scalar": lambda self: False})()

    monkeypatch.setattr(
        register_facts, "engine", lambda: type("E", (), {"connect": lambda self: Conn()})()
    )
    body = client.get("/api/v1/companies/40103900023/records").json()
    assert body["available"] is False and body["items"] == [] and body["notes"]


def test_ptac_row_bound_counts_data_rows_not_line_numbers(monkeypatch):
    row = {'Komersanta nosaukums': 'SIA "TESTISSIMO"', 'Komersanta reģistrācijas numurs': '40103900023',
           'Komersanta veids': 'Juridiska persona', 'Lēmuma statuss': 'Izdots', 'Lēmuma datums': '2026-06-16'}  # fmt: skip
    rows = [{**row, "Lēmuma numurs": f"{n}-psrk"} for n in range(3)]
    monkeypatch.setattr(ptac_records, "MAX_ROWS", 3)
    facts, _ = ptac_records.parse_feed("blacklist", ptac_body("blacklist", rows))
    assert len(facts) == 3  # three data rows fit, although the last sits on line 4
    with pytest.raises(ValueError, match="row bound"):
        ptac_records.parse_feed(
            "blacklist", ptac_body("blacklist", [*rows, {**row, "Lēmuma numurs": "9-psrk"}])
        )


def test_malformed_fact_snapshot_is_a_snapshot_error():
    with pytest.raises(register_facts.FactSnapshotError, match="Malformed"):
        register_facts.validate_snapshot(
            "ptac", {"sources": [{"source_key": None}, {"source_key": "x"}]}
        )
