import gzip,json
import mapbox_vector_tile
from shapely.geometry import Point,MultiPoint,box
from atlas.map_vector_store import publish_snapshot,VectorStore,WORLD
from atlas.map_vector_summaries import SummaryStore


def decode(store,z=6):
    span=2*WORLD/2**z;x=int((2700000+WORLD)/span);y=int((WORLD-7700000)/span)
    with store.connect() as db:data=store.encode(db,z,x,y)
    return mapbox_vector_tile.decode(gzip.decompress(data))[store.kind+'_summary']['features']


def test_all_point_source_objects_counted_without_fake_identity(tmp_path):
    path=tmp_path/'source.sqlite'
    features=[{'kind':'trees','source_id':str(i),'geometry':Point(2700000+i,7700000+i),'properties':{}} for i in range(100)]
    features.append({'kind':'trees','source_id':'multi','geometry':MultiPoint([(2700010,7700010),(2700040,7700040)]),'properties':{}})
    publish_snapshot(path,{'trees':{'geometryType':'point'}},features)
    result=decode(SummaryStore(path,'trees','points'))
    assert sum(f['properties']['point_count'] for f in result)==101
    assert len(result)<=1024
    assert all(f['properties']['aggregate'] and 'source_id' not in f['properties'] for f in result)


def test_small_polygon_summary_only_counts_suppressed_features(tmp_path):
    path=tmp_path/'source.sqlite'
    publish_snapshot(path,{'area':{}},[
        {'kind':'area','source_id':'tiny','geometry':box(2700000,7700000,2700001,7700001),'properties':{}},
        {'kind':'area','source_id':'large','geometry':box(2700000,7700000,2720000,7720000),'properties':{}}])
    result=decode(SummaryStore(path,'area','small-polygons'))
    assert sum(f['properties']['point_count'] for f in result)==1


def test_cadastral_buildings_all_below_twelve_small_only_at_twelve(tmp_path):
    path=tmp_path/'source.sqlite'
    publish_snapshot(path,{'buildings':{}},[
        {'kind':'buildings','source_id':'tiny','geometry':box(2700000,7700000,2700001,7700001),'properties':{}},
        {'kind':'buildings','source_id':'large','geometry':box(2700000,7700000,2701000,7701000),'properties':{}}])
    summary=SummaryStore(path,'buildings','cadastre-buildings')
    totals={11:0,12:0}
    for z,x,y in summary.occupied():
        if z not in totals:continue
        with summary.connect() as db:data=summary.encode(db,z,x,y)
        totals[z]+=sum(f['properties']['point_count'] for f in mapbox_vector_tile.decode(gzip.decompress(data))['buildings_summary']['features'])
    assert totals=={11:2,12:1}


def test_preparation_is_separate_and_preserves_native_bytes(tmp_path,monkeypatch):
    from atlas import map_vector_summaries as summaries
    class InlinePool:
        def __init__(self,**kwargs):pass
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def map(self,fn,tasks):return map(fn,tasks)
    monkeypatch.setattr(summaries,'ProcessPoolExecutor',InlinePool)
    path=tmp_path/'source.sqlite'
    publish_snapshot(path,{'trees':{}},[{'kind':'trees','source_id':'one','geometry':Point(2700000,7700000),'properties':{}}])
    native=VectorStore(path,['trees'],'/native');generation=native.manifest()['generation'];original=native.tile(generation,6,36,19)
    summary=SummaryStore(path,'trees','points');assert not summary.manifest()['available']
    result=summaries.prepare(summary,1)
    assert result['tiles']==7 and summary.manifest()['available']
    assert summary.manifest()['replaceNativePointsBelow']==11
    assert native.manifest()['generation']==generation
    assert native.tile(generation,6,36,19)==original
    assert summary.manifest()['generation']!=generation
    for z,x,y in summary.occupied():
        assert (tmp_path/'source-tiles'/result['generation']/str(z)/str(x)/f'{y}.mvt.gz').is_file()


def test_center_not_bbox_overlap_controls_summary_count(tmp_path):
    path=tmp_path/'source.sqlite'
    # A large multipoint bounds overlaps neighbouring tiles; only its one centre counts.
    publish_snapshot(path,{'points':{}},[{'kind':'points','source_id':'one','geometry':MultiPoint([(2600000,7700000),(2800000,7700000)]),'properties':{}}])
    summary=SummaryStore(path,'points','points');total=0
    for z,x,y in summary.occupied():
        if z!=10:continue
        with summary.connect() as db:data=summary.encode(db,z,x,y)
        total+=sum(f['properties']['point_count'] for f in mapbox_vector_tile.decode(gzip.decompress(data))['points_summary']['features'])
    assert total==1


