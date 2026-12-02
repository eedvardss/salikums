import os

import pytest
from fastapi.testclient import TestClient

from atlas.api import app

client=TestClient(app)

def test_query_validation():
    assert client.get('/api/v1/companies?limit=1000').status_code==422
    assert client.get('/api/v1/companies?q='+('a'*201)).status_code==422

def test_empty_search_does_not_require_database():
    assert client.get('/api/v1/companies?q=').json()=={"items":[],"total":0,"limit":20,"offset":0,"match":"exact"}

def test_industry_and_address_routes_validate_before_data_access():
    assert client.get('/api/v1/companies/40003900010/competitors?year=2025&scope=anything').status_code == 422
    assert client.get('/api/v1/companies/40003900010/competitors?year=2025&sort=anything').status_code == 422
    assert client.get('/api/v1/companies/40003900010/competitors?year=2025&offset=-1').status_code == 422
    assert client.get('/api/v1/companies/invalid/competitors?year=2025').status_code == 422
    assert client.get('/api/v1/companies/invalid/address').status_code == 422
    assert client.get('/api/v1/companies/40003900010/address?limit=51').status_code == 422
    assert client.get('/api/v1/companies/40003900010/address?offset=-1').status_code == 422

@pytest.mark.parametrize('path', [
    '/api/v1/companies?q=private-query', '/api/v1/companies/40003900010',
    '/api/v1/companies/40003900010/relationships?depth=4',
    '/api/v1/companies/40003900010/address',
    '/api/v1/companies/40003900010/competitors?year=2025',
    '/api/v1/sources', '/api/v1/discovery/options', '/api/v1/discovery',
    '/api/v1/funding', '/api/v1/funding/missing', '/api/v1/procurement?q=private-query',
    '/api/v1/people?q=private-query', '/api/v1/person-directory?q=private-query',
    '/api/v1/professionals?q=private-query',
])
def test_public_release_disabled_returns_unavailable_without_database(monkeypatch,path):
    monkeypatch.setenv('ATLAS_PUBLIC_MODE','true')
    monkeypatch.delenv('ATLAS_PUBLIC_LAUNCH_APPROVED',raising=False)
    response=client.get(path)
    assert response.status_code == 503
    assert response.headers['cache-control'] == 'no-store'
    assert 'private-query' not in response.text and '40003900010' not in response.text

@pytest.mark.skipif(not os.environ.get('ATLAS_INTEGRATION'),reason='Requires imported local PostgreSQL snapshot')
def test_real_search_detail_graph_and_export():
    response=client.get('/api/v1/companies?q=paraugfirma'); assert response.status_code==200
    assert response.json()['items'][0]['registration_number']=='40103900008'
    assert client.get('/api/v1/companies?q=40003900037').json()['items'][0]['registration_number']=='40003900037'
    data=client.get('/api/v1/companies/40103900008').json()
    year=next(r for r in data['financials'] if r['year']==2025 and r['type']=='UGP')
    assert year['profit']==100973 and year['turnover']==1221109
    assert year['employees']==27
    assert data['taxes'][0]['total_paid']==482280
    body=str(data)
    assert 'birth_date' not in body and 'latvian_identity_number' not in body
    graph=client.get('/api/v1/companies/40103900008/relationships').json()
    assert graph['edges'] and graph['nodes']
    export=client.get('/api/v1/companies/40103900008/financials.csv')
    assert export.status_code==200 and 'filename="40103900008-financials.csv"' in export.headers['content-disposition']
    assert export.text.count('\n')==1+len(data['financials'])  # the CSV loader returns the profile's reports
    assert client.get('/api/v1/companies/00000000000/financials.csv').status_code==404
    assert client.get('/api/v1/companies/40103900008',headers={'Accept-Encoding':'gzip'}).headers['content-encoding']=='gzip'
    assert client.get('/api/v1/companies/00000000000').status_code==404
    wildcard=client.get('/api/v1/companies?q=%25').json()
    assert all('%' in item['name'] for item in wildcard['items'])
    assert wildcard['total'] < 100
    assert data['vat']['active'] is True
    assert len(data['people']['groups']) == 1
    assert data['people']['groups'][0]['name'] == 'Pēteris Testiņš'
    assert len(data['people']['groups'][0]['roles']) == 3
    assert all(node['label'] == 'Pēteris Testiņš' for node in graph['nodes'] if node['type'] == 'person')


def test_company_subroutes_accept_every_stored_number_form_and_only_ascii_digits(monkeypatch):
    """9-digit register numbers (e.g. 000900046, the register's older entries) reach every
    company sub-route; digits of other scripts are refused before any data access (REG-8, REG-12)."""
    from atlas import api
    from atlas.companies import register_facts
    from atlas.funding import deminimis, lad_support
    from atlas.jobs import vacancies
    from atlas.registers import environment, licences

    monkeypatch.setenv('ATLAS_PUBLIC_MODE', 'false')
    seen = []
    for module, name in ((licences, 'company_licences'), (lad_support, 'company_support'),
                         (environment, 'company_environment'), (deminimis, 'company_aid'),
                         (register_facts, 'company_records'), (vacancies, 'company_vacancies')):  # fmt: skip
        monkeypatch.setattr(module, name, lambda number, *args: seen.append(number) or {'registration_number': number})
    monkeypatch.setattr(api, 'get_company_address', lambda number, *args: seen.append(number) or {})
    paths = ('licences', 'rural-support', 'environment', 'state-aid', 'records', 'vacancies')
    for path in paths:
        assert client.get(f'/api/v1/companies/000900046/{path}').status_code == 200, path
        assert client.get(f'/api/v1/companies/{chr(0x664) * 11}/{path}').status_code == 422, path
    assert seen == ['000900046'] * len(paths)
    assert client.get('/api/v1/companies/000900046/address').status_code == 200  # validated in address_context
