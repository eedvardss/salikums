"""Batch screening: input parsing, conservative name resolution, bounded SQL and the API/CSV contract."""

import csv
import io
import os
import re
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from atlas import api, screening
from atlas.screening import (
    COLUMNS,
    full_name_variants,
    name_key,
    parse_entry,
    prepare,
    register_records,
    sanctions,
)

AT = datetime(2026, 9, 20, 19, 40, tzinfo=UTC)
integration = pytest.mark.skipif(os.getenv('ATLAS_INTEGRATION') != '1', reason='requires local PostgreSQL')


@pytest.mark.parametrize(
    ('raw', 'number'),
    [
        ('40003900008', '40003900008'),
        ('LV40003900008', '40003900008'),
        ('lv 4000 390 0008', '40003900008'),
        ('4000-390-0008', '40003900008'),
        ('000900229', '000900229'),
        ('Paraugenergo 40003900008', '40003900008'),
    ],
)
def test_registration_numbers_are_normalised(raw, number):
    entry = parse_entry(raw)
    assert entry['kind'] == 'number' and entry['number'] == number


@pytest.mark.parametrize(('raw', 'reason'), [('12345', 'registration_number'), ('LV400030329491', 'registration_number'),
                                              ('AB', 'short_name'), ('SIA "X1"', 'short_name'), ('x' * 201, 'too_long')])  # fmt: skip
def test_unusable_entries_are_invalid_with_a_reason(raw, reason):
    assert parse_entry(raw)['kind'] == 'invalid' and parse_entry(raw)['reason'] == reason


def test_blank_entries_are_skipped():
    assert parse_entry('   ') is None and parse_entry(' ') is None


def test_names_fold_accents_quotes_and_written_legal_forms():
    assert name_key('„Rīgas  Ūdens”, SIA') == 'rigas udens sia'
    full = parse_entry('Akciju sabiedrība "Paraugenergo"')
    assert (full['core'], full['types']) == ('paraugenergo', ('AS',))
    suffix = parse_entry('Paraugenergo AS')
    assert (suffix['core'], suffix['full'], suffix['types']) == ('paraugenergo', 'paraugenergo as', ('AS',))
    plain = parse_entry('Paraugveikals')
    assert (plain['core'], plain['types']) == ('paraugveikals', ())
    nested = parse_entry('VAS "Testa lidosta "Rīga""')
    assert nested['core'] == 'testa lidosta riga'
    assert parse_entry('Z/S Paraugstrūkas')['types'] == ('ZEM',)


def test_written_forms_reach_unquoted_register_names():
    variants = full_name_variants(parse_entry('Testa Avio Corporation'))
    assert 'testa avio corporation as' in variants and 'sia testa avio corporation' in variants
    narrowed = full_name_variants(parse_entry('SIA Paraugfirma'))
    assert 'paraugfirma sia' in narrowed and 'paraugfirma as' not in narrowed


def test_separator_class_is_a_plain_literal_list():
    # Shared with PostgreSQL: no ranges or shorthand escapes, hyphen last.
    assert screening.SEPARATOR_PATTERN.endswith('-]+')
    assert re.fullmatch(screening.SEPARATOR_PATTERN, ' "–—|&_-')
    assert not re.search(screening.SEPARATOR_PATTERN, 'aā0')


def test_prepare_keeps_order_merges_repeats_and_applies_choices():
    entries = ['Paraugenergo', 'LV40003900008', ' paraugenergo ', '40003900008', '', 'Testtel']
    prepared = prepare(entries, {'Testtel': '40003900010'})
    assert [e['input'] for e in prepared] == ['Paraugenergo', 'LV40003900008', 'Testtel']
    assert [e['occurrences'] for e in prepared] == [2, 2, 1]
    assert prepared[2]['kind'] == 'choice' and prepared[2]['number'] == '40003900010'


def test_prepare_rejects_more_than_fifty_companies_after_deduplication():
    assert len(prepare([f'{40000000000 + i}' for i in range(50)] * 2)) == 50
    with pytest.raises(screening.ScreeningError, match='līdz 50 uzņēmumiem; saņemti 51'):
        prepare([f'{40000000000 + i}' for i in range(51)])
    with pytest.raises(screening.ScreeningError):
        prepare(['Testtel'], {'Testtel': 'abc'})


