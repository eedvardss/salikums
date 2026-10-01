from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import os
import threading
import time
from urllib.parse import parse_qs, urlsplit

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
import pytest

from atlas import map_context_tiles as tiles


def png(color=(20, 80, 100, 255), size=(256, 256)):
    out = BytesIO()
    Image.new('RGBA', size, color).save(out, 'PNG')
    return out.getvalue()


@pytest.fixture(autouse=True)
def cache(tmp_path, monkeypatch):
    monkeypatch.setattr(tiles, 'ROOT', tmp_path)
    tiles._CACHE.clear()
    tiles._RETRY.clear()
    tiles._FLIGHTS.clear()


@pytest.mark.parametrize('kind,layer,crs', [('floodSea','1','EPSG:3857'),('noiseRigaNight','8','EPSG:3857'),('forestStands','vmd_lc_values','EPSG:900913')])
def test_sources_and_original_classification(kind, layer, crs):
    url = tiles._url(kind, (1,2,3,4))
    assert urlsplit(url).hostname == 'geo-dpps.viss.gov.lv'
    query = parse_qs(urlsplit(url).query, keep_blank_values=True)
    assert query['LAYERS'] == [layer] and query['SRS'] == [crs]
    assert query['WIDTH'] == ['256'] and query['HEIGHT'] == ['256']
    assert query['STYLES'] == ['']
    assert query['TRANSPARENT'] == ['true']


@pytest.mark.parametrize('kind,z,x,y', [('other',4,9,4),('floodSea',3,9,4),('floodSea',20,9,4),('forestStands',4,-1,4)])
def test_invalid_request_does_not_fetch(kind,z,x,y,monkeypatch):
    monkeypatch.setattr(tiles, '_fetch', lambda *a: pytest.fail('invalid request reached network'))
    app=FastAPI();app.include_router(tiles.router)
    assert TestClient(app).get(f'/api/v1/map/context/{kind}/{z}/{x}/{y}.png').status_code in (400,404)


def test_outside_country_no_network_no_disk(monkeypatch):
    monkeypatch.setattr(tiles, '_fetch', lambda *a: pytest.fail('outside request reached network'))
    data,_ = tiles.tile('floodSea',4,0,0)
    assert data == tiles._EMPTY and not list(tiles.ROOT.rglob('*.png'))


def test_disk_cache_survives_memory_eviction(monkeypatch):
    calls=[]
    monkeypatch.setattr(tiles, '_fetch', lambda *a: calls.append(a) or png())
    first,_=tiles.tile('floodSea',4,9,4)
    tiles._CACHE.clear()
    second,_=tiles.tile('floodSea',4,9,4)
    assert first == second and len(calls)==1


def test_stale_data_returns_immediately_while_refresh_in_progress(monkeypatch):
    key=('floodSea',4,9,4)
    tiles._save(key,png(),time.time()-tiles.TTL-1)
    path=tiles._path(key);old=time.time()-tiles.TTL-1;os.utime(path,(old,old))
    entered=threading.Event();finish=threading.Event()
    def fetch(*args):
        entered.set();assert finish.wait(3)
        return png((200,0,0,255))
    monkeypatch.setattr(tiles, '_fetch', fetch)
    try:
        start=time.monotonic();data,_=tiles.tile(*key)
        assert time.monotonic()-start<.2 and data==png()
        assert entered.wait(1)
    finally:
        finish.set()
        with tiles._LOCK:future=tiles._FLIGHTS.get(key)
        if future:future.result(timeout=2)


def test_invalid_provider_images_not_cached(monkeypatch):
    monkeypatch.setattr(tiles, '_fetch', lambda *a: tiles._validate_png(b'<ServiceException/>'))
    with pytest.raises(Exception):tiles.tile('floodSea',4,9,4)
    assert not list(tiles.ROOT.rglob('*.png'))
    with pytest.raises(ValueError):tiles._validate_png(png(size=(512,256)))


