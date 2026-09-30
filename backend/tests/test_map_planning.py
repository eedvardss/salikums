from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import math
import time
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from atlas import map_planning as planning


@pytest.fixture(autouse=True)
def clear_cache():
    planning._CACHE.clear()
    planning._FLIGHTS.clear()


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(planning.router)
    return TestClient(app)


def png(size=(256, 256)):
    out = BytesIO()
    Image.new('RGBA', size, (10, 20, 30, 255)).save(out, 'PNG')
    return out.getvalue()


def riga(z):
    return z, int((24.12 + 180) / 360 * 2**z), int((1 - math.asinh(math.tan(math.radians(56.95))) / math.pi) / 2 * 2**z)


@pytest.mark.parametrize('kind', ['restrictions', 'specialConditions', 'riskZones', 'localPlans', 'detailedPlans'])
def test_overview_has_fixed_style_no_scale_suppression_and_correct_filter(kind, monkeypatch):
    urls = []
    monkeypatch.setattr(planning, '_download', lambda url: urls.append(url) or png())
    planning._tile(kind, *riga(6))
    parsed = urlparse(urls[0]); query = parse_qs(parsed.query)
    assert parsed.netloc == 'geo-dpps.viss.gov.lv'
    layer, cql, color = planning._LAYERS[kind]
    assert query['LAYERS'] == [layer]
    assert '<Name>' + layer + '</Name>' in query['SLD_BODY'][0]
    assert color in query['SLD_BODY'][0]
    assert 'ScaleDenominator' not in query['SLD_BODY'][0]
    assert 'Geometry' not in query['SLD_BODY'][0]  # No invented geometry transforms.
    assert query['WIDTH'] == query['HEIGHT'] == ['256']
    assert query.get('CQL_FILTER') == ([cql] if cql else None)
    assert query['SRS'] == ['EPSG:900913']


def test_close_view_preserves_original_provider_style_and_zoning_all_scales(monkeypatch):
    urls = []
    monkeypatch.setattr(planning, '_download', lambda url: urls.append(url) or png())
    planning._tile('localPlans', *riga(13))
    planning._tile('zoning', *riga(6))
    for url in urls:
        assert 'SLD_BODY' not in parse_qs(urlparse(url).query)
    assert parse_qs(urlparse(urls[0]).query)['CQL_FILTER'] == ["kods='40603'"]


def test_tile_cache_and_bounds(client, monkeypatch):
    calls = []
    monkeypatch.setattr(planning, '_download', lambda url: calls.append(url) or png())
    path = '/api/v1/map/planning/restrictions/' + '/'.join(map(str, riga(6))) + '.png'
    first, second = client.get(path), client.get(path)
    assert first.status_code == second.status_code == 200 and first.content == second.content
    assert len(calls) == 1 and first.headers['cache-control'] == 'public, max-age=900'
    for part in ['unknown/6/1/1', 'restrictions/3/1/1', 'restrictions/21/1/1', 'restrictions/6/-1/1', 'restrictions/6/64/1']:
        assert client.get('/api/v1/map/planning/' + part + '.png').status_code in (400, 404)
    assert len(calls) == 1


def test_outside_latvia_locally_transparent(monkeypatch):
    monkeypatch.setattr(planning, '_download', lambda url: pytest.fail('unexpected remote query'))
    image = Image.open(BytesIO(planning._tile('riskZones', 6, 0, 0)))
    assert image.size == (256, 256) and image.getchannel('A').getbbox() is None


@pytest.mark.parametrize('data', [b'<ServiceException>Error</ServiceException>', png((512, 512)), png()[:-20]])
def test_bad_source_images_not_cached(client, monkeypatch, data):
    monkeypatch.setattr(planning, '_download', lambda url: data)
    path = '/api/v1/map/planning/restrictions/' + '/'.join(map(str, riga(6))) + '.png'
    assert client.get(path).status_code == 502
    assert not planning._CACHE and not planning._FLIGHTS


def test_singleflight_and_retry():
    calls = []
    def load():
        calls.append(1)
        time.sleep(0.04)
        return b'result'
    with ThreadPoolExecutor(max_workers=4) as executor:
        values = list(executor.map(lambda _: planning._cached(('layer', 6, 1, 1), load), range(4)))
    assert values == [b'result'] * 4 and len(calls) == 1
    def failure(): raise ValueError('upstream')
    with pytest.raises(ValueError): planning._cached(('fail',), failure)
    assert planning._cached(('fail',), lambda: b'ok') == b'ok'
    assert not planning._FLIGHTS


def test_response_size_and_redirect_bounds(monkeypatch):
    class Source:
        def open(self, *a, **kw): return BytesIO(b'a' * (planning._MAX_BYTES + 1))
    monkeypatch.setattr(planning, '_HTTP', Source())
    with pytest.raises(ValueError): planning._download(planning._ENDPOINT)
    with pytest.raises(ValueError): planning._NoRedirect().redirect_request(None, None, 302, '', {}, 'https://unexpected.example')