def test_register_records_distinguish_open_and_ended_entries():
    records = {
        screening.INSOLVENCY: [
            {'proceeding_form': 'INSOLVENCY', 'proceeding_started_on': '2008-02-19', 'proceeding_ended_on': '2010-09-30'},
            {'proceeding_form': 'INSOLVENCY', 'proceeding_started_on': '2024-05-02', 'proceeding_ended_on': None},
        ],
        'liquidations': [{'date_from': '2003-11-20', 'liquidation_type_text': 'Likvidācijas process'}],
        screening.VID_SUSPENSION: [
            {'Aizliegts_veikt_darijumus_no': '21.01.2014', 'Aizliegts_veikt_darijumus_lidz': '02.03.2018',
             'Lemuma_par_atjaunosanu_datums': '  '},
            {'Aizliegts_veikt_darijumus_no': '22.08.2024', 'Aizliegts_veikt_darijumus_lidz': ' ',
             'Lemuma_par_atjaunosanu_datums': ''},
        ],
    }  # fmt: skip
    insolvency, liquidation, vid = register_records(records)
    assert insolvency == {'kind': 'insolvency', 'label': 'Maksātnespējas process', 'count': 2,
                          'latest_on': '2024-05-02', 'ended_on': None, 'open': True}  # fmt: skip
    assert (liquidation['label'], liquidation['count'], liquidation['open']) == ('Likvidācijas process', 1, None)
    assert (vid['latest_on'], vid['open']) == ('2024-08-22', True)
    assert screening.record_summary(insolvency) == 'Maksātnespējas process (2×, pēdējais 2024-05-02, beigu datums nav norādīts)'
    assert register_records({}) == []


def test_sanctions_keep_only_legal_entity_subject_names():
    rows = [
        {'list_text': 'OFAC SDN', 'program': 'DPRK', 'entry_date': '2018-10-04', 'position_text_lv': 'Dalībnieks',
         'sanctions_subject_name': 'SIA "X"', 'sanctions_subject_legal_form_code': 'LIMITED_LIABILITY_COMPANY_SIA'},
        {'list_text': 'ES', 'program': 'P', 'sanctions_subject_name': 'Vārds Uzvārds',
         'sanctions_subject_legal_form_code': None},
    ]  # fmt: skip
    first, second = sanctions(rows)
    assert first['subject_name'] == 'SIA "X"' and second['subject_name'] is None
    assert screening.sanction_summary(first) == 'OFAC SDN · DPRK · Dalībnieks · SIA "X" · iekļauts 2018-10-04'


def candidate(number, name, status='active', **extra):
    return {'registration_number': number, 'name': name, 'legal_name': f'SIA "{name}"', 'legal_form': 'SIA',
            'status': status, 'address': None, 'registered_on': None, **extra}  # fmt: skip


def company(number, name, **values):
    row = dict.fromkeys(('address', 'registered_on', 'terminated_on', 'industry', 'industry_year', 'municipality',
                         'report_id', 'metadata', 'income', 'balance', 'latest_report_year'))  # fmt: skip
    return {'registration_number': number, 'name': name, 'legal_name': f'SIA "{name}"', 'status': 'active',
            'legal_form': 'Sabiedrība ar ierobežotu atbildību', **row, **values}  # fmt: skip


REPORT = {
    'report_id': '17',
    'metadata': {'id': '17', 'year': 2025, 'year_started_on': '2025-01-01', 'year_ended_on': '2025-12-31',
                 'source_type': 'UGP', 'currency': 'EUR', 'rounded_to_nearest': 'ONES', 'employees': 0.0},
    'income': {'net_turnover': '0', 'income_after_income_taxes': '-5'},
    'balance': {'equity': None},
    'latest_report_year': 2025,
}  # fmt: skip


