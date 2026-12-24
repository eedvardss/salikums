import os

import pytest
from fastapi.testclient import TestClient

from atlas.api import app
from atlas.companies.chronology import (
    company_events,
    page,
    person_events,
    source_date,
)

REG = "40103900008"
client = TestClient(app)


def company(**data):
    return {
        "registration_number": REG,
        "name": 'SIA "Paraugfirma"',
        "registered_on": "2008-04-24",
        "data": data,
    }


def build(*records, **options):
    return company_events(company(), records, **options)


@pytest.mark.parametrize(('value', 'expected'), [
    ('2008-04-24', '2008-04-24'),
    ('2007-09-05 08:45:07', '2007-09-05'),
    (' 10.09.1996 ', '1996-09-10'),
    ('31.08.2007.', '2007-08-31'),
    ('', None), ('  ', None), (None, None), ('2008-02-30', None), ('24/04/2008', None),
    # Data-entry errors are not repaired into a plausible year.
    ('0119-12-09', None),
    ('1942-09-05', '1942-09-05'),
])  # fmt: skip
def test_only_published_dates_parse(value, expected):
    assert source_date(value) == expected


def test_records_without_a_date_are_counted_not_dated():
    events, undated = build(
        (
            "officers",
            "1",
            {
                "id": "1",
                "name": "Paraudziņš Jānis",
                "entity_type": "NATURAL_PERSON",
                "registered_on": None,
            },
        ),
        ("register_name_history", "7", {"name": "Vecais", "date_to": ""}),
    )
    assert [e["type"] for e in events] == ["registered"]
    assert undated == 2


def test_company_registration_and_termination_come_from_the_register_row():
    events, _ = company_events({**company(terminated="2020-05-01"), "registered_on": None}, [])
    assert [(e["type"], e["date"]) for e in events] == [("terminated", "2020-05-01")]


def test_effective_and_registration_dates_are_labelled_separately():
    events, _ = build(
        ('members', '5', {'id': '5', 'name': 'Testiņa Anna', 'entity_type': 'NATURAL_PERSON', 'date_from': '2017-04-25',
                          'registered_on': '2017-05-02', 'number_of_shares': 11382, 'share_nominal_value': 1,
                          'share_currency': 'EUR'}),
        ('members', '6', {'id': '6', 'name': 'Kalns Pēteris', 'entity_type': 'NATURAL_PERSON',
                          'date_from': '2016-01-01', 'registered_on': '2016-01-01'}),
    )  # fmt: skip
    first = next(e for e in events if e["source"]["record_id"] == "5")
    assert (first["date"], first["date_kind"], first["date_label"]) == (
        "2017-04-25",
        "effective",
        "Spēkā no",
    )
    assert first["other_dates"] == [
        {"kind": "registered", "label": "Reģistrēts", "date": "2017-05-02"}
    ]
    assert (first["shares"], first["amount"], first["currency"]) == (11382, 1, "EUR")
    same_day = next(e for e in events if e["source"]["record_id"] == "6")
    assert same_day["other_dates"] == []


def test_registration_date_is_used_when_no_effective_date_is_published():
    events, _ = build(('members', '5', {'id': '5', 'name': 'A', 'entity_type': 'NATURAL_PERSON',
                                         'date_from': '', 'registered_on': '2017-05-02'}))  # fmt: skip
    member = events[0]
    assert (member["date"], member["date_kind"], member["other_dates"]) == (
        "2017-05-02",
        "registered",
        [],
    )


def test_person_links_use_source_references_and_never_private_fields():
    resolutions = {f"officers:{REG}:1": {"display_name": "Jānis Paraudziņš"}}
    events, _ = build(
        ('officers', '1', {'id': '1', 'name': 'Paraudziņš Jānis', 'entity_type': 'NATURAL_PERSON',
                           'position': 'CHAIR_OF_BOARD', 'registered_on': '2008-04-24', 'personal_code': '010101-12345',
                           'birth_date': '1970-01-01'}),
        ('officers', '2', {'id': '2', 'name': 'SIA "Valde"', 'entity_type': 'LEGAL_ENTITY',
                           'legal_entity_registration_number': '40003900008', 'registered_on': '2009-01-01'}),
        ('beneficial_owners', '3', {'id': '3', 'forename': 'Anna', 'surname': 'Testiņa', 'registered_on': '2019-07-11',
                                    'nationality': 'LV', 'residence': 'LV'}),
        resolutions=resolutions,
    )  # fmt: skip
    officer = next(e for e in events if e["source"]["record_id"] == "1")
    assert officer['party'] == {'name': 'Jānis Paraudziņš', 'kind': 'person', 'registration_number': None,
                                'person_ref': f'officers:{REG}:1'}  # fmt: skip
    assert officer["role"] == "Valdes priekšsēdētājs"
    entity = next(e for e in events if e["source"]["record_id"] == "2")
    assert (
        entity["party"]["person_ref"] is None
        and entity["party"]["registration_number"] == "40003900008"
    )
    owner = next(e for e in events if e["type"] == "beneficial_owner")
    assert (
        owner["party"]["name"] == "Anna Testiņa"
        and owner["party"]["person_ref"] == f"beneficial_owners:{REG}:3"
    )
    text = repr(events)
    assert "010101" not in text and "1970-01-01" not in text and "nationality" not in text


