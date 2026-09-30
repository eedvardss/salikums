"""Nature provider boundaries, concurrency and data minimisation. Offline tests."""
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json
import math
import threading
import time
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from atlas import map_nature as nature


@pytest.fixture(autouse=True)
def reset():
    nature._CACHE.clear()
    nature._FLIGHTS.clear()


def client():
    app = FastAPI()
    app.include_router(nature.router)
    return TestClient(app)


def test_unlisted_layers_and_invalid_requests_never_fetch(monkeypatch):
    monkeypatch.setattr(nature, '_download', lambda _: pytest.fail('unexpected fetch'))
    c = client()
    for path in ('species/inspect?lng=24&lat=57', 'habitats/16/1/1.png', 'protectedAreas/7/1/1.png', 'notableTrees/13/-1/1.png', 'notableTrees/19/1/1.png', 'notableTrees/13/8192/1.png'):
        assert c.get('/api/v1/map/nature/'+path).status_code in (400,404)
    for query in ('lng=NaN&lat=57', 'lng=24&lat=90', 'lng=0&lat=57'):
        assert c.get('/api/v1/map/nature/notableTrees/inspect?'+query).status_code == 422


def test_outside_latvia_is_transparent_without_download(monkeypatch):
    monkeypatch.setattr(nature, '_download', lambda _: pytest.fail('unexpected fetch'))
    image = Image.open(BytesIO(nature._tile('protectedAreas',8,0,0)))
    assert image.getchannel('A').getbbox() is None


def test_fixed_tile_provider_requests_explicit_mercator_and_only_selected_layer(monkeypatch):
    out = BytesIO(); Image.new('RGBA',(256,256),(0,100,0,255)).save(out,'PNG')
    requests=[]
    monkeypatch.setattr(nature, '_download', lambda url: requests.append(url) or out.getvalue())
    z=16; x=int((24.1+180)/360*2**z); y=int((1-math.asinh(math.tan(math.radians(57)))/math.pi)/2*2**z)
    assert nature._tile('notableTrees',z,x,y) == out.getvalue()
    url=urlparse(requests[0]); params=parse_qs(url.query)
    assert url.netloc == 'ozols.gov.lv'
    assert params['layers'] == ['show:7']
    assert params['bboxSR'] == params['imageSR'] == ['3857']
    assert params['size'] == ['256,256']


def test_provider_error_is_not_a_cached_blank_tile(monkeypatch):
    monkeypatch.setattr(nature, '_download', lambda _: b'{"error":{"message":"unavailable"}}')
    c=client()
    assert c.get('/api/v1/map/nature/protectedAreas/8/145/78.png').status_code == 502
    assert not nature._CACHE


def test_inspection_omits_sensitive_unknown_fields_and_zero_measurements(monkeypatch):
    requests=[]
    payload={'features':[{'attributes':{'OBJECTID':8,'LOCALNAME':'Public park oak','SPECIES_LV':'Ozols','HEIGHT':0,'CIRCUMF_1_3':3.75,'OWNER':'Private name','MANAG_NECES':'Not requested','geometry':{'x':24}}}]}
    monkeypatch.setattr(nature, '_download', lambda url: requests.append(url) or json.dumps(payload).encode())
    result=json.loads(nature._inspection('notableTrees',24.5,57.4))
    assert result['items'][0]['title'] == 'Public park oak'
    assert [f['value'] for f in result['items'][0]['facts']] == ['Ozols','3.75 m']
    assert 'Private name' not in json.dumps(result)
    params=parse_qs(urlparse(requests[0]).query)
    assert params['returnGeometry'] == ['false']
    assert params['resultRecordCount'] == ['7']
    assert '*' not in params['outFields'][0]
    assert params['inSR'] == ['3857']


def test_inspection_limits_results_and_reports_truncation(monkeypatch):
    monkeypatch.setattr(nature, '_download', lambda _: json.dumps({'features':[{'attributes':{'OBJECTID':i,'NAME':'Site'}} for i in range(7)]}).encode())
    result=json.loads(nature._inspection('protectedAreas',24,57))
    assert len(result['items']) == 6 and result['limited'] is True


def test_duplicate_concurrent_requests_singleflight_and_cache():
    calls=[]
    def load():
        calls.append(1);time.sleep(.05);return b'valid'
    with ThreadPoolExecutor(max_workers=12) as pool:
        results=list(pool.map(lambda _:nature._cached('same',load),range(12)))
    assert results == [b'valid']*12
    assert len(calls)==1
    assert nature._cached('same',lambda:pytest.fail('should be cached'))==b'valid'


def test_failed_requests_are_retryable():
    with pytest.raises(ValueError):
        nature._cached('same',lambda:(_ for _ in ()).throw(ValueError('upstream')))
    assert not nature._FLIGHTS and not nature._CACHE
    assert nature._cached('same',lambda:b'recovered')==b'recovered'


def test_cache_byte_limit_and_expiry(monkeypatch):
    monkeypatch.setattr(nature,'_CACHE_BYTES',6)
    nature._cached('a',lambda:b'aaaa');nature._cached('b',lambda:b'bbbb')
    assert list(nature._CACHE)==['b']
    nature._CACHE['b']=(time.monotonic()-1,b'old')
    assert nature._cached('b',lambda:b'new')==b'new'


def test_redirects_are_rejected():
    with pytest.raises(ValueError):
        nature._NoRedirect().redirect_request(None,None,302,'',{},'https://untrusted.example')