class Connection:
    def __init__(self):
        self.statements = []

    def execute(self, statement, params=None):
        sql = str(statement)
        self.statements.append((sql, params))
        if 'form_total' in sql:
            rows = []
            for position, core in enumerate(params['cores'], start=1):
                matches = {
                    'unique': [candidate('40000000001', 'Unique')],
                    'twins': [candidate('40000000002', 'Twins'), candidate('40000000003', 'Twins', 'inactive')],
                    'old': [candidate('40000000010', 'Old', 'inactive')],
                }.get(core, [])
                rows += [{**m, 'position': position, 'total': len(matches), 'form_total': len(matches)}
                         for m in matches]  # fmt: skip
            return Rows(rows)
        if 'LIMIT 5) s' in sql:
            return Rows([{**candidate('40000000009', '=Similar'), 'position': 1}])
        if 'latest_report_year' in sql:
            known = {'40000000001': company('40000000001', 'Unique', **REPORT), '40000000004': company('40000000004', 'Bez'),
                     '40000000010': company('40000000010', 'Old')}  # fmt: skip
            return Rows([known[n] for n in params['numbers'] if n in known])
        if "to_regclass('register_facts')" in sql:
            return Rows([True])
        if 'FROM register_fact_sources' in sql:
            return Rows([FACT_SOURCE])
        if 'FROM register_facts' in sql:
            return Rows([{**fact, 'company_number': '40000000001'} for fact in FACTS])
        if 'source_records' in sql:
            return Rows([{'company_number': '40000000001', 'table_name': 'sanctions',
                          'data': {'list_text': 'OFAC SDN', 'program': 'X', 'entry_date': '2023-02-01'}}])  # fmt: skip
        return Rows([])

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None


def fact(family, **values):
    base = dict.fromkeys(('id', 'record_number', 'subject_name', 'role', 'event_on', 'start_on', 'end_on', 'status',
                          'status_label', 'title', 'amount', 'currency', 'url'))  # fmt: skip
    return {**base, 'source_key': f'x:{family}', 'family': family, 'details': {}, 'in_latest': True, **values}


FACTS = [
    fact('min_wage', start_on=date(2026, 7, 1), end_on=date(2026, 7, 31), event_on=date(2026, 7, 1)),
    fact('min_wage', start_on=date(2026, 3, 1), end_on=date(2026, 3, 31), in_latest=False),
    fact('decisions', event_on=date(2025, 2, 10), amount=Decimal('285000')),
    fact('decisions', event_on=date(2026, 7, 16), amount=Decimal('5000.5')),
]
FACT_SOURCE = {
    'source_key': 'vid:min_wage', 'register': 'vid', 'family': 'min_wage', 'title': 'VID', 'publisher': 'VID',
    'dataset_url': 'https://data.gov.lv/dati/dataset/x', 'licence_id': 'CC0-1.0', 'source_modified_at': None,
    'acquired_at': datetime(2026, 10, 9, tzinfo=UTC), 'published_at': datetime(2026, 10, 9, tzinfo=UTC),
    'row_count': 1, 'labels': {},
}  # fmt: skip


class Rows(list):
    def mappings(self):
        return self

    def scalar(self):
        return self[0] if self else None


SOURCES = [{'name': name, 'url': 'https://data.gov.lv', 'observed_at': '2026-09-20T19:15:12+00:00'}
           for name in ('register', 'financial_statements', 'income_statements', 'sanctions', 'officers')]  # fmt: skip


@pytest.fixture
def fake_database(monkeypatch):
    conn = Connection()
    monkeypatch.setattr(screening, 'engine', lambda: type('Engine', (), {'connect': lambda self: conn})())
    monkeypatch.setattr(screening, 'ready', lambda _conn: AT)
    monkeypatch.setattr(screening, 'snapshot', lambda _conn: {'observed_at': AT, 'sources': SOURCES})
    monkeypatch.setattr(screening, 'discovery_options', lambda: {'default_year': 2025})
    monkeypatch.setattr(screening, 'screen_companies', lambda _conn, numbers: {n: LISTED for n in numbers})
    monkeypatch.setattr(screening, 'checked_sources', lambda _conn: LISTS)
    monkeypatch.setattr(screening, 'state_aid_summary', lambda _conn, numbers: (AID, AID_SOURCE))
    return conn


