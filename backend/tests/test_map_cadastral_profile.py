import io
import json
import sqlite3
import xml.etree.ElementTree as ET
import zipfile
import zlib

import pytest
from atlas import map_cadastral_profile as profile

N = profile.NS

def elem(xml):
    return ET.fromstring(xml.replace('<ROOT>', '<ROOT xmlns="' + N[1:-1] + '">'))


def test_exact_typed_values_exclude_property_and_forecasts():
    item = elem('''<ROOT><ObjectRelation><ObjectCadastreNr>12345678901</ObjectCadastreNr><ObjectType>PARCEL</ObjectType></ObjectRelation><ValuationDataList>
      <ValuationRowData><ValueType>fisc</ValueType><ObjectCadastralValue>10000</ObjectCadastralValue><ObjectCadastralValueDate>2026-01-01</ObjectCadastralValueDate></ValuationRowData>
      <ValuationRowData><ValueType>univ</ValueType><ObjectCadastralValue>24000</ObjectCadastralValue><ObjectCadastralValueDate>2025-01-01</ObjectCadastralValueDate></ValuationRowData>
      <ValuationRowData><ValueType>prog</ValueType><ObjectCadastralValue>15000</ObjectCadastralValue><ObjectCadastralValueDate>2027-01-01</ObjectCadastralValueDate></ValuationRowData>
      <ValuationRowData><ValueType>proj</ValueType><ObjectCadastralValue>18000</ObjectCadastralValue><ObjectCadastralValueDate>2027-01-01</ObjectCadastralValueDate></ValuationRowData>
    </ValuationDataList></ROOT>''')
    kind, reference, facts = profile._record('valuation', item)
    assert (kind, reference) == ('parcel', '12345678901')
    assert [(v['kind'], v['amount']) for v in facts['values']] == [('fisc', 10000), ('univ', 24000)]
    item.find(N + 'ObjectRelation/' + N + 'ObjectType').text = 'PROPERTY'
    assert profile._record('valuation', item) is None


def test_building_area_is_not_footprint_and_parcel_relation_is_explicit():
    item = elem('''<ROOT><BuildingBasicData><BuildingCadastreNr>12345678901001</BuildingCadastreNr><BuildingArea>320.5</BuildingArea><BuildingConstrArea>175.8</BuildingConstrArea><BuildingGroundFloors>2</BuildingGroundFloors><BuildingUndergroundFloors>0</BuildingUndergroundFloors></BuildingBasicData><ObjectRelation><ObjectType>PARCEL</ObjectType><ObjectCadastreNr>98765432109</ObjectCadastreNr></ObjectRelation></ROOT>''')
    _, _, facts = profile._record('building', item)
    assert facts['areaM2'] == 320.5 and facts['footprintM2'] == 175.8
    assert facts['undergroundFloors'] == 0
    assert facts['parcelReferences'] == ['98765432109']
    assert 'useStartYear' not in facts


def packet(xml, resource='Parcel'):
    content = (f'<{resource}FullData xmlns="{N[1:-1]}"><PreparedDate>2026-09-26</PreparedDate><FilePartCount>1</FilePartCount><FilePartNr>1</FilePartNr><ATVK>0034000</ATVK>{xml}</{resource}FullData>').encode()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('test.xml', content)
    with zipfile.ZipFile(buffer) as archive:
        info = archive.getinfo('test.xml')
    compressor = zlib.compressobj(wbits=-15)
    return compressor.compress(content) + compressor.flush(), info


def db():
    connection = sqlite3.connect(':memory:')
    connection.execute('CREATE TABLE facts(kind TEXT,reference TEXT,value TEXT,PRIMARY KEY(kind,reference))')
    return connection


