"""Locality tariff indicators on official VZD cities/parishes, not network coverage."""
from functools import lru_cache
import json
from pathlib import Path
import re
import unicodedata
from shapely.geometry import shape, Point, box, mapping
SNAPSHOT = Path(__file__).resolve().parents[2] / '.runtime/utility-sources/boundaries.json'
BOUNDARY_SOURCE = 'https://data.gov.lv/dati/dataset/varis-atvertie-dati/resource/b643b1b3-223f-4394-9beb-18524f8b0b82'

def normalise(value):
    value = unicodedata.normalize('NFC', value).casefold()
    value = re.sub(r'\bpagast(?:s|ā)\b|\bpag\.', 'pagasts', value)
    return re.sub(r'\s+', ' ', value).strip()

@lru_cache(maxsize=8192)
def name_forms(name):
    # Name inflections still require the official parent to contain the SPRK point.
    name = normalise(name); forms = {name}
    for ending, replacement in [('a','as'),('e','es'),('i','u'),('s','a'),('š','ša')]:
        if name.endswith(ending): forms.add(name[:-len(ending)] + replacement)
    return forms

def named(territory, name):
    return any(re.search(r'(?<!\w)' + re.escape(form) + r'(?!\w)', territory) for form in name_forms(name))

@lru_cache(maxsize=2)
def _load(path, version):
    data = json.loads(Path(path).read_text())
    if data.get('version') != 1 or not data.get('areas') or not data.get('source',{}).get('updatedAt'):
        raise ValueError('Invalid boundary snapshot')
    return data, {a['code']:shape(a['geometry']) for a in data['areas']}

def load_boundaries(): return _load(str(SNAPSHOT), SNAPSHOT.stat().st_mtime_ns)

def match_area(record, boundaries, geometries):
    geometry = record.get('geometry')
    if not geometry or geometry.get('type') != 'Point': return None
    point = Point(geometry['coordinates'])
    contained = {code for code,poly in geometries.items() if poly.covers(point)}
    territory = normalise(record['territory'])
    candidates = {loc['area'] for loc in boundaries['localities']
                  if loc['area'] in contained and named(territory,loc['name'])}
    if not candidates:
        candidates = {a['code'] for a in boundaries['areas'] if a['code'] in contained and named(territory,a['name'])}
    if not candidates:
        # A full, unique published locality name is sufficient even when SPRK's
        # representative pin falls outside it. Never resolve duplicated names
        # by nearest distance or provider name.
        terms = {territory, re.sub(r" ciem(?:s|ā|ats)$", "", territory)}
        def explicit(name):
            return bool(name_forms(name) & terms)
        exact = [loc for loc in boundaries['localities'] if explicit(loc['name'])]
        if len(exact) == 1 and exact[0]['area'] in geometries: candidates = {exact[0]['area']}
    return next(iter(candidates)) if len(candidates) == 1 else None

def area_collection(tariffs,boundaries,geometries,bounds=None,zoom=7):
    groups={}; unmatched=[]
    for record in tariffs['records']:
        code=match_area(record,boundaries,geometries)
        if code is None: unmatched.append(record['id'])
        else: groups.setdefault(code,[]).append(record)
    features=[]; viewport=box(*bounds) if bounds else None
    for area in boundaries['areas']:
        code=area['code']
        if viewport is not None and not geometries[code].intersects(viewport): continue
        records=groups.get(code,[]); prices=sorted({r['tariff'] for r in records})
        label=('–'.join(f'{v:.2f}'.replace('.',',') for v in [prices[0],prices[-1]]) if len(prices)>1
               else f'{prices[0]:.2f}'.replace('.',',') if prices else '')
        props={'id':'heat-area-'+code,'kind':'heatTariffs','area':area['name'],'areaAddress':area['address'],
               'hasTariff':bool(prices),'title':area['name']+(' · '+label+' €/MWh' if prices else ' · nav tarifu datu'),
               'label':label+' €' if prices else '', 'tariffMin':prices[0] if prices else None,
               'tariffMax':prices[-1] if prices else None,'tariffCount':len(records),
               'sourceUpdatedAt':tariffs['source']['updatedAt'],'boundaryUpdatedAt':boundaries['source']['updatedAt'],
               'scope':'administrative-locality-indicator',
               'records':json.dumps([{k:r.get(k) for k in ('id','provider','territory','tariff','vat','decisionUrl')} for r in records],ensure_ascii=False)}
        tolerance = 0.0007 if zoom < 9 else 0.0001 if zoom < 13 else 0
        geometry = mapping(geometries[code].simplify(tolerance, preserve_topology=True)) if tolerance else area['geometry']
        features.append({'type':'Feature','id':props['id'],'geometry':geometry,'properties':props})
    return {'type':'FeatureCollection','features':features,'source':tariffs['source'],'boundarySource':boundaries['source'],
            'mode':'tariff-areas','matchedRecords':sum(map(len,groups.values())),'unmatchedRecords':len(unmatched),
            'matchedAreas':len(groups),'total':len(features),'limited':False}
