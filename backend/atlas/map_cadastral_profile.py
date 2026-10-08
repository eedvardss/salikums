"""Exact, typed VZD property facts from bounded municipal open-data ZIP members.

The spatial index supplies an object's official municipal packet, never a name or
prefix guess. HTTP Range + ETag pinning avoids national downloads; only allowlisted
facts are atomically indexed. Fiscal/universal values stay distinct from prices.
"""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date, datetime, UTC
import io
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import struct
import threading
import time
from typing import Literal
from urllib.request import HTTPRedirectHandler, Request, build_opener
import uuid
import xml.etree.ElementTree as ET
import zipfile
import zlib

from fastapi import APIRouter, HTTPException, Response

router = APIRouter(prefix='/api/v1/map/cadastre/profile', tags=['map'])
SOURCE = 'https://data.gov.lv/dati/dataset/kadastra-informacijas-sistemas-atvertie-dati'
BASE = 'https://data.gov.lv/dati/dataset/be841486-4af9-4d38-aa14-6502a2ddb517/resource/'
RESOURCES = {
    'parcel': ('1618f19a-c818-4966-8183-a2e3c108597a', 'Parcel'),
    'building': ('9fe29b57-07cd-4458-b22c-b0b9f2bc8915', 'Building'),
    'valuation': ('35a2dbfa-e4b9-41d5-88d0-e1393115dcb1', 'Valuation'),
    'encumbrance': ('ca8a415c-a894-427f-b14d-d1e44c582620', 'Encumbrance'),
}
ROOT = Path(__file__).resolve().parents[2] / '.runtime' / 'cadastral-profiles'
NS = '{http://ivis.eps.gov.lv/XMLSchemas/100007/CadastreRegistry/v1-0}'
MAX_COMPRESSED = 64 * 1024 * 1024
MAX_EXPANDED = 1400 * 1024 * 1024
MAX_SECONDS = 120
TTL = 24 * 3600
_LOCK = threading.Lock()
_FLIGHTS = {}
_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix='cadastral-profile')
_WORKERS = threading.BoundedSemaphore(2)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError('Unexpected cadastral source redirect')


_HTTP = build_opener(_NoRedirect())


def _range(url, value, etag=None, budget=65536):
    headers = {'Range': value, 'User-Agent': 'Salikums/1.0 public-cadastre'}
    if etag:
        headers['If-Match'] = etag
    started = time.monotonic()
    with _HTTP.open(Request(url, headers=headers), timeout=12) as reply:
        if reply.status != 206:
            raise ValueError('Source does not support bounded ranges')
        match = re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)', reply.headers.get('Content-Range', ''))
        if not match or int(match[2]) - int(match[1]) + 1 > budget:
            raise ValueError('Invalid source range')
        token = reply.headers.get('ETag', '')
        if not token or (etag and token != etag):
            raise ValueError('Source changed during read')
        chunks = []
        size = 0
        while True:
            chunk = reply.read(min(65536, budget + 1 - size))
            if not chunk:
                break
            size += len(chunk)
            if size > budget or time.monotonic() - started > 45:
                raise ValueError('Cadastral download budget exceeded')
            chunks.append(chunk)
        if size != int(match[2]) - int(match[1]) + 1:
            raise ValueError('Truncated source range')
        return b''.join(chunks), token, tuple(map(int, match.groups()))


def _directory(resource):
    rid, stem = RESOURCES[resource]
    url = f'{BASE}{rid}/download/{stem.lower()}.zip'
    tail, etag, span = _range(url, 'bytes=-65536')
    pos = tail.rfind(b'PK\x05\x06')
    if pos < 0 or pos + 22 > len(tail):
        raise ValueError('Missing ZIP directory')
    footer = struct.unpack('<4s4H2LH', tail[pos : pos + 22])
    _, disk, central_disk, on_disk, count, size, start, comment = footer
    if disk or central_disk or on_disk != count or not 1 <= count <= 300 or size > 100_000 or comment:
        raise ValueError('Unsupported ZIP directory')
    if start + size > span[2] - 22:
        raise ValueError('Invalid ZIP directory range')
    central, _, actual = _range(url, f'bytes={start}-{start + size - 1}', etag, 100_000)
    if actual != (start, start + size - 1, span[2]):
        raise ValueError('Wrong directory range')
    # Rebase central-directory offset only; local member offsets remain original.
    rebased = struct.pack('<4s4H2LH', *footer[:6], 0, 0)
    with zipfile.ZipFile(io.BytesIO(central + rebased)) as archive:
        infos = archive.infolist()
    return url, etag, span[2], infos