def test_stream_packet_checks_region_crc_namespace_and_part_count():
    xml = '<ParcelItemList><ParcelItemData><ParcelBasicData><ParcelCadastreNr>12345678901</ParcelCadastreNr><ParcelArea>900</ParcelArea></ParcelBasicData></ParcelItemData></ParcelItemList>'
    raw, info = packet(xml)
    connection = db()
    meta = profile._parse_packet(raw, info, 'parcel', '0034000', connection)
    assert meta['PreparedDate'] == '2026-09-26'
    assert json.loads(connection.execute('SELECT value FROM facts').fetchone()[0])['areaM2'] == 900
    with pytest.raises(ValueError, match='identity'):
        profile._parse_packet(raw, info, 'parcel', '0035000', db())
    info.CRC += 1
    with pytest.raises(ValueError, match='Corrupt'):
        profile._parse_packet(raw, info, 'parcel', '0034000', db())


def test_unavailable_valuation_does_not_invent_zero(monkeypatch):
    from contextlib import contextmanager
    from atlas import map_vector_cadastre
    @contextmanager
    def connect():
        connection = sqlite3.connect(':memory:')
        connection.execute('CREATE TABLE features(kind TEXT,reference TEXT,region TEXT)')
        connection.execute("INSERT INTO features VALUES('parcels','12345678901','0034000')")
        yield connection
        connection.close()
    monkeypatch.setattr(map_vector_cadastre, 'connect', connect)
    def load(resource, region, kind, ref):
        if resource == 'valuation': raise ValueError('offline')
        return {'areaM2': 900}, {'preparedAt': '2026-09-26'}
    monkeypatch.setattr(profile, '_load', load)
    result = profile.profile('parcel', '12345678901')
    assert result['values'] == [] and result['unavailable'] == ['valuation']
    assert result['facts']['areaM2'] == 900


def test_no_prefix_or_wrong_identity_lookup(monkeypatch):
    with pytest.raises(ValueError):
        profile._cache_path('parcel', '../1234')
    wrong = elem('<ROOT><BuildingBasicData><BuildingCadastreNr>12345678901</BuildingCadastreNr><BuildingArea>10</BuildingArea></BuildingBasicData></ROOT>')
    assert profile._record('building', wrong) is None
    for invalid in (None, '', 'NaN', 'Infinity', '-2', True):
        assert profile._number(invalid) is None


def test_repeated_identical_source_records_deduplicate_but_conflicts_fail():
    item = '<ParcelItemData><ParcelBasicData><ParcelCadastreNr>12345678901</ParcelCadastreNr><ParcelArea>900</ParcelArea></ParcelBasicData></ParcelItemData>'
    raw, info = packet('<ParcelItemList>' + item + item + '</ParcelItemList>')
    connection = db()
    profile._parse_packet(raw, info, 'parcel', '0034000', connection)
    assert connection.execute('SELECT count(*) FROM facts').fetchone()[0] == 1
    raw, info = packet('<ParcelItemList>' + item + item.replace('>900<', '>1000<') + '</ParcelItemList>')
    with pytest.raises(ValueError, match='Conflicting cadastral records'):
        profile._parse_packet(raw, info, 'parcel', '0034000', db())


def test_encumbrance_uses_exact_source_name_and_measure_without_guessing():
    item = elem('''<ROOT><ObjectRelation><ObjectCadastreNr>12345678901</ObjectCadastreNr><ObjectType>PARCEL</ObjectType></ObjectRelation><EncumbranceList><EncumbranceRowData><EncumbranceKind><EncumbranceKindId>9999999999</EncumbranceKindId><EncumbranceKindName>Avota nosaukums</EncumbranceKindName></EncumbranceKind><EncumbranceArea>0.0198</EncumbranceArea><EncumbranceMeasure>ha</EncumbranceMeasure></EncumbranceRowData></EncumbranceList></ROOT>''')
    kind, reference, data = profile._record('encumbrance', item)
    assert (kind, reference) == ('parcel', '12345678901')
    assert data['encumbranceCount'] == 1
    assert data['encumbrances'][0] == {'code': '9999999999', 'name': 'Avota nosaukums', 'date': '', 'area': .0198, 'unit': 'ha', 'number': ''}
    item.find(N + 'ObjectRelation/' + N + 'ObjectType').text = 'PARCEL PART'
    assert profile._record('encumbrance', item) is None