AID = {'40000000001': {'records': 3, 'amount_eur': 6210.5, 'latest_on': '2026-03-01',
                       'institutions': ['ALTUM', 'LIAA']}}  # fmt: skip
AID_SOURCE = {'title': 'Piešķirtais de minimis atbalsts Latvijā', 'publisher': 'Finanšu ministrija',
              'dataset_url': 'https://data.gov.lv/dati/dataset/x', 'licence_id': 'CC0-1.0',
              'source_modified_at': '2026-10-10T13:20:41+00:00', 'acquired_at': '2026-10-10T13:25:00+00:00',
              'window_start': '2023-01-01', 'latest_assigned_on': '2026-10-10'}  # fmt: skip


LISTED = {
    'counts': {'identifier': 1, 'register_link': 0, 'name': 0, 'hidden': 2},
    'matches': [{
        'level': 'confirmed', 'strength': 'identifier', 'evidence': None,
        'subject': {'role_label': 'Uzņēmums', 'name': 'SIA Unique'},
        'entry': {'name': 'UNIQUE SIA', 'source': 'ofac_sdn', 'regimes': ['RUSSIA-EO14024'],
                  'url': 'https://sanctionssearch.ofac.treas.gov/Details.aspx?id=1'},
    }],
}  # fmt: skip
LISTS = [{'key': 'ofac_sdn', 'short_title': 'OFAC SDN', 'published_at': '2026-10-09T00:00:00+00:00',
          'acquired_at': '2026-10-09T20:00:00+00:00'}]  # fmt: skip


ENTRIES = ['SIA Unique', 'Twins', 'Missing name', '40000000001', 'AB', '40000000004', '40000000008', 'Twins']


def test_screen_resolves_conservatively_with_a_fixed_number_of_statements(fake_database):
    result = screening.screen(ENTRIES)
    items = {item['input']: item for item in result['items']}
    assert [item['input'] for item in result['items']] == ENTRIES[:-1]
    assert items['SIA Unique']['resolution'] == 'name' and items['SIA Unique']['company']['name'] == 'Unique'
    twins = items['Twins']
    assert twins['resolution'] == 'ambiguous' and twins['company'] is None and twins['occurrences'] == 2
    assert [c['registration_number'] for c in twins['candidates']] == ['40000000002', '40000000003']
    assert items['Missing name']['resolution'] == 'not_found' and items['Missing name']['candidates']
    assert items['40000000001']['same_as_line'] == 1
    assert items['AB']['resolution'] == 'invalid' and items['AB']['reason'] == 'short_name'
    assert items['40000000008']['resolution'] == 'not_found' and items['40000000008']['candidates'] == []
    assert result['counts'] == {'resolved': 3, 'ambiguous': 1, 'not_found': 2, 'invalid': 1}
    # Timeout, two name statements, one row statement, one record statement and three official-record
    # statements (availability, facts, sources): no per-entry queries.
    assert len(fake_database.statements) == 8
    rows_sql, rows_params = fake_database.statements[3]
    assert 'ANY(CAST(:numbers AS text[]))' in rows_sql and rows_params == {
        'numbers': ['40000000001', '40000000004', '40000000008'], 'year': 2025}  # fmt: skip
    unique = items['SIA Unique']['company']
    assert unique['financial'] == {'year': 2025, 'report_id': '17', 'period_start': '2025-01-01',
                                   'period_end': '2025-12-31', 'turnover': 0, 'profit_after_tax': -5,
                                   'employees': 0, 'equity': None}  # fmt: skip
    assert unique['sanctions'][0]['list'] == 'OFAC SDN'
    assert items['40000000004']['company']['financial'] is None
    assert items['40000000004']['company']['sanctions'] == []
    assert result['checks'] == {
        'financial': True, 'register': True, 'ur_sanctions': True, 'sanctions_lists': True, 'licences': False,
        'official_records': True, 'state_aid': True,
    }  # fmt: skip
    assert unique['state_aid'] == AID['40000000001'] and items['40000000004']['company']['state_aid'] is None
    assert result['state_aid_source']['licence_id'] == 'CC0-1.0' and 'sha256' not in result['state_aid_source']
    min_wage, decisions = unique['official_records']
    # Only the newest VID list counts as a current minimum-wage listing.
    assert min_wage['family'] == 'min_wage' and min_wage['count'] == 1 and min_wage['latest_on'] == '2026-07-01'
    assert decisions['count'] == 2 and decisions['latest_on'] == '2026-07-16' and decisions['fines_eur'] == 290000.5
    assert screening.official_summary(decisions) == 'PTAC lēmumi (2×, pēdējais 2026-07-16, soda naudas kopā 290000.5 EUR)'
    assert screening.min_wage_period(unique) == '2026-07-01–2026-07-31'
    assert items['40000000004']['company']['official_records'] == []
    assert set(result['official_sources']) == {'vid:min_wage'}
    assert result['sanctions_lists'] == LISTS
    assert unique['sanctions_lists']['counts']['identifier'] == 1
    assert unique['sanctions_lists']['matches'][0]['entry_name'] == 'UNIQUE SIA'
    assert set(result['sources']) == {'register', 'financial_statements', 'income_statements', 'sanctions'}


