import io
import json
import sqlite3
import xml.etree.ElementTree as ET
import zipfile
import zlib

import pytest

from atlas.maps.realestate import cadastral_packets, cadastral_records
from atlas.maps.realestate import cadastral_profile as profile

N = cadastral_records.NS


def elem(xml):
    return ET.fromstring(xml.replace("<ROOT>", '<ROOT xmlns="' + N[1:-1] + '">'))


def test_exact_typed_values_exclude_property_and_forecasts():
    item = elem("""<ROOT><ObjectRelation><ObjectCadastreNr>12345678901</ObjectCadastreNr><ObjectType>PARCEL</ObjectType></ObjectRelation><ValuationDataList>
      <ValuationRowData><ValueType>fisc</ValueType><ObjectCadastralValue>10000</ObjectCadastralValue><ObjectCadastralValueDate>2026-01-01</ObjectCadastralValueDate></ValuationRowData>
      <ValuationRowData><ValueType>univ</ValueType><ObjectCadastralValue>24000</ObjectCadastralValue><ObjectCadastralValueDate>2025-01-01</ObjectCadastralValueDate></ValuationRowData>
      <ValuationRowData><ValueType>prog</ValueType><ObjectCadastralValue>15000</ObjectCadastralValue><ObjectCadastralValueDate>2027-01-01</ObjectCadastralValueDate></ValuationRowData>
      <ValuationRowData><ValueType>proj</ValueType><ObjectCadastralValue>18000</ObjectCadastralValue><ObjectCadastralValueDate>2027-01-01</ObjectCadastralValueDate></ValuationRowData>
    </ValuationDataList></ROOT>""")
    kind, reference, facts = cadastral_records.cadastral_record("valuation", item)
    assert (kind, reference) == ("parcel", "12345678901")
    assert [(v["kind"], v["amount"]) for v in facts["values"]] == [("fisc", 10000), ("univ", 24000)]
    item.find(N + "ObjectRelation/" + N + "ObjectType").text = "PROPERTY"
    assert cadastral_records.cadastral_record("valuation", item) is None


def test_building_area_is_not_footprint_and_parcel_relation_is_explicit():
    item = elem(
        """<ROOT><BuildingBasicData><BuildingCadastreNr>12345678901001</BuildingCadastreNr><BuildingArea>320.5</BuildingArea><BuildingConstrArea>175.8</BuildingConstrArea><BuildingGroundFloors>2</BuildingGroundFloors><BuildingUndergroundFloors>0</BuildingUndergroundFloors></BuildingBasicData><ObjectRelation><ObjectType>PARCEL</ObjectType><ObjectCadastreNr>98765432109</ObjectCadastreNr></ObjectRelation></ROOT>"""
    )
    _, _, facts = cadastral_records.cadastral_record("building", item)
    assert facts["areaM2"] == 320.5 and facts["footprintM2"] == 175.8
    assert facts["undergroundFloors"] == 0
    assert facts["parcelReferences"] == ["98765432109"]
    assert "useStartYear" not in facts


def packet(xml, resource="Parcel"):
    content = (
        f'<{resource}FullData xmlns="{N[1:-1]}"><PreparedDate>2026-09-26</PreparedDate><FilePartCount>1</FilePartCount><FilePartNr>1</FilePartNr><ATVK>0034000</ATVK>{xml}</{resource}FullData>'
    ).encode()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("test.xml", content)
    with zipfile.ZipFile(buffer) as archive:
        info = archive.getinfo("test.xml")
    compressor = zlib.compressobj(wbits=-15)
    return compressor.compress(content) + compressor.flush(), info


def db():
    connection = sqlite3.connect(":memory:")
    connection.execute(
        "CREATE TABLE facts(kind TEXT,reference TEXT,value TEXT,PRIMARY KEY(kind,reference))"
    )
    return connection


def test_stream_packet_checks_region_crc_namespace_and_part_count():
    xml = "<ParcelItemList><ParcelItemData><ParcelBasicData><ParcelCadastreNr>12345678901</ParcelCadastreNr><ParcelArea>900</ParcelArea></ParcelBasicData></ParcelItemData></ParcelItemList>"
    raw, info = packet(xml)
    connection = db()
    meta = cadastral_packets._parse_packet(raw, info, "parcel", "0034000", connection)
    assert meta["PreparedDate"] == "2026-09-26"
    assert json.loads(connection.execute("SELECT value FROM facts").fetchone()[0])["areaM2"] == 900
    with pytest.raises(ValueError, match="identity"):
        cadastral_packets._parse_packet(raw, info, "parcel", "0035000", db())
    info.CRC += 1
    with pytest.raises(ValueError, match="Corrupt"):
        cadastral_packets._parse_packet(raw, info, "parcel", "0034000", db())