def test_failed_prepare_preserves_previous_readiness(tmp_path,monkeypatch):
    import pytest
    from pathlib import Path
    from atlas import map_vector_summaries as summaries
    class InlinePool:
        def __init__(self,**kwargs):pass
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def map(self,fn,tasks):return map(fn,tasks)
    path=tmp_path/'source.sqlite'
    publish_snapshot(path,{'trees':{}},[{'kind':'trees','source_id':'one','geometry':Point(2700000,7700000),'properties':{}}])
    summary=SummaryStore(path,'trees','points');summary.ready_path.parent.mkdir()
    summary.ready_path.write_text('{"generation":"previous","complete":true}')
    replace=Path.replace
    def fail(self,target):
        if str(target).endswith('.mvt.gz'):raise OSError('Injected full cache disk')
        return replace(self,target)
    monkeypatch.setattr(summaries,'ProcessPoolExecutor',InlinePool);monkeypatch.setattr(Path,'replace',fail)
    with pytest.raises(OSError):summaries.prepare(summary,1)
    assert json.loads(summary.ready_path.read_text())['generation']=='previous'
    assert not summary.manifest()['available']


def test_polygon_summary_partition_has_no_zoom_transition_gap(tmp_path):
    path=tmp_path/'source.sqlite'
    areas=[1,50,1000,1000000]
    publish_snapshot(path,{'area':{}},[
        {'kind':'area','source_id':str(i),'geometry':box(2700000+i*20,7700000,2700000+i*20+a**.5,7700000+a**.5),'properties':{}}
        for i,a in enumerate(areas)])
    summary=SummaryStore(path,'area','small-polygons')
    with summary.connect() as db:
        for z in range(4,13):
            predicate,params=summary.predicate(z)
            omitted=db.execute('SELECT count(*) FROM features f WHERE '+predicate,params).fetchone()[0]
            cutoff=(2*WORLD/2**z/256)**2*.15
            native=db.execute('SELECT count(*) FROM features WHERE area>=?',(cutoff,)).fetchone()[0]
            assert omitted+native==len(areas)
        assert db.execute('SELECT count(*) FROM features WHERE area>=0').fetchone()[0]==len(areas)
    assert summary.manifest()['displayMaxzoom']==13


def test_point_summary_and_native_transition_contract(tmp_path):
    path=tmp_path/'source.sqlite'
    publish_snapshot(path,{'trees':{}},[{'kind':'trees','source_id':str(i),'geometry':Point(2700000+i*.01,7700000),'properties':{}} for i in range(50)])
    summary=SummaryStore(path,'trees','points');native=VectorStore(path,['trees'],'/native')
    assert sum(f['properties']['point_count'] for f in decode(summary,10))==50
    span=2*WORLD/2**11;x=int((2700000+WORLD)/span);y=int((WORLD-7700000)/span)
    with native.connect() as db:data=native.encode(db,11,x,y)
    assert len(mapbox_vector_tile.decode(gzip.decompress(data))['trees']['features'])==50
    assert summary.manifest()['displayMaxzoom']==summary.manifest()['replaceNativePointsBelow']==11


def test_summary_routes_validate_kind_generation_and_zoom(tmp_path,monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from atlas import map_vector_summaries as summaries
    path=tmp_path/'source.sqlite'
    publish_snapshot(path,{'trees':{}},[{'kind':'trees','source_id':'one','geometry':Point(2700000,7700000),'properties':{}}])
    summary=SummaryStore(path,'trees','points');generation=summary.manifest()['generation']
    monkeypatch.setattr(summaries,'CONFIG',{'trees':(path,'points')})
    monkeypatch.setattr(summaries,'_STORES',{'trees':summary})
    app=FastAPI();app.include_router(summaries.router);client=TestClient(app)
    reply=client.get('/api/v1/map/vector-summaries/manifest')
    assert reply.status_code==200 and reply.headers['cache-control']=='no-cache'
    assert reply.json()['layers']['trees']['available'] is False
    base='/api/v1/map/vector-summaries/'
    assert client.get(base+'bad/'+generation+'/6/36/19.mvt').status_code==404
    assert client.get(base+'trees/invalid/6/36/19.mvt').status_code==404
    assert client.get(base+'trees/'+generation+'/11/36/19.mvt').status_code==400
    assert client.get(base+'trees/'+generation+'/6/36/19.mvt').status_code==200


def test_tile_boundary_centres_count_once_without_disappearing(tmp_path):
    from atlas.map_vector_store import tile_bounds
    path=tmp_path/'source.sqlite';bounds=tile_bounds(10,580,314)
    # Exact shared north/west boundary follows XYZ's floor-based tile ownership.
    point=Point(bounds[0],bounds[3])
    publish_snapshot(path,{'points':{}},[{'kind':'points','source_id':'boundary','geometry':point,'properties':{}}])
    summary=SummaryStore(path,'points','points');count=0
    for z,x,y in summary.occupied():
        if z!=10:continue
        with summary.connect() as db:data=summary.encode(db,z,x,y)
        count+=sum(f['properties']['point_count'] for f in mapbox_vector_tile.decode(gzip.decompress(data))['points_summary']['features'])
    assert count==1
