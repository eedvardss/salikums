import os
import pytest
from fastapi.testclient import TestClient
from atlas.api import app
from atlas.people import person_reference
from atlas.person_lookup import parse_reference, PersonNotFound
from atlas.person_service import person_spellings, public_role

client = TestClient(app)


@pytest.mark.skipif(not os.environ.get('ATLAS_INTEGRATION'), reason='Requires imported local PostgreSQL snapshot')
def test_source_enrichment_keeps_company_history_separate_from_person_relationships():
    company = client.get('/api/v1/companies/40002900001').json()
    reference = company['people']['groups'][0]['person_ref']
    response = client.get(f'/api/v1/people/{reference}')
    assert response.status_code == 200
    person = response.json()
    assert person['company_count'] == 1 and person['role_count'] == 3
    association = person['associations'][0]
    member = next(r for r in association['roles'] if r['source_kind'] == 'members')
    assert member['ownership_percent'] == 100
    assert member['effective_from'] == '2016-02-12'
    assert member['registered_on'] == '2016-02-17'
    company_member = next(r for r in company['people']['groups'][0]['roles'] if r['source_kind'] == 'members')
    assert company_member['ownership_percent'] == member['ownership_percent']
    assert company_member['effective_from'] == member['effective_from']
    assert association['history']['former_name_count'] == 1
    assert association['history']['former_names'][0]['until'] == '2005-04-05'
    assert association['history']['reorganization_count'] == 1
    assert association['history']['reorganizations'][0]['source_company_number'] == '42803900001'
    # Corporate predecessors must not become additional personal affiliations.
    assert [a['company']['registration_number'] for a in person['associations']] == ['40002900001']


def test_reference_is_a_source_anchor_and_rejects_non_people():
    assert person_reference('officers', '40103900008', {'id': 1, 'name': 'Pēteris Testiņš', 'entity_type': 'NATURAL_PERSON'}) == 'officers:40103900008:1'
    for entity_type in ['LEGAL_ENTITY', 'FOREIGN_ENTITY', 'JOINT_OWNERS', 'DEPOSITORY', None]:
        assert person_reference('members', '40103900008', {'id': 1, 'name': 'Pēteris Testiņš', 'entity_type': entity_type}) is None
    assert person_reference('officers', '40103900008', {'id': 1, 'name': '', 'entity_type': 'NATURAL_PERSON'}) is None
    assert parse_reference('beneficial_owners:40103900008:123') == ('beneficial_owners', '40103900008', '123')
    for ref in ['anything', 'officers:wrong:1', 'members:40103900008:1 OR 1=1', 'companies:40103900008:1']:
        with pytest.raises(PersonNotFound): parse_reference(ref)


def test_names_use_structured_evidence_and_keep_accents():
    seed = {'entity_type': 'NATURAL_PERSON', 'name': 'Testiņš Pēteris'}
    structured = [{'forename': 'Raivo', 'surname': 'Pede'}]
    assert person_spellings(seed, structured) == ('Pēteris Testiņš', ['pede raivo', 'peteris testins'])
    # Without structured evidence we do not guess whether the surname comes first.
    assert person_spellings(seed, []) == ('Testiņš Pēteris', ['pede raivo'])
    assert person_spellings({'forename': 'Anna', 'surname': 'Paraudziņa'}, [])[1] == ['anna paraudziņa', 'paraudziņa anna']
    assert 'anna paraudzina' not in person_spellings({'forename': 'Anna', 'surname': 'Paraudziņa'}, [])[1]


def test_only_public_business_fields_are_exposed_and_zero_is_kept():
    role = public_role('members', {'id': 1, 'name': 'Pēteris Testiņš', 'entity_type': 'NATURAL_PERSON',
        'number_of_shares': 0, 'share_nominal_value': 0, 'birth_date': 'PRIVATE',
        'latvian_identity_number_masked': 'PRIVATE', 'email': 'PRIVATE', 'phone': 'PRIVATE'}, {})
    assert role['shares'] == 0 and role['nominal_value'] == 0
    assert 'PRIVATE' not in str(role)


def test_bad_reference_and_pagination_are_rejected_without_database():
    assert client.get('/api/v1/people/invalid').status_code == 404
    assert client.get('/api/v1/people/officers:40103900008:1?limit=1000').status_code == 422
    assert client.get('/api/v1/people/officers:40103900008:1?offset=-1').status_code == 422


