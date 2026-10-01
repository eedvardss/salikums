import json

import pytest

from atlas import map_property_index as index
from atlas import map_property_layers as layers


@pytest.fixture(autouse=True)
def index_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(index, 'ROOT', tmp_path)


def feature(id, lng=24.30556, lat=56.88091, date='2024-01-01'):
    return {'type': 'Feature', 'id': str(id), 'geometry': {'type': 'Point', 'coordinates': [lng, lat]},
            'properties': {'id': str(id), 'transactionDate': date}}


def test_local_spatial_queries_new_viewports_and_exact_boundary():
    index.publish('landTransactions', [[feature(1), feature(2, lng=24.31), feature(3, lng=24.305559999)]], {'name': 'VZD'})
    found, source = index.read('landTransactions', (24.30556, 56.88, 24.32, 56.89), 500)
    assert [x['id'] for x in found] == ['1', '2']
    second, _ = index.read('landTransactions', (24.309, 56.88, 24.32, 56.89), 500)
    assert [x['id'] for x in second] == ['2']
    assert source['delivery'] == 'local-spatial-index'
    assert source['fetchedAt'] and source['indexedAt']


def test_sorting_and_limit_remain_explicit():
    index.publish('landTransactions', [[feature(1), feature(2, date='2025-01-01'), feature(3)]], {})
    found, _ = index.read('landTransactions', (24, 56, 25, 57), 1)
    assert len(found) == 2  # caller needs the extra row to truthfully expose limited
    assert found[0]['id'] == '2'


def test_failed_rebuild_keeps_complete_old_snapshot():
    index.publish('newBuildings', [[feature('old')]], {})
    def failed():
        yield [feature('replacement')]
        raise TimeoutError('failed second page')
    with pytest.raises(TimeoutError):
        index.publish('newBuildings', failed(), {})
    found, _ = index.read('newBuildings', (24, 56, 25, 57), 500)
    assert found[0]['id'] == 'old'
    assert not list(index.ROOT.glob('*.tmp'))


def test_full_national_counts_from_index_not_limited_detail():
    index.publish('newBuildings', [[feature(i) for i in range(601)], [feature(700, lng=25)]], {})
    rows, _ = index.read('newBuildings', (24, 56, 25, 57), 1, (.25, .15))
    assert sum(row['count'] for row in rows) == 602
    assert len(rows) == 2


def test_bad_geometry_and_resource_budget_never_publish(monkeypatch):
    with pytest.raises(ValueError):
        index.publish('newBuildings', [[feature(1, lng=float('nan'))]], {})
    monkeypatch.setattr(index, 'MAX_ROWS', 1)
    with pytest.raises(ValueError):
        index.publish('newBuildings', [[feature(1), feature(2)]], {})
    assert index.read('newBuildings', (24, 56, 25, 57), 500) is None


def test_unknown_kind_cannot_write_paths():
    with pytest.raises(ValueError):
        index.publish('../secrets', [], {})


def test_keyset_paging_does_not_drop_shared_coordinate_identity(monkeypatch):
    records = [{'_id': i, layers._LNG: 24, layers._LAT: 57} for i in range(1, 2000)]
    queries = []
    pages = [records + [dict(records[-1])], [records[-1], dict(records[-1]), {'_id': 2000, layers._LNG: 24, layers._LAT: 57}], []]
    def fetch(query, *args, **kwargs):
        queries.append(query)
        return pages.pop(0)
    monkeypatch.setattr(layers, '_fetch_sql', fetch)
    result = list(layers._snapshot_pages('newBuildings'))
    assert len(result) == 2
    assert sum(map(len, result)) == 2001
    assert '"_id" > 1998' in queries[1]


def test_snapshot_endpoint_avoids_remote_fetch_even_on_new_bounds(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    index.publish('newBuildings', [[feature(1)]], {'name': 'BIS'})
    monkeypatch.setattr(layers, '_fetch', lambda *a: pytest.fail('network on local indexed viewport'))
    monkeypatch.setattr(layers, '_fetch_sql', lambda *a, **kw: pytest.fail('network on local indexed overview'))
    app = FastAPI()
    app.include_router(layers.router)
    client = TestClient(app)
    for bbox in ['24.3,56.88,24.31,56.89', '24.2,56.8,24.4,56.95']:
        response = client.get('/api/v1/map/property-layers/newBuildings', params={'bbox': bbox, 'zoom': 16})
        assert response.status_code == 200 and len(response.json()['features']) == 1
        assert response.json()['source']['delivery'] == 'local-spatial-index'
    response = client.get('/api/v1/map/property-layers/newBuildings', params={'bbox': '20,55,29,59', 'zoom': 6})
    assert response.json()['total'] == 1
