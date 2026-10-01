import io
import json
import sqlite3
import struct
import zipfile

import pytest
from shapely.geometry import Polygon, mapping
from shapely import to_wkb

from atlas.import_context_vectors import gpkg_geometry, category_properties, NOISE_COLORS
from atlas.import_context_floods import validate_page, SERVICES
from atlas.import_context_forest import validate_archive


def test_gpkg_decodes_exact_polygon_and_rejects_wrong_crs_and_empty():
    geom=Polygon([(1,2),(4,2),(4,5),(1,2)])
    raw=b'GP\x00\x01'+struct.pack('<i',3035)+to_wkb(geom)
    assert gpkg_geometry(raw).equals_exact(geom,0)
    with pytest.raises(ValueError,match='CRS'):gpkg_geometry(raw[:4]+struct.pack('<i',4326)+raw[8:])
    with pytest.raises(ValueError,match='Empty'):gpkg_geometry(raw[:3]+b'\x11'+raw[4:])
    with pytest.raises(ValueError):gpkg_geometry(b'bad')


def test_gpkg_envelope_is_skipped_not_mistaken_for_geometry():
    geom=Polygon([(1,2),(4,2),(4,5),(1,2)])
    raw=b'GP\x00\x03'+struct.pack('<i',3035)+struct.pack('<dddd',1,4,2,5)+to_wkb(geom)
    assert gpkg_geometry(raw).equals_exact(geom,0)


def test_actual_noise_bands_preserved_with_unbounded_high_band():
    assert category_properties(' Lden6064','Lden')=={'category':'Lden6064','indicator':'Lden','db_min':60,'db_max':64}
    assert category_properties('LnightGreaterThan70','Lnight')['db_max'] is None
    with pytest.raises(ValueError):category_properties('Lden6064','Lnight')
    with pytest.raises(ValueError):category_properties('Lden6070','Lden')
    assert NOISE_COLORS['noiseRiga']['Lden5054']=='#ffebd6'
    assert NOISE_COLORS['noiseRigaNight']['Lnight4044']=='#d6d6ff'
    assert NOISE_COLORS['noiseRail']['Lden5054']!='#ffebd6'


def flood_page(ids):
    return {'type':'FeatureCollection','features':[{'type':'Feature','properties':{'objectid':i},'geometry':mapping(Polygon([(2700000,7700000),(2701000,7700000),(2700000,7701000),(2700000,7700000)]))} for i in ids]}


def test_flood_page_requires_exact_complete_id_set():
    assert len(validate_page(flood_page([2,3]),[2,3]))==2
    for actual in ([2],[2,2],[2,3,4]):
        with pytest.raises(ValueError):validate_page(flood_page(actual),[2,3])
    truncated=flood_page([2,3]);truncated['exceededTransferLimit']=True
    with pytest.raises(ValueError):validate_page(truncated,[2,3])


def test_current_flood_scenarios_match_third_cycle_100year_not_future():
    assert SERVICES['floodSpring']==('Pavasara_pludu_kartes_3_cikls',2,'Pavasara_palu_100_3_cikls')
    assert all('100_3_cikls' in name for _,_,name in SERVICES.values())


def test_forest_archive_rejects_traversal_and_missing_components():
    def archive(names):
        data=io.BytesIO()
        with zipfile.ZipFile(data,'w') as z:
            for name in names:z.writestr(name,b'')
        data.seek(0);return zipfile.ZipFile(data)
    with archive(['../evil.shp']) as z:
        with pytest.raises(ValueError):validate_archive(z)
    with archive(['2651.shp']) as z:
        with pytest.raises(ValueError):validate_archive(z)
    with archive(['2651'+ext for ext in ('.shp','.shx','.dbf','.prj','.cpg')]) as z:
        assert validate_archive(z)==['2651']


def test_forest_category_keeps_inventory_distinction():
    from atlas.import_context_forest import LAND_CATEGORIES
    assert LAND_CATEGORIES['10']=='Mežaudze'
    assert LAND_CATEGORIES['14']=='Izcirtums'
    assert LAND_CATEGORIES['21']=='Sūnu purvs'


def test_forest_merge_preserves_exact_wkb_and_is_atomic(tmp_path):
    from atlas.map_vector_store import publish_snapshot
    from atlas.import_context_forest import combine_snapshots
    paths=[]
    geom=Polygon([(2700000,7700000),(2700100,7700000),(2700000,7700100),(2700000,7700000)])
    for n in range(2):
        p=tmp_path/f'{n}.sqlite';paths.append(p)
        publish_snapshot(p,{'forestStands':{}},[{'kind':'forestStands','source_id':str(n),'geometry':geom,'properties':{'category':'14'}}])
    target=tmp_path/'merged.sqlite'
    result=combine_snapshots(paths,{'forestStands':{'geometryType':'Polygon'}},target)
    assert result['counts']['forestStands']==2
    with sqlite3.connect(target) as db:
        rows=db.execute('SELECT geometry,properties FROM features').fetchall()
        assert all(raw==to_wkb(geom) for raw,_ in rows)
        assert all(json.loads(props)['category']=='Izcirtums' and json.loads(props)['category_code']=='14' for _,props in rows)
        assert db.execute('SELECT count(*) FROM spatial').fetchone()[0]==2
    before=target.read_bytes()
    with sqlite3.connect(paths[1]) as db:db.execute('DELETE FROM spatial')
    with pytest.raises(ValueError,match='Incomplete'):combine_snapshots(paths,{'forestStands':{}},target)
    assert target.read_bytes()==before


