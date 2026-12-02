import os
import unicodedata
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from atlas import person_search, services
from atlas.api import app
from atlas.db import engine

client = TestClient(app)
integration = pytest.mark.skipif(not os.environ.get('ATLAS_INTEGRATION'), reason='Requires imported local PostgreSQL snapshot')
PRIVATE_FIELDS = {'masked_code', 'birth_month', 'birth_date', 'name_keys', 'resolution_reason', 'resolver_version', 'source_name'}
ITEM_FIELDS = {'reference', 'name', 'match_method', 'company_count', 'role_count', 'role_kinds', 'companies'}


def test_empty_and_short_queries_do_not_connect(monkeypatch):
    def no_database():
        pytest.fail('Short person searches must not query PostgreSQL')
    monkeypatch.setattr(person_search, 'engine', no_database)
    # 'a a', 'a e', '. .': three characters, yet no word that narrows the roster.
    for query in ('', ' ', 'a', 'ab', '  ab  ', 'a a', 'a e', '. .', 'ab c', '\u0301\u0301\u0301'):
        assert services.search_people(query) == {'items': [], 'total': 0, 'limit': 20, 'offset': 0}
        response = client.get('/api/v1/people', params={'q': query})
        assert response.status_code == 200 and response.json()['items'] == []


@pytest.mark.parametrize('params', [{'q': 'a' * 201}, {'limit': 0}, {'limit': 51}, {'offset': -1}, {'offset': 10001}])
def test_invalid_search_parameters_are_rejected(params):
    assert client.get('/api/v1/people', params=params).status_code == 422


def test_rest_and_mcp_response_models_drop_private_fields(monkeypatch):
    item = {'reference': 'officers:40103900008:1', 'name': 'Example Person',
            'match_method': 'source_record', 'company_count': 1, 'role_count': 1,
            'role_kinds': ['officers'], 'companies': [
                {'registration_number': '40103900008', 'name': 'PARAUGFIRMA', 'masked_code': 'PRIVATE'}],
            **{field: 'PRIVATE' for field in PRIVATE_FIELDS}}
    monkeypatch.setattr(services, 'search_people', lambda *args: {
        'items': [item], 'total': 1, 'limit': 20, 'offset': 0, 'private': 'PRIVATE'})
    response = client.get('/api/v1/people?q=example')
    assert response.status_code == 200 and 'PRIVATE' not in response.text
    assert set(response.json()['items'][0]) == ITEM_FIELDS
    pytest.importorskip('mcp')
    from atlas.mcp_server import search_people
    assert 'PRIVATE' not in search_people('example').model_dump_json()


@integration
def test_real_person_discovery_counts_all_roles_and_opens_same_profile():
    results = [client.get('/api/v1/people', params={'q': query}).json()
               for query in ('Pēteris Testiņš', 'testiņš PĒTERIS', '  Raivo   Pede  ')]
    assert results[0] == results[1] == results[2]
    assert results[0]['total'] == 1
    item = results[0]['items'][0]
    assert item['name'] == 'Pēteris Testiņš' and item['match_method'] == 'name_mask'
    assert item['company_count'] == 7 and item['role_count'] == 13
    assert item['role_kinds'] == ['beneficial_owners', 'members', 'officers']
    assert len(item['companies']) == 3
    assert len({c['registration_number'] for c in item['companies']}) == 3
    assert set(item) == ITEM_FIELDS
    assert all(set(c) == {'registration_number', 'name'} for c in item['companies'])
    overview = client.get('/api/v1/people/' + item['reference']).json()
    assert overview['company_count'] == item['company_count']
    assert overview['role_count'] == item['role_count']


@integration
def test_namesakes_accents_token_order_and_pagination():
    first = client.get('/api/v1/people', params={'q': 'Jānis Paraudziņš', 'limit': 50}).json()
    assert first['total'] >= 79
    for query in ('janis paraudzins', 'PARAUDZINS JANIS', unicodedata.normalize('NFD', 'Jānis Paraudziņš')):
        assert client.get('/api/v1/people', params={'q': query, 'limit': 50}).json() == first
    second = client.get('/api/v1/people', params={'q': 'janis paraudzins', 'limit': 50, 'offset': 50}).json()
    refs = [item['reference'] for item in first['items'] + second['items']]
    assert len(refs) == len(set(refs))
    assert all(item['company_count'] < 151 and item['role_count'] < 290 for item in first['items'])
    assert second['total'] == first['total']
    # Exact full names must precede longer containing variants, without filtering
    # those variants out or merging the many distinct Jānis Paraudziņš records.
    names = [item['name'] for item in first['items'] + second['items']]
    assert names[0] == 'Jānis Paraudziņš'
    assert 'Paraudziņš Jānis Egils' in names
    assert max(i for i, name in enumerate(names) if name == 'Jānis Paraudziņš') < names.index('Paraudziņš Jānis Egils')
    empty = client.get('/api/v1/people', params={'q': 'janis paraudzins', 'offset': 10000}).json()
    assert empty['total'] == first['total'] and empty['items'] == []