def _member(url, etag, total, info):
    if info.compress_type != zipfile.ZIP_DEFLATED or info.flag_bits & 1:
        raise ValueError('Unsupported member encoding')
    if not 0 < info.compress_size <= MAX_COMPRESSED or not 0 < info.file_size <= MAX_EXPANDED:
        raise ValueError('Municipal packet exceeds budget')
    raw, _, span = _range(url, f'bytes={info.header_offset}-{info.header_offset + 29}', etag, 30)
    if span != (info.header_offset, info.header_offset + 29, total):
        raise ValueError('Wrong member header range')
    header = struct.unpack('<4s5H3I2H', raw)
    if header[0] != b'PK\x03\x04' or header[3] != 8:
        raise ValueError('Invalid member header')
    start = info.header_offset + 30 + header[-2] + header[-1]
    end = start + info.compress_size - 1
    if end >= total:
        raise ValueError('Invalid member extent')
    compressed, _, actual = _range(url, f'bytes={start}-{end}', etag, MAX_COMPRESSED)
    if actual != (start, end, total):
        raise ValueError('Wrong member range')
    return compressed


def _text(element, path):
    value = element.findtext('/'.join(NS + part for part in path.split('/')), '')
    return value.strip()[:600]


def _number(value):
    try:
        if isinstance(value, bool) or not re.fullmatch(r'\d+(?:\.\d+)?', str(value)):
            return None
        number = float(value)
        return number if math.isfinite(number) and number >= 0 else None
    except (ValueError, TypeError):
        return None


def _date(value):
    try:
        return date.fromisoformat(value).isoformat()
    except (ValueError, TypeError):
        return ''


def _record(resource, element):
    if resource == 'encumbrance':
        kind = _text(element, 'ObjectRelation/ObjectType')
        reference = _text(element, 'ObjectRelation/ObjectCadastreNr')
        if kind not in ('PARCEL', 'BUILDING') or not re.fullmatch(
            r'\d{11}' if kind == 'PARCEL' else r'\d{14}', reference
        ):
            return None
        items = []
        for row in element.findall(f'{NS}EncumbranceList/{NS}EncumbranceRowData'):
            code = _text(row, 'EncumbranceKind/EncumbranceKindId')
            name = _text(row, 'EncumbranceKind/EncumbranceKindName')
            if not code or not name:
                continue
            items.append(
                {
                    'code': code,
                    'name': name,
                    'date': _date(_text(row, 'EncumbranceEstablishDate')),
                    'area': _number(_text(row, 'EncumbranceArea')),
                    'unit': _text(row, 'EncumbranceMeasure'),
                    'number': _text(row, 'EncumbranceNr'),
                }
            )
        return kind.lower(), reference, {'encumbrances': items[:100], 'encumbranceCount': len(items)}
    if resource == 'valuation':
        kind = _text(element, 'ObjectRelation/ObjectType')
        reference = _text(element, 'ObjectRelation/ObjectCadastreNr')
        if kind not in ('PARCEL', 'BUILDING') or not re.fullmatch(
            r'\d{11}' if kind == 'PARCEL' else r'\d{14}', reference
        ):
            return None
        values = []
        for row in element.findall(f'{NS}ValuationDataList/{NS}ValuationRowData'):
            typ = _text(row, 'ValueType')
            amount = _number(_text(row, 'ObjectCadastralValue'))
            dated = _date(_text(row, 'ObjectCadastralValueDate'))
            # Forecast/projected values are deliberately not represented as current.
            if typ in ('fisc', 'univ') and amount is not None and dated:
                values.append(
                    {
                        'kind': typ,
                        'amount': amount,
                        'date': dated,
                        'description': _text(row, 'ValDescription'),
                    }
                )
        return kind.lower(), reference, {'values': values}
    stem = resource.title()
    basic = element.find(f'{NS}{stem}BasicData')
    if basic is None:
        return None
    reference = _text(basic, stem + 'CadastreNr')
    if not re.fullmatch(r'\d{11}' if resource == 'parcel' else r'\d{14}', reference):
        return None
    facts = {}
    mappings = {'areaM2': stem + 'Area'}
    if resource == 'building':
        mappings.update(
            footprintM2='BuildingConstrArea',
            floors='BuildingGroundFloors',
            undergroundFloors='BuildingUndergroundFloors',
        )
        for target, field in [
            ('name', 'BuildingName'),
            ('useCode', 'BuildingUseKind/BuildingUseKindId'),
            ('use', 'BuildingUseKind/BuildingUseKindName'),
            ('useStartYear', 'BuildingExploitYear'),
            ('acceptedYears', 'BuildingAcceptionYears'),
            ('surveyDate', 'BuildingSurveyDate'),
        ]:
            value = _text(basic, field)
            if value:
                facts[target] = value
        for field, target in [('Prereg', 'preregistered'), ('NotExisting', 'notExisting')]:
            if _text(basic, field):
                facts[target] = True
        # Explicit source relation only: not cadastral-prefix inference.
        relations = []
        for relation in element.findall(f'{NS}ObjectRelation'):
            if _text(relation, 'ObjectType') == 'PARCEL':
                cad = _text(relation, 'ObjectCadastreNr')
                if re.fullmatch(r'\d{11}', cad):
                    relations.append(cad)
        if relations:
            facts['parcelReferences'] = sorted(set(relations))
    else:
        purposes = []
        for purpose in element.findall(f'{NS}LandPurposeList/{NS}LandPurposeData'):
            name = _text(purpose, 'LandPurposeKind/LandPurposeKindName')
            code = _text(purpose, 'LandPurposeKind/LandPurposeKindId')
            area = _number(_text(purpose, 'LandPurposeArea'))
            if name and code:
                purposes.append({'code': code, 'name': name, 'areaM2': area})
        facts['purposes'] = purposes[:30]
        surveys = [_date(_text(e, 'SurveyDate')) for e in element.findall(f'{NS}SurveyList/{NS}SurveyData')]
        if any(surveys):
            facts['surveyDate'] = max(surveys)
    for target, field in mappings.items():
        number = _number(_text(basic, field))
        if number is not None:
            facts[target] = number
    return resource, reference, facts