def test_unavailable_valuation_does_not_invent_zero(monkeypatch):
    from contextlib import contextmanager

    from atlas.maps.vector import cadastre

    @contextmanager
    def connect():
        connection = sqlite3.connect(":memory:")
        connection.execute("CREATE TABLE features(kind TEXT,reference TEXT,region TEXT)")
        connection.execute("INSERT INTO features VALUES('parcels','12345678901','0034000')")
        yield connection
        connection.close()

    monkeypatch.setattr(cadastre, "connect", connect)

    def load(resource, region, kind, ref):
        if resource == "valuation":
            raise ValueError("offline")
        return {"areaM2": 900}, {"preparedAt": "2026-09-26"}

    monkeypatch.setattr(profile, "load_facts", load)
    result = profile.profile("parcel", "12345678901")
    assert result["values"] == [] and result["unavailable"] == ["valuation"]
    assert result["facts"]["areaM2"] == 900


def test_no_prefix_or_wrong_identity_lookup(monkeypatch):
    with pytest.raises(ValueError):
        cadastral_packets._cache_path("parcel", "../1234")
    wrong = elem(
        "<ROOT><BuildingBasicData><BuildingCadastreNr>12345678901</BuildingCadastreNr><BuildingArea>10</BuildingArea></BuildingBasicData></ROOT>"
    )
    assert cadastral_records.cadastral_record("building", wrong) is None
    for invalid in (None, "", "NaN", "Infinity", "-2", True):
        assert cadastral_records._number(invalid) is None


def test_repeated_identical_source_records_deduplicate_but_conflicts_fail():
    item = "<ParcelItemData><ParcelBasicData><ParcelCadastreNr>12345678901</ParcelCadastreNr><ParcelArea>900</ParcelArea></ParcelBasicData></ParcelItemData>"
    raw, info = packet("<ParcelItemList>" + item + item + "</ParcelItemList>")
    connection = db()
    cadastral_packets._parse_packet(raw, info, "parcel", "0034000", connection)
    assert connection.execute("SELECT count(*) FROM facts").fetchone()[0] == 1
    raw, info = packet(
        "<ParcelItemList>" + item + item.replace(">900<", ">1000<") + "</ParcelItemList>"
    )
    with pytest.raises(ValueError, match="Conflicting cadastral records"):
        cadastral_packets._parse_packet(raw, info, "parcel", "0034000", db())


def test_encumbrance_uses_exact_source_name_and_measure_without_guessing():
    item = elem(
        """<ROOT><ObjectRelation><ObjectCadastreNr>12345678901</ObjectCadastreNr><ObjectType>PARCEL</ObjectType></ObjectRelation><EncumbranceList><EncumbranceRowData><EncumbranceKind><EncumbranceKindId>9999999999</EncumbranceKindId><EncumbranceKindName>Avota nosaukums</EncumbranceKindName></EncumbranceKind><EncumbranceArea>0.0198</EncumbranceArea><EncumbranceMeasure>ha</EncumbranceMeasure></EncumbranceRowData></EncumbranceList></ROOT>"""
    )
    kind, reference, data = cadastral_records.cadastral_record("encumbrance", item)
    assert (kind, reference) == ("parcel", "12345678901")
    assert data["encumbranceCount"] == 1
    assert data["encumbrances"][0] == {
        "code": "9999999999",
        "name": "Avota nosaukums",
        "date": "",
        "area": 0.0198,
        "unit": "ha",
        "number": "",
    }
    item.find(N + "ObjectRelation/" + N + "ObjectType").text = "PARCEL PART"
    assert cadastral_records.cadastral_record("encumbrance", item) is None