@integration
@pytest.mark.parametrize('query', ['%%%', '___', "%' OR 1=1 --", '\\\\\\'])
def test_search_metacharacters_are_literal(query):
    response = client.get('/api/v1/people', params={'q': query})
    assert response.status_code == 200
    assert response.json()['total'] == 0


@integration
def test_matched_spelling_does_not_filter_other_evidence_in_group(monkeypatch):
    # Transaction-only evidence fixture, always rolled back. Two spellings belong
    # to one existing resolver group; another identical name is a separate group.
    with engine().connect() as conn:
        transaction = conn.begin()
        try:
            records = [
                ('test-person-search-a', 'test-person-search-a', 'Testa Ābele', 'officers', '40103900008'),
                ('test-person-search-b', 'test-person-search-a', 'Testa Othername', 'members', '40008900004'),
                ('test-person-search-c', 'test-person-search-c', 'Testa Ābele', 'beneficial_owners', '40103900008'),
            ]
            for reference, group, name, kind, company in records:
                conn.execute(text('''INSERT INTO atlas_private.person_evidence
                    (reference,resolved_ref,display_name,table_name,company_number,source_id,source_name,
                     forename,surname,invalid_evidence,name_keys,match_method,resolution_reason,resolver_version)
                    VALUES (:reference,:group,:name,:kind,:company,'test','test','test','test',false,
                            ARRAY['test'],'source_record','test','test')'''),
                    {'reference': reference, 'group': group, 'name': name, 'kind': kind, 'company': company})
            class ExistingConnection:
                @contextmanager
                def connect(self):
                    yield conn
            monkeypatch.setattr(person_search, 'engine', lambda: ExistingConnection())
            result = services.search_people('Testa Abele')
            assert result['total'] == 2
            groups = {item['reference']: item for item in result['items']}
            merged = groups['test-person-search-a']
            assert merged['company_count'] == 2 and merged['role_count'] == 2
            assert merged['role_kinds'] == ['members', 'officers']
            assert len(merged['companies']) == 2
            assert groups['test-person-search-c']['role_count'] == 1
        finally:
            transaction.rollback()


@integration
def test_search_names_match_a_full_rebuild_from_published_evidence():
    # Built with person_evidence and kept in step by triggers: never stale.
    rebuilt = person_search.search_names_sql('atlas_private.person_evidence')
    with engine().connect() as conn:
        for left, right in ((person_search.SEARCH_NAMES, f'({rebuilt}) rebuilt'),
                            (f'({rebuilt}) rebuilt', person_search.SEARCH_NAMES)):
            assert conn.execute(text(f'''SELECT count(*) FROM (
                SELECT resolved_ref,search_name,name,sort_name FROM {left}
                EXCEPT ALL SELECT resolved_ref,search_name,name,sort_name FROM {right}) diff''')).scalar_one() == 0


@integration
def test_evidence_edits_refresh_search_names_in_the_same_transaction(monkeypatch):
    # Rights-request deletions and label backfills edit published evidence in place.
    with engine().connect() as conn:
        transaction = conn.begin()
        try:
            for reference, name in (('test-search-names-a', 'Triggertest Ābele'), ('test-search-names-b', 'Triggertest Zzz')):
                conn.execute(text('''INSERT INTO atlas_private.person_evidence
                    (reference,resolved_ref,display_name,table_name,company_number,source_id,source_name,
                     forename,surname,invalid_evidence,name_keys,match_method,resolution_reason,resolver_version)
                    VALUES (:reference,'test-search-names-a',:name,'officers','40103900008','test','test','test',
                            'test',false,ARRAY['test'],'source_record','test','test')'''),
                    {'reference': reference, 'name': name})
            class ExistingConnection:
                @contextmanager
                def connect(self):
                    yield conn
            monkeypatch.setattr(person_search, 'engine', lambda: ExistingConnection())
            # Either spelling finds the group, which shows its whole-group name.
            for query in ('Triggertest Abele', 'triggertest zzz'):
                result = services.search_people(query)
                assert result['total'] == 1 and result['items'][0]['name'] == 'Triggertest Zzz'
                assert result['items'][0]['role_count'] == 2
            conn.execute(text("UPDATE atlas_private.person_evidence SET display_name='Triggertest Renamed' WHERE reference='test-search-names-b'"))
            assert services.search_people('Triggertest Zzz')['total'] == 0
            assert services.search_people('Triggertest')['items'][0]['name'] == 'Triggertest Renamed'
            conn.execute(text("DELETE FROM atlas_private.person_evidence WHERE reference LIKE 'test-search-names-%'"))
            assert services.search_people('Triggertest')['total'] == 0
            assert conn.execute(text("SELECT count(*) FROM atlas_private.person_search_names WHERE resolved_ref='test-search-names-a'")).scalar_one() == 0
        finally:
            transaction.rollback()