def test_a_chosen_candidate_is_resolved_as_the_users_choice(fake_database):
    item = screening.screen(['Twins'], 2024, {'Twins': '40000000001'})['items'][0]
    assert item['resolution'] == 'choice' and item['company']['registration_number'] == '40000000001'
    assert not any('form_total' in sql for sql, _ in fake_database.statements)


def test_csv_keeps_unresolved_entries_and_unknown_values_empty(fake_database):
    filename, body = screening.export(ENTRIES)
    assert filename == 'uznemumu-parbaude-2025-dati-2026-09-20.csv' and body.startswith('﻿line,input,')
    rows = list(csv.DictReader(io.StringIO(body.removeprefix('﻿'))))
    assert list(rows[0]) == list(COLUMNS) and len(rows) == 7
    unique, twins, missing, repeat, short, bare, absent = rows
    assert (unique['turnover_eur'], unique['profit_after_tax_eur'], unique['equity_eur']) == ('0', '-5', '')
    assert unique['ur_sanctions_records'] == 'OFAC SDN · X · iekļauts 2023-02-01'
    assert unique['ur_sanctions_source_file_date'] == '2026-09-20' and unique['profile_path'] == '/company/40000000001'
    assert unique['sanctions_list_matches'] == 'ofac_sdn: UNIQUE SIA · Uzņēmums SIA Unique · atbilst identifikators'
    assert unique['sanctions_lists_checked'] == 'OFAC SDN 2026-10-09'
    assert unique['state_aid'] == 'De minimis atbalsts (3×, kopā 6210.5 EUR, pēdējais 2026-03-01; ALTUM, LIAA)'
    assert unique['state_aid_source_date'] == '2026-10-10' and rows[5]['state_aid'] == ''
    assert bare['state_aid_source_date'] == '2026-10-10' and absent['state_aid_source_date'] == ''
    assert twins['sanctions_list_matches'] == twins['sanctions_lists_checked'] == ''
    assert twins['resolution'] == 'ambiguous' and twins['registration_number'] == ''
    assert twins['candidates'] == '40000000002 SIA "Twins" (aktīvs); 40000000003 SIA "Twins" (neaktīvs)'
    assert missing['candidates'] == '40000000009 SIA "=Similar" (aktīvs)'
    assert repeat['same_as_line'] == '1' and short['resolution'] == 'invalid'
    assert bare['report_id'] == bare['turnover_eur'] == bare['ur_sanctions_records'] == bare['vat_status'] == ''
    assert bare['reporting_year'] == '2025' and absent['reporting_year'] == '' and absent['snapshot_date'] == '2026-09-20'


def test_formula_like_inputs_are_defused_in_csv(fake_database):
    _, body = screening.export(['=HYPERLINK("x")'])
    assert "'=HYPERLINK" in body


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv('ATLAS_PUBLIC_MODE', 'false')
    return TestClient(api.app)


def test_endpoint_rejects_more_than_fifty_companies_before_database_access(monkeypatch, client):
    monkeypatch.setattr(screening, 'engine', lambda: pytest.fail('database opened'))
    response = client.post('/api/v1/screening', json={'lines': [str(40000000000 + i) for i in range(51)]})
    assert response.status_code == 422 and 'līdz 50 uzņēmumiem' in response.json()['detail']