def test_building_detail_keeps_wear_materials_areas_and_flags():
    item = elem("""<ROOT><BuildingBasicData><BuildingCadastreNr>12345678901001</BuildingCadastreNr><BuildingName>Nojume (patvaļīga būvniecība)</BuildingName><BuildingPregCount>12</BuildingPregCount><BuildingDeprecation>V4</BuildingDeprecation><BuildingDepValDate>2025-03-05</BuildingDepValDate><NotExist>Būve apvidū nav konstatēta</NotExist></BuildingBasicData>
      <BuildingTypeData><BuildingKind><BuildingKindId>11220101</BuildingKindId><BuildingKindName>Daudzdzīvokļu mājas ar koka ārsienām</BuildingKindName></BuildingKind></BuildingTypeData>
      <BuildingElementData>
        <ConstructionDataList><BuildingElementMaterialKindList><BuildingElementMaterialKind><MaterialKindName>Metāla loksnes</MaterialKindName></BuildingElementMaterialKind></BuildingElementMaterialKindList><BuildingElementName>Jumta segums</BuildingElementName><BuildingElementExploitYear>2012</BuildingElementExploitYear></ConstructionDataList>
        <ConstructionDataList><BuildingElementMaterialKindList><BuildingElementMaterialKind><MaterialKindName>Ķieģeļu mūris</MaterialKindName></BuildingElementMaterialKind></BuildingElementMaterialKindList><BuildingElementName>Pamati</BuildingElementName><BuildingElementExploitYear>1930</BuildingElementExploitYear></ConstructionDataList>
      </BuildingElementData>
      <BuildingAmountList><BuildingAmountData><BuildingAmountKind><AmountKindName>Būvtilpums</AmountKindName></BuildingAmountKind><BuildingAmountQuantity>1957</BuildingAmountQuantity><BuildingAmountMeasure><MeasureKindName>kub.m.</MeasureKindName></BuildingAmountMeasure></BuildingAmountData></BuildingAmountList>
      <BuildingOrPremiseGroupExplicationData><TotalArea>538.3</TotalArea><TotalAreaDetails><ExpedientArea>445.5</ExpedientArea><ExpedientAreaDetails><FlatTotalArea>445.5</FlatTotalArea><FlatTotalAreaDetails><FlatArea>445.5</FlatArea><FlatAreaDetails><LivingArea>292.9</LivingArea><FlatAuxArea>152.6</FlatAuxArea></FlatAreaDetails></FlatTotalAreaDetails></ExpedientAreaDetails><SharedArea>92.8</SharedArea></TotalAreaDetails></BuildingOrPremiseGroupExplicationData>
      <ImprovementItemData><ImprovementList><ImprovementData><ImprovementTypeName>Gāzes apgāde</ImprovementTypeName></ImprovementData><ImprovementData><ImprovementTypeName>Elektroapgāde</ImprovementTypeName></ImprovementData></ImprovementList></ImprovementItemData>
      <ObjectRelation><ObjectCadastreNr>12345678901</ObjectCadastreNr><ObjectType>PARCEL</ObjectType></ObjectRelation></ROOT>""")
    _, _, facts = cadastral_records.cadastral_record("building", item)
    assert facts["wearGroup"] == "V4" and facts["wearDate"] == "2025-03-05"
    assert facts["premiseGroupCount"] == 12 and facts["volumeM3"] == 1957
    assert [e["name"] for e in facts["elements"]] == ["Pamati", "Jumta segums"]  # canonical order
    assert facts["elements"][1] == {
        "name": "Jumta segums",
        "materials": ["Metāla loksnes"],
        "year": 2012,
    }
    assert facts["areas"] == {
        "total": 538.3,
        "useful": 445.5,
        "flats": 445.5,
        "living": 292.9,
        "flatAuxiliary": 152.6,
        "shared": 92.8,
    }
    assert facts["improvements"] == ["Elektroapgāde", "Gāzes apgāde"]
    assert (
        facts["unauthorised"]
        and facts["notExisting"]
        and facts["kindName"].startswith("Daudzdzīvokļu")
    )
    item.find(f"{N}BuildingBasicData/{N}BuildingDeprecation").text = "40"
    _, _, facts = cadastral_records.cadastral_record("building", item)
    assert facts["wearPercent"] == 40 and "wearGroup" not in facts