def test_native_grid_atlas_is_one_request_and_lossless(monkeypatch):
    calls=[]
    atlas_data=[]
    def fetch(kind,bounds,width,height):
        calls.append((kind,bounds,width,height))
        # Tile-dependent colour exposes incorrect crop origin/resampling.
        image=Image.new('RGBA',(width,height))
        for y in range(height):
            for x in range(width):
                image.putpixel((x,y),((x//256)*50,(y//256)*70,x%256,255))
        out=BytesIO();image.save(out,'PNG');atlas_data.append(image)
        return out.getvalue()
    monkeypatch.setattr(tiles, '_atlas_request', fetch)
    result=tiles.prepare_atlas('floodSea',4)
    assert len(calls)==1
    keys=list(tiles.national_tiles(4,4));minx=min(k[1] for k in keys);miny=min(k[2] for k in keys)
    maxx=max(k[1] for k in keys);maxy=max(k[2] for k in keys)
    a=tiles.tile_bounds(4,minx,miny);b=tiles.tile_bounds(4,maxx,maxy)
    assert calls[0][1]==(a[0],b[1],b[2],a[3])
    assert calls[0][2:]==((maxx-minx+1)*256,(maxy-miny+1)*256)
    for z,x,y in keys:
        with Image.open(tiles._path(('floodSea',z,x,y))) as image:
            expected=atlas_data[0].crop(((x-minx)*256,(y-miny)*256,(x-minx+1)*256,(y-miny+1)*256))
            assert image.tobytes()==expected.tobytes()
    assert result['paintedPixels']==calls[0][2]*calls[0][3]


def test_atlas_transient_retry_and_permanent_failure_no_publication(monkeypatch):
    calls=[]
    def fetch(kind,bounds,width,height):
        calls.append(1)
        if len(calls)==1:raise TimeoutError('transient')
        return png(size=(width,height))
    monkeypatch.setattr(tiles, '_atlas_request', fetch)
    monkeypatch.setattr(tiles.time, 'sleep', lambda *a: None)
    tiles.prepare_atlas('noiseRail',4)
    assert len(calls)==2
    monkeypatch.setattr(tiles, '_atlas_request', lambda *a: (_ for _ in ()).throw(TimeoutError()))
    with pytest.raises(TimeoutError):tiles.prepare_atlas('noiseAirport',4,attempts=2)
    assert not list((tiles.ROOT/'noiseAirport').rglob('*.png'))


def test_readiness_offline_and_blank_is_not_invented_visibility(monkeypatch):
    monkeypatch.setattr(tiles, '_atlas_request', lambda k,b,w,h: png((0,0,0,0),(w,h)))
    tiles.prepare_atlas('forestStands',4)
    monkeypatch.setattr(tiles, '_fetch', lambda *a: pytest.fail('status must be offline'))
    report=tiles.readiness(['forestStands'],4)
    assert report['complete'] and report['missing']==0
    assert report['coverage']['forestStands:z4']['paintedPixels']==0
    tiles._path(('forestStands',4,9,4)).unlink()
    report=tiles.readiness(['forestStands'],4)
    assert not report['complete'] and report['missing']==1


def test_memory_and_disk_resource_bounds(monkeypatch):
    monkeypatch.setattr(tiles,'MAX_MEMORY',10)
    tiles._remember(('floodSea',4,9,4),png(),time.time())
    assert not tiles._CACHE
    monkeypatch.setattr(tiles,'MAX_FILES',1)
    tiles._save(('floodSea',4,9,4),png(),time.time())
    tiles._save(('floodSea',12,2324,1253),png(),time.time())
    monkeypatch.setattr(tiles,'_LAST_PRUNE',0)
    tiles._prune()
    assert tiles._path(('floodSea',4,9,4)).exists()
    assert not tiles._path(('floodSea',12,2324,1253)).exists()


def test_forest_atlas_blocks_keep_native_resolution_and_cover_every_tile(monkeypatch):
    calls=[]
    def fetch(kind,bounds,width,height):
        calls.append((bounds,width,height))
        return png(size=(width,height))
    monkeypatch.setattr(tiles,'_atlas_request',fetch)
    result=tiles.prepare_atlas('forestStands',8)
    assert result['requests']==4 and result['tiles']==35
    assert all(w<=1024 and h<=1024 for _,w,h in calls)
    native_pixel=tiles.HALF*2/2**8/256
    assert all(abs((bounds[2]-bounds[0])/w-native_pixel)<1e-8 for bounds,w,h in calls)
    for key in tiles.national_tiles(8,8):
        assert tiles._path(('forestStands',*key)).is_file()