def _parse_packet(compressed, info, resource, region, db):
    parser = ET.XMLPullParser(events=('start', 'end'))
    inflater = zlib.decompressobj(-15)
    expanded = checksum = count = 0
    started = time.monotonic()
    stack = []
    metadata = {}
    prior_tail = b''
    expected_item = RESOURCES[resource][1] + 'ItemData'

    def feed(raw):
        nonlocal expanded, checksum, count, prior_tail
        expanded += len(raw)
        checksum = zlib.crc32(raw, checksum)
        if expanded > min(info.file_size, MAX_EXPANDED) or time.monotonic() - started > MAX_SECONDS:
            raise ValueError('Municipal XML budget exceeded')
        scan = prior_tail + raw
        prior_tail = scan[-16:]
        if b'<!DOCTYPE' in scan or b'<!ENTITY' in scan:
            raise ValueError('DTD is not allowed')
        parser.feed(raw)
        for event, element in parser.read_events():
            if event == 'start':
                if not stack and element.tag != NS + RESOURCES[resource][1] + 'FullData':
                    raise ValueError('Wrong source XML schema')
                stack.append(element)
                continue
            tag = element.tag.removeprefix(NS)
            if len(stack) == 2 and tag in ('PreparedDate', 'PacketId', 'FilePartCount', 'FilePartNr', 'ATVK'):
                metadata[tag] = element.text or ''
            if tag == expected_item:
                record = _record(resource, element)
                if record:
                    kind, ref, facts = record
                    payload = json.dumps(facts, ensure_ascii=False, allow_nan=False)
                    try:
                        db.execute('INSERT INTO facts VALUES(?,?,?)', (kind, ref, payload))
                    except sqlite3.IntegrityError:
                        # VZD repeats a few identical building records in Riga.
                        # Deduplicate exact public facts only; never pick a winner
                        # when two source records disagree about the same object.
                        prior = db.execute(
                            'SELECT value FROM facts WHERE kind=? AND reference=?', (kind, ref)
                        ).fetchone()
                        if prior is None or json.loads(prior[0]) != facts:
                            raise ValueError('Conflicting cadastral records') from None
                    count += 1
                    if count > 2_000_000:
                        raise ValueError('Municipal record budget exceeded')
                stack[-2].remove(element)
                element.clear()
            stack.pop()

    for offset in range(0, len(compressed), 65536):
        chunk = compressed[offset : offset + 65536]
        while chunk:
            feed(inflater.decompress(chunk, 2 * 1024 * 1024))
            chunk = inflater.unconsumed_tail
    feed(inflater.flush())
    parser.close()
    if not inflater.eof or inflater.unused_data or expanded != info.file_size or checksum != info.CRC:
        raise ValueError('Corrupt or truncated municipal packet')
    if metadata.get('ATVK') != region or not _date(metadata.get('PreparedDate', '')):
        raise ValueError('Wrong municipal packet identity')
    if metadata.get('FilePartCount') != '1' or metadata.get('FilePartNr') != '1':
        raise ValueError('Multi-part municipal packet not supported')
    return metadata