def test_new_resources_keep_relations_and_owner_types_only():
    group = elem(
        """<ROOT><PremiseGroupBasicData><PremiseGroupCadastreNr>12345678901001002</PremiseGroupCadastreNr><PremiseGroupName>Dzīvoklis</PremiseGroupName><PremiseGroupUseKind><PremiseGroupUseKindId>1122</PremiseGroupUseKindId><PremiseGroupUseKindName>Dzīvojamo telpu grupa</PremiseGroupUseKindName></PremiseGroupUseKind><PremiseGroupBuildingFloor>-1</PremiseGroupBuildingFloor><PremiseGroupPremiseCount>8</PremiseGroupPremiseCount><PremiseGroupArea>68.6</PremiseGroupArea></PremiseGroupBasicData><ObjectRelation><ObjectCadastreNr>12345678901001</ObjectCadastreNr><ObjectType>BUILDING</ObjectType></ObjectRelation></ROOT>"""
    )
    [(kind, key, facts)] = cadastral_records.cadastral_record("premisegroup", group)
    assert (kind, key) == ("premisegroup", "12345678901001:12345678901001002")
    assert facts["floor"] == -1 and facts["premises"] == 8 and facts["areaM2"] == 68.6
    prop = elem("""<ROOT><CadastreObjectIdData><PropertyKind>Dzīvokļa īpašums</PropertyKind><ProCadastreNr>12349093830</ProCadastreNr></CadastreObjectIdData><PropertyContentData><ObjectList>
      <ObjectData><ObjectKindData>Telpu grupa</ObjectKindData><ObjectCadastreNrData>12345678901001002</ObjectCadastreNrData></ObjectData>
      <ObjectData><ObjectKindData>Zemes vienība</ObjectKindData><ObjectCadastreNrData>12345678901</ObjectCadastreNrData><ShareParts>686</ShareParts><NrOfShares>4455</NrOfShares></ObjectData>
    </ObjectList></PropertyContentData></ROOT>""")
    rows = cadastral_records.cadastral_record("property", prop)
    assert rows[0][:2] == ("property", "12349093830")
    assert rows[0][2]["objects"][1] == {
        "type": "parcel",
        "reference": "12345678901",
        "share": [686, 4455],
    }
    assert [r[1] for r in rows[1:]] == ["12345678901001002:12349093830", "12345678901:12349093830"]
    owner = elem("""<ROOT><ObjectRelation><ObjectCadastreNr>12349093830</ObjectCadastreNr><ObjectType>PROPERTY</ObjectType></ObjectRelation><OwnershipStatusKindList>
      <OwnershipStatusKind><OwnershipStatus>Īpašnieks</OwnershipStatus><PersonStatus>fiziska persona</PersonStatus><PersonName>Never stored</PersonName></OwnershipStatusKind>
      <OwnershipStatusKind><OwnershipStatus>Īpašnieks</OwnershipStatus><PersonStatus>fiziska persona</PersonStatus></OwnershipStatusKind>
      <OwnershipStatusKind><OwnershipStatus>Īpašnieks</OwnershipStatus><PersonStatus>Jānis Paraudziņš</PersonStatus></OwnershipStatusKind>
    </OwnershipStatusKindList></ROOT>""")
    assert cadastral_records.cadastral_record("ownership", owner) == [
        ("property", "12349093830", {"owners": [["Īpašnieks", "fiziska persona"]]})
    ]
    mark = elem(
        """<ROOT><ObjectRelation><ObjectCadastreNr>12345678901</ObjectCadastreNr><ObjectType>PARCEL</ObjectType></ObjectRelation><MarkList><MarkRecData><MarkType>2008</MarkType><MarkDate>2019-06-03</MarkDate><MarkDescription>Daugava</MarkDescription></MarkRecData></MarkList></ROOT>"""
    )
    [(kind, ref, facts)] = cadastral_records.cadastral_record("mark", mark)
    assert (kind, ref, facts["marks"][0]["code"]) == ("parcel", "12345678901", "2008")


def test_child_rows_use_exact_prefix_range(tmp_path, monkeypatch):
    path = tmp_path / "premisegroup-0034000.sqlite"
    connection = sqlite3.connect(path)
    connection.executescript(
        "CREATE TABLE facts(kind TEXT, reference TEXT, value TEXT, PRIMARY KEY(kind,reference)); CREATE TABLE metadata(value TEXT);"
    )
    for ref in (
        "12345678901001:12345678901001001",
        "12345678901001:12345678901001002",
        "123456789010011:123456789010011001",
        "12345678901002:12345678901002001",
    ):
        connection.execute("INSERT INTO facts VALUES(?,?,?)", ("premisegroup", ref, '{"x": 1}'))
    connection.execute(
        "INSERT INTO metadata VALUES(?)", (json.dumps({"preparedAt": "2026-09-26", "etag": "x"}),)
    )
    connection.commit()
    connection.close()
    monkeypatch.setattr(cadastral_packets, "_shared_index", lambda resource, region: path)
    rows, source = cadastral_packets.child_facts(
        "premisegroup", "0034000", "premisegroup", "12345678901001"
    )
    assert [r for r, _ in rows] == ["12345678901001001", "12345678901001002"]
    assert "etag" not in source


def test_outdated_cache_version_rebuilds(tmp_path, monkeypatch):
    path = tmp_path / "building-0034000.sqlite"
    connection = sqlite3.connect(path)
    connection.executescript(
        "CREATE TABLE facts(kind TEXT, reference TEXT, value TEXT); CREATE TABLE metadata(value TEXT);"
    )
    connection.execute("INSERT INTO metadata VALUES(?)", (json.dumps({"etag": "same"}),))
    connection.commit()
    connection.close()
    monkeypatch.setattr(cadastral_packets, "_cache_path", lambda resource, region: path)

    def directory(resource):
        raise RuntimeError("refetch")

    monkeypatch.setattr(cadastral_packets, "open_archive", directory)
    with pytest.raises(RuntimeError, match="refetch"):
        cadastral_packets._ensure_index(
            "building", "0034000"
        )  # fresh mtime, but parser version 1 < 2
    assert (
        cadastral_packets._ensure_index("parcel", "0034000") == path
    )  # unchanged parser keeps the cache