def test_reorganizations_keep_direction_and_ignore_unrelated_rows():
    events, _ = build(
        ('reorganizations', '1', {'source_entity_regcode': '42803900001', 'final_entity_regcode': REG,
                                  'registered': '1996-06-11', 'reorganization_type_text': 'Sadalīta nodalīšanas ceļā'}),
        ('reorganizations', '2', {'source_entity_regcode': '000900307', 'final_entity_regcode': '40003900008',
                                  'registered': '1995-07-12'}),
        company_names={'42803900001': 'SIA "TESTVETA"', REG: 'SIA "Paraugfirma"'},
    )  # fmt: skip
    reorganization = next(e for e in events if e["type"] == "reorganization")
    assert reorganization["detail"] == "Sadalīta nodalīšanas ceļā"
    assert reorganization['flow']['from'] == {'registration_number': '42803900001', 'code': '42803900001',
                                              'name': 'SIA "TESTVETA"'}  # fmt: skip
    assert reorganization["flow"]["to"]["registration_number"] == REG
    assert sum(e["type"] == "reorganization" for e in events) == 1


def test_old_reorganization_codes_are_shown_but_not_linked():
    events, _ = build(('reorganizations', '1', {'source_entity_regcode': '000900307', 'final_entity_regcode': REG,
                                                 'registered': '1995-07-12'}))  # fmt: skip
    flow = next(e for e in events if e["type"] == "reorganization")["flow"]
    assert flow["from"] == {"registration_number": None, "code": "000900307", "name": None}


def test_one_proceeding_yields_only_its_published_start_and_end():
    record = {'debtor_registration_number': REG, 'proceeding_form': 'LEGAL_PROTECTION', 'court_name': 'Rīgas tiesa',
              'proceeding_started_on': '2015-03-01', 'proceeding_ended_on': None}  # fmt: skip
    events, undated = build(("insolvency_legal_person_proceeding", "9", record))
    started = [e for e in events if e["type"].startswith("insolvency")]
    assert [(e["type"], e["date_kind"], e["role"]) for e in started] == [
        ("insolvency_started", "started", "Tiesiskās aizsardzības process")
    ]
    assert undated == 0
    ended, _ = build(
        (
            "insolvency_legal_person_proceeding",
            "9",
            {
                **record,
                "proceeding_ended_on": "2016-01-01",
                "proceeding_resolution_name": "izbeigts process",
            },
        )
    )
    end = next(e for e in ended if e["type"] == "insolvency_ended")
    assert (end["date"], end["detail"]) == ("2016-01-01", "izbeigts process")


def test_vat_and_other_register_rows():
    events, _ = build(
        ('pdb_pvnmaksataji_odata', '1', {'Numurs': REG, 'Registrets': ' 17.05.1995 ', 'Izslegts': ' 09.09.1996 '}),
        ('pdb_pvnmaksataji_odata', '2', {'Numurs': REG, 'Registrets': ' 10.09.1996 ', 'Izslegts': '  '}),
        ('memorandum_date', '3', {'document_date': '2008-04-11', 'registered_on': '2008-06-04 10:00:00'}),
        ('equity_capitals', '4', {'date_from': '2016-04-27', 'equity_capital_type_text': 'Apmaksātais pamatkapitāls',
                                  'amount': 11382.0, 'currency': 'EUR'}),
        ('register_name_history', '5', {'name': 'SIA "Vecais"', 'date_to': '2005-07-11'}),
        ('liquidations', '6', {'date_from': '2007-09-05', 'registered_on': '2007-09-05 08:45:07',
                               'liquidation_type_text': 'Likvidācijas process', 'grounds_for_liquidation': 'Lēmums'}),
        ('sanctions', '7', {'entry_date': '2018-10-04', 'registered_on': '2026-07-03', 'list_text': 'OFAC SDN',
                            'program': 'DPRK'}),
    )  # fmt: skip
    kinds = {(e["type"], e["date"], e["date_kind"]) for e in events}
    assert {('vat_registered', '1995-05-17', 'registered'), ('vat_excluded', '1996-09-09', 'effective'),
            ('vat_registered', '1996-09-10', 'registered'), ('memorandum', '2008-04-11', 'document'),
            ('capital', '2016-04-27', 'effective'), ('name_change', '2005-07-11', 'until'),
            ('liquidation', '2007-09-05', 'effective'), ('sanction', '2018-10-04', 'listed')} <= kinds  # fmt: skip
    memorandum = next(e for e in events if e["type"] == "memorandum")
    assert memorandum["other_dates"][0] == {
        "kind": "registered",
        "label": "Reģistrēts",
        "date": "2008-06-04",
    }
    liquidation = next(e for e in events if e["type"] == "liquidation")
    assert (
        liquidation["other_dates"] == []
        and liquidation["detail"] == "Likvidācijas process — Lēmums"
    )
    capital = next(e for e in events if e["type"] == "capital")
    assert (capital["amount"], capital["currency"], capital["detail"]) == (
        11382,
        "EUR",
        "Apmaksātais pamatkapitāls",
    )
    # The active VAT row has no exclusion date, so no exclusion is invented.
    assert sum(e["type"] == "vat_excluded" for e in events) == 1