@pytest.mark.skipif(not os.environ.get('ATLAS_INTEGRATION'), reason='Requires imported local PostgreSQL snapshot')
def test_real_person_overview_evidence_matches_pagination_and_graph_links():
    company = client.get('/api/v1/companies/40103900008').json()
    reference = company['people']['groups'][0]['person_ref']
    assert reference.startswith('beneficial_owners:40103900008:')
    response = client.get(f'/api/v1/people/{reference}?limit=1')
    assert response.status_code == 200, response.text
    person = response.json()
    assert person['name'] == 'Pēteris Testiņš' and person['match_method'] == 'name_mask'
    assert person['origin_company']['registration_number'] == '40103900008'
    assert person['associations'][0]['is_origin']
    assert len(person['associations'][0]['roles']) == 3
    assert person['company_count'] == 7 and person['role_count'] == 13
    assert person['candidates']['total'] == 0
    assert person['sources'] and person['snapshot_at']
    assert all(key not in response.text for key in ['birth_date', 'identity_number', 'personal_code'])
    if person['company_count'] > 1:
        page = client.get(f'/api/v1/people/{reference}?limit=1&offset=1').json()
        assert page['associations'][0]['company']['registration_number'] != '40103900008'
        assert page['company_count'] == person['company_count']
    graph = client.get('/api/v1/companies/40103900008/relationships').json()
    assert all(node['person_ref'] for node in graph['nodes'] if node['type'] == 'person')
    assert client.get('/api/v1/people/officers:40103900008:nonexistent').status_code == 404


@pytest.mark.skipif(not os.environ.get('ATLAS_INTEGRATION'), reason='Requires imported local PostgreSQL snapshot')
def test_common_name_does_not_collect_every_namesake_and_candidates_are_separate():
    from sqlalchemy import text
    from atlas.db import engine
    with engine().connect() as conn:
        stats = conn.execute(text("""SELECT count(*) AS roles,count(DISTINCT company_number) AS companies,
            count(DISTINCT masked_code) AS discriminators,count(DISTINCT resolved_ref) AS groups
            FROM atlas_private.person_evidence WHERE name_keys && ARRAY['jānis paraudziņš','paraudziņš jānis']""")).mappings().one()
        ref = conn.execute(text("""SELECT resolved_ref FROM atlas_private.person_evidence
            WHERE name_keys && ARRAY['jānis paraudziņš','paraudziņš jānis'] AND match_method='name_mask'
            GROUP BY resolved_ref ORDER BY count(DISTINCT company_number) DESC,resolved_ref LIMIT 1""")).scalar_one()
    assert stats['roles'] == 290 and stats['companies'] == 151 and stats['discriminators'] == 79
    assert stats['groups'] >= 79
    response = client.get(f'/api/v1/people/{ref}')
    assert response.status_code == 200
    result = response.json()
    assert result['match_method'] == 'name_mask'
    assert 1 <= result['company_count'] < 151
    assert result['role_count'] < 290
    assert result['candidates']['total'] == 10
    for candidate in result['candidates']['items']:
        other = client.get(f'/api/v1/people/{candidate["reference"]}').json()
        assert other['match_method'] == 'source_record'
        assert other['role_count'] == 1 and other['company_count'] == 1
    all_company_ids = {a['company']['registration_number'] for a in result['associations']}
    assert len(all_company_ids) <= result['company_count']
    assert not any(field in response.text for field in ('birth_date','birth_month','masked_code','identity_number','name_keys'))


@pytest.mark.skipif(not os.environ.get('ATLAS_INTEGRATION'), reason='Requires imported local PostgreSQL snapshot')
def test_company_graph_groups_use_the_same_resolution_and_keep_every_role():
    data = client.get('/api/v1/companies/40103900008').json()
    graph = client.get('/api/v1/companies/40103900008/relationships').json()
    people = [node for node in graph['nodes'] if node['type']=='person']
    assert len(people) == len(data['people']['groups']) == 1
    assert len(graph['edges']) == 3
    assert {edge['source'] for edge in graph['edges']} == {people[0]['id']}
    linked = client.get('/api/v1/people/'+people[0]['person_ref']).json()
    assert linked['company_count'] == 7 and linked['role_count'] == 13