def test_native_esri_rings_preserve_holes_and_reject_wrong_crs():
    from atlas.import_context_floods import native_geojson
    from shapely.geometry import shape
    from pyproj import Transformer
    # ESRI outer rings clockwise, holes counterclockwise.
    data={'geometryType':'esriGeometryPolygon','spatialReference':{'wkid':3059},'features':[{'attributes':{'objectid':17},'geometry':{'rings':[
        [[500000,300000],[500000,301000],[501000,301000],[501000,300000],[500000,300000]],
        [[500250,300250],[500750,300250],[500750,300750],[500250,300750],[500250,300250]]
    ]}}]}
    result=native_geojson(data);geometry=shape(result['features'][0]['geometry'])
    assert len(geometry.interiors)==1
    assert result['features'][0]['properties']['objectid']==17
    assert geometry.is_valid
    data['spatialReference']['wkid']=4326
    with pytest.raises(ValueError,match='CRS'):native_geojson(data)


def test_quantized_flood_delta_coordinates_are_decoded_and_disclosed():
    from atlas.import_context_floods import native_geojson
    from shapely.geometry import shape
    from pyproj import Transformer
    data={'geometryType':'esriGeometryPolygon','spatialReference':{'wkid':3059},
          'transform':{'originPosition':'upperLeft','scale':[.01,.01],'translate':[500000,301000]},
          'features':[{'attributes':{'objectid':1},'geometry':{'rings':[[[0,100000],[0,-100000],[100000,0],[0,100000],[-100000,0]]]}}]}
    result=native_geojson(data);geom=shape(result['features'][0]['geometry'])
    transform=Transformer.from_crs(3059,3857,always_xy=True)
    assert geom.bounds==pytest.approx((*transform.transform(500000,300000),*transform.transform(501000,301000)))
    assert result['features'][0]['properties']['source_coordinate_grid_m']==.01
    data['transform']['scale']=[1,1]
    with pytest.raises(ValueError,match='quantization'):native_geojson(data)


def test_exact_subdivision_preserves_area_and_holes():
    from atlas.import_context_floods import subdivide_geometry
    from shapely.ops import unary_union
    geom=Polygon([(0,0),(4000,0),(4000,4000),(0,4000),(0,0)],holes=[[(1500,1500),(2500,1500),(2500,2500),(1500,2500),(1500,1500)]])
    parts=list(subdivide_geometry(geom,max_vertices=4,max_span=1000))
    assert len(parts)>1
    assert unary_union(parts).equals(geom)
    assert sum(part.area for part in parts)==geom.area


def test_subdivision_repairs_source_self_touch_without_filling_holes():
    from atlas.import_context_floods import subdivide_geometry
    from shapely import make_valid
    from shapely.ops import unary_union
    # Self-touching exterior and a legitimate interior hole.
    geom=Polygon([(0,0),(2000,0),(2000,500),(1500,500),(2000,500),(2000,2000),(0,2000),(0,0)],holes=[[(200,200),(800,200),(800,800),(200,800),(200,200)]])
    expected=make_valid(geom,method='structure',keep_collapsed=False)
    parts=list(subdivide_geometry(geom,max_vertices=4,max_span=500))
    combined=unary_union(parts)
    assert all(p.is_valid for p in parts)
    assert combined.equals(expected)
    assert sum(p.area for p in parts)==expected.area


def test_parent_visibility_upgrade_preserves_geometry_and_is_idempotent(tmp_path,monkeypatch):
    from atlas.map_vector_store import VectorStore,publish_snapshot
    from atlas import import_context_floods as floods
    path=tmp_path/'floodSpring.sqlite'
    parts=[Polygon([(2700000+x,7700000),(2700100+x,7700000),(2700100+x,7700100),(2700000+x,7700100)]) for x in (0,100)]
    publish_snapshot(path,{'floodSpring':{'sourceFeatureCount':1}},[
        {'kind':'floodSpring','source_id':f'original:{i}','geometry':geom,'properties':{'parent_source_id':'original','subdivided':True}}
        for i,geom in enumerate(parts)])
    store=VectorStore(path,('floodSpring',),'/test')
    monkeypatch.setitem(floods.FLOOD_STORES,'floodSpring',store)
    before_generation=store.manifest()['generation']
    with sqlite3.connect(path) as db:before=db.execute('SELECT geometry,overview,properties FROM features ORDER BY id').fetchall()
    result=floods.apply_parent_visibility('floodSpring')
    assert result['generation']!=before_generation
    assert result['layers'][0]['sourceFeatureCount']==1
    assert result['layers'][0]['areaPriorityPolicy']=='parent-polygon-v1'
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT geometry,overview,properties FROM features ORDER BY id').fetchall()==before
        assert db.execute('SELECT area FROM features').fetchall()==[(20000.0,),(20000.0,)]
    after=path.read_bytes()
    assert floods.apply_parent_visibility('floodSpring')['generation']==result['generation']
    assert path.read_bytes()==after