def test_newest_first_with_registration_last_on_the_same_day():
    events, _ = build(
        ('officers', '1', {'id': '1', 'name': 'B', 'entity_type': 'NATURAL_PERSON', 'registered_on': '2008-04-24'}),
        ('members', '2', {'id': '2', 'name': 'A', 'entity_type': 'NATURAL_PERSON', 'date_from': '2017-04-25'}),
        ('memorandum_date', '3', {'document_date': '2008-04-24'}),
    )  # fmt: skip
    assert [e["type"] for e in events] == ["member", "officer", "memorandum", "registered"]


def test_paging_is_bounded_and_reports_years():
    events, _ = build(*[
        ('officers', str(i), {'id': str(i), 'name': f'P{i}', 'entity_type': 'NATURAL_PERSON',
                              'registered_on': f'{2000 + i % 3}-01-01'}) for i in range(7)
    ])  # fmt: skip
    first = page(events, 3, 0)
    assert (first["total"], len(first["items"]), first["has_more"]) == (8, 3, True)
    assert first['years'] == [{'year': 2008, 'count': 1}, {'year': 2002, 'count': 2},
                              {'year': 2001, 'count': 2}, {'year': 2000, 'count': 3}]  # fmt: skip
    last = page(events, 500, 6)
    assert last["limit"] == 100 and len(last["items"]) == 2 and last["has_more"] is False


def test_person_events_are_the_persons_roles_with_company_context():
    rows = [
        {'company_number': REG, 'company_name': 'SIA "Paraugfirma"', 'company_status': 'active', 'table_name': 'officers',
         'data': {'id': '1', 'name': 'Paraudziņš Jānis', 'entity_type': 'NATURAL_PERSON', 'position': 'BOARD_MEMBER',
                  'registered_on': '2010-01-01'}},
        {'company_number': '40003900008', 'company_name': 'AS "Cits"', 'company_status': 'inactive',
         'table_name': 'members', 'data': {'id': '1', 'name': 'Paraudziņš Jānis', 'entity_type': 'NATURAL_PERSON',
                                           'date_from': '2012-01-01', 'number_of_shares': 10}},
        {'company_number': REG, 'company_name': 'SIA "Paraugfirma"', 'company_status': 'active',
         'table_name': 'beneficial_owners', 'data': {'id': '9', 'forename': 'Jānis', 'surname': 'Paraudziņš'}},
    ]  # fmt: skip
    events, undated = person_events(rows)
    assert undated == 1
    assert [(e["type"], e["party"]["registration_number"]) for e in events] == [
        ("member", "40003900008"),
        ("officer", REG),
    ]
    assert events[1]["role"] == "Valdes loceklis" and events[1]["party"]["kind"] == "company"
    # Same source id in different companies stays distinct.
    assert len({e["id"] for e in events}) == 2


def test_endpoints_reject_malformed_identifiers_without_the_database():
    assert client.get("/api/v1/companies/123/chronology").status_code == 422
    assert client.get("/api/v1/companies/40103900008/chronology?limit=101").status_code == 422
    assert client.get("/api/v1/people/not-a-reference/chronology").status_code == 404


@pytest.mark.skipif(
    not os.environ.get("ATLAS_INTEGRATION"), reason="Requires imported local PostgreSQL snapshot"
)
def test_real_company_and_person_chronology():
    from sqlalchemy import text

    from atlas.core.db import engine

    # Picked at run time (no real company is named): one that absorbed another company and has people.
    with engine().connect() as conn:
        reg = conn.execute(
            text("""SELECT r.company_number FROM source_records r
            WHERE r.table_name='reorganizations' AND r.data->>'final_entity_regcode'=r.company_number
              AND coalesce(r.data->>'source_entity_regcode','') NOT IN ('', r.company_number)
              AND EXISTS (SELECT 1 FROM atlas_private.person_evidence e WHERE e.company_number=r.company_number)
            ORDER BY r.company_number LIMIT 1""")
        ).scalar_one()
    response = client.get(f"/api/v1/companies/{reg}/chronology")
    assert response.status_code == 200
    data = response.json()
    dates = [e["date"] for e in data["items"]]
    assert dates == sorted(dates, reverse=True)
    assert any(e["type"] == "reorganization" for e in data["items"])
    assert sum(y["count"] for y in data["years"]) == data["total"]
    assert client.get("/api/v1/companies/00000000000/chronology").status_code == 404
    groups = client.get(f"/api/v1/companies/{reg}").json()["people"]["groups"]
    reference = next(group["person_ref"] for group in groups if group["person_ref"])
    person = client.get(f"/api/v1/people/{reference}/chronology").json()
    assert person["total"] >= 1 and all(e["party"]["kind"] == "company" for e in person["items"])