def _cache_path(resource, region):
    if resource not in RESOURCES or not re.fullmatch(r'\d{7}', region):
        raise ValueError('Invalid municipal identity')
    return ROOT / f'{resource}-{region}.sqlite'


def _ensure(resource, region):
    path = _cache_path(resource, region)
    if path.exists() and time.time() - path.stat().st_mtime < TTL:
        return path
    url, etag, total, infos = _directory(resource)
    if path.exists():
        with closing(sqlite3.connect(f'file:{path}?mode=ro', uri=True)) as db:
            prior = json.loads(db.execute('SELECT value FROM metadata').fetchone()[0])
        if prior.get('etag') == etag:
            os.utime(path, None)
            return path
    stem = RESOURCES[resource][1]
    matches = [
        i for i in infos if re.fullmatch(rf'{stem}/{region}_\d{{8}}_\d+/[A-Fa-f0-9-]+\.xml', i.filename)
    ]
    if len(matches) != 1:
        raise ValueError('Missing or ambiguous municipal packet')
    info = matches[0]
    compressed = _member(url, etag, total, info)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.' + uuid.uuid4().hex + '.tmp')
    try:
        with closing(sqlite3.connect(temp)) as db:
            db.executescript(
                'CREATE TABLE facts(kind TEXT, reference TEXT, value TEXT, PRIMARY KEY(kind,reference)); CREATE TABLE metadata(value TEXT);'
            )
            meta = _parse_packet(compressed, info, resource, region, db)
            source = {
                'name': 'Valsts zemes dienests',
                'url': SOURCE,
                'licence': 'CC-BY-4.0',
                'preparedAt': meta['PreparedDate'],
                'fetchedAt': datetime.now(UTC).isoformat(),
                'etag': etag,
            }
            db.execute('INSERT INTO metadata VALUES(?)', (json.dumps(source),))
            db.commit()
        os.replace(temp, path)
        return path
    finally:
        temp.unlink(missing_ok=True)


def _load(resource, region, kind, reference):
    key = (resource, region)
    with _LOCK:
        future = _FLIGHTS.get(key)
        if future is None:
            if not _WORKERS.acquire(blocking=False):
                raise ValueError('Cadastral imports busy')

            def task():
                try:
                    return _ensure(resource, region)
                finally:
                    _WORKERS.release()

            future = _POOL.submit(task)
            _FLIGHTS[key] = future
    try:
        path = future.result(timeout=150)
    finally:
        if future.done():
            with _LOCK:
                if _FLIGHTS.get(key) is future:
                    del _FLIGHTS[key]
    with closing(sqlite3.connect(f'file:{path}?mode=ro', uri=True)) as db:
        row = db.execute('SELECT value FROM facts WHERE kind=? AND reference=?', (kind, reference)).fetchone()
        source = json.loads(db.execute('SELECT value FROM metadata').fetchone()[0])
    source.pop('etag', None)
    return json.loads(row[0]) if row else {}, source


def profile(kind, reference):
    from .map_vector_cadastre import connect

    with connect() as db:
        rows = db.execute(
            'SELECT DISTINCT region FROM features WHERE kind=? AND reference=? LIMIT 2',
            ('parcels' if kind == 'parcel' else 'buildings', reference),
        ).fetchall()
    if len(rows) != 1:
        raise HTTPException(404, 'Kadastra objekta pašvaldība nav viennozīmīgi noteikta.')
    region = rows[0][0]
    result = {
        'kind': kind,
        'reference': reference,
        'facts': {},
        'values': [],
        'encumbrances': [],
        'encumbranceCount': 0,
        'sources': [],
        'unavailable': [],
    }
    for resource in (kind, 'valuation', 'encumbrance'):
        try:
            data, source = _load(resource, region, kind, reference)
            result['sources'].append(source)
            if resource == 'valuation':
                result['values'] = data.get('values', [])
            elif resource == 'encumbrance':
                result['encumbrances'] = data.get('encumbrances', [])
                result['encumbranceCount'] = data.get('encumbranceCount', 0)
            else:
                result['facts'] = data
        except Exception:
            result['unavailable'].append(resource)
    if len(result['unavailable']) == 3:
        raise HTTPException(503, 'Kadastra papilddati šobrīd nav pieejami.')
    return result


@router.get('/{kind}/{reference}')
def get_profile(kind: Literal['parcel', 'building'], reference: str, response: Response):
    if not re.fullmatch(r'\d{11}' if kind == 'parcel' else r'\d{14}', reference):
        raise HTTPException(400, 'Nederīgs kadastra apzīmējums.')
    result = profile(kind, reference)
    response.headers['Cache-Control'] = 'no-store' if result['unavailable'] else 'public, max-age=900'
    return result