@pytest.mark.parametrize('body', [{'lines': 'abc'}, {'lines': ['a'], 'year': 1800},
                                  {'lines': ['a'], 'choices': {'a': '123'}}, {'lines': ['x'] * 501}])  # fmt: skip
def test_endpoint_validates_the_request(monkeypatch, client, body):
    monkeypatch.setattr(screening, 'screen', lambda *args: pytest.fail('screen called'))
    assert client.post('/api/v1/screening', json=body).status_code == 422


def test_endpoints_forward_the_request(monkeypatch, client):
    seen = []
    monkeypatch.setattr(screening, 'screen', lambda *args: seen.append(args) or {'items': []})
    monkeypatch.setattr(screening, 'export', lambda *args: ('uznemumu-parbaude-2025-dati-2026-09-20.csv', '﻿a\r\n'))
    body = {'lines': ['Testtel'], 'year': 2024, 'choices': {'Testtel': '40003900010'}}
    assert client.post('/api/v1/screening', json=body).json() == {'items': []}
    assert seen == [(['Testtel'], 2024, {'Testtel': '40003900010'})]
    response = client.post('/api/v1/screening.csv', json=body)
    assert response.status_code == 200 and response.headers['content-type'] == 'text/csv; charset=utf-8'
    assert response.headers['cache-control'] == 'no-store'
    assert 'filename="uznemumu-parbaude-2025-dati-2026-09-20.csv"' in response.headers['content-disposition']
    assert response.content.startswith(b'\xef\xbb\xbfa')


def test_endpoint_is_unavailable_while_publication_is_disabled(monkeypatch):
    monkeypatch.setenv('ATLAS_PUBLIC_MODE', 'true')
    monkeypatch.delenv('ATLAS_PUBLIC_LAUNCH_APPROVED', raising=False)
    response = TestClient(api.app).post('/api/v1/screening', json={'lines': ['private-query']})
    assert response.status_code == 503 and 'private-query' not in response.text


@integration
def test_real_snapshot_resolution_and_key_parity():
    from sqlalchemy import text

    from atlas.db import engine

    result = screening.screen(['LV40003900008', 'Paraugenergo AS', 'Testa Avio Corporation', 'SIA PARAUGFIRMA'])
    first, by_name, unquoted, ambiguous = result['items']
    assert first['company']['registration_number'] == '40003900008'
    assert by_name['company']['registration_number'] == '40003900008' and by_name['same_as_line'] == 1
    assert unquoted['resolution'] == 'name'
    assert ambiguous['resolution'] in ('name', 'ambiguous')
    with engine().connect() as conn:
        rows = conn.execute(
            text(f'''SELECT c.search_name, {screening.CORE_KEY} AS core, {screening.FULL_KEY} AS full
                FROM companies c WHERE c.search_name ~ '[^a-z0-9 ]' LIMIT 2000'''),
            screening._key_params(),
        ).mappings()
        for row in rows:
            folded = row['search_name'].translate(screening.QUOTE_MAP)
            quoted = re.search(screening.QUOTED_PATTERN, folded)
            assert row['core'] == name_key(quoted.group(1) if quoted else folded)
            assert row['full'] == name_key(folded)



def test_a_lone_inactive_exact_match_asks_when_active_namesakes_exist(fake_database):
    item = screening.screen(['Old'])['items'][0]
    assert item['resolution'] == 'ambiguous' and item['inactive_exact'] is True
    assert [c['registration_number'] for c in item['candidates']] == ['40000000010', '40000000009']
    assert item['company'] is None


def test_a_lone_inactive_exact_match_resolves_without_active_alternatives(fake_database, monkeypatch):
    original = fake_database.execute

    def execute(statement, params=None):
        if 'LIMIT 5) s' in str(statement):
            return Rows([{**candidate('40000000011', 'Old Two', 'inactive'), 'position': 1}])
        return original(statement, params)

    monkeypatch.setattr(fake_database, 'execute', execute)
    item = screening.screen(['Old'])['items'][0]
    assert item['resolution'] == 'name' and item['inactive_exact'] is False
