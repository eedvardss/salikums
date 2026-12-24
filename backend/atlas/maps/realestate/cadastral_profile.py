"""Exact, typed VZD property facts from bounded municipal open-data ZIP members.

The spatial index supplies an object's official municipal packet, never a name or
prefix guess. HTTP Range + ETag pinning avoids national downloads; only allowlisted
facts are atomically indexed. Fiscal/universal values stay distinct from prices.
"""

import io
import json
import math
import os
import re
import sqlite3
import struct
import threading
import time
import uuid
import xml.etree.ElementTree as ET
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, date, datetime
from typing import Literal
from urllib.request import HTTPRedirectHandler, Request, build_opener

from fastapi import APIRouter, HTTPException, Response

from ...core.crawler import USER_AGENT
from ...core.paths import RUNTIME

router = APIRouter(prefix="/api/v1/map/cadastre/profile", tags=["map"])
SOURCE = "https://data.gov.lv/dati/dataset/kadastra-informacijas-sistemas-atvertie-dati"
BASE = "https://data.gov.lv/dati/dataset/be841486-4af9-4d38-aa14-6502a2ddb517/resource/"
RESOURCES = {
    "parcel": ("1618f19a-c818-4966-8183-a2e3c108597a", "Parcel"),
    "building": ("9fe29b57-07cd-4458-b22c-b0b9f2bc8915", "Building"),
    "valuation": ("35a2dbfa-e4b9-41d5-88d0-e1393115dcb1", "Valuation"),
    "encumbrance": ("ca8a415c-a894-427f-b14d-d1e44c582620", "Encumbrance"),
    "property": ("931e6299-61ba-477b-ba8d-f0fb30db9667", "Property"),
    "ownership": ("a0d801da-8eb0-4426-9087-50e8139bce39", "Ownership"),
    "premisegroup": ("5d8b1cfa-1e67-4b77-a6ac-b4e37eba0d7e", "PremiseGroup"),
    "mark": ("9417c9f2-5961-492d-8606-ca84a5b41386", "Mark"),
}
# Bump when a resource's retained facts change, so cached indexes rebuild.
VERSIONS = {"building": 2}
ROOT = RUNTIME / "cadastral-profiles"
NS = "{http://ivis.eps.gov.lv/XMLSchemas/100007/CadastreRegistry/v1-0}"
MAX_COMPRESSED = 64 * 1024 * 1024
MAX_EXPANDED = 1400 * 1024 * 1024
MAX_SECONDS = 120
TTL = 24 * 3600
_LOCK = threading.Lock()
_FLIGHTS = {}
_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="cadastral-profile")
_WORKERS = threading.BoundedSemaphore(2)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Unexpected cadastral source redirect")


_HTTP = build_opener(_NoRedirect())


def _range(url, value, etag=None, budget=65536):
    headers = {"Range": value, "User-Agent": USER_AGENT}
    if etag:
        headers["If-Match"] = etag
    started = time.monotonic()
    with _HTTP.open(Request(url, headers=headers), timeout=12) as reply:
        if reply.status != 206:
            raise ValueError("Source does not support bounded ranges")
        match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", reply.headers.get("Content-Range", ""))
        if not match or int(match[2]) - int(match[1]) + 1 > budget:
            raise ValueError("Invalid source range")
        token = reply.headers.get("ETag", "")
        if not token or (etag and token != etag):
            raise ValueError("Source changed during read")
        chunks = []
        size = 0
        while True:
            chunk = reply.read(min(65536, budget + 1 - size))
            if not chunk:
                break
            size += len(chunk)
            if size > budget or time.monotonic() - started > 45:
                raise ValueError("Cadastral download budget exceeded")
            chunks.append(chunk)
        if size != int(match[2]) - int(match[1]) + 1:
            raise ValueError("Truncated source range")
        return b"".join(chunks), token, tuple(map(int, match.groups()))


def _directory(resource):
    rid, stem = RESOURCES[resource]
    url = f"{BASE}{rid}/download/{stem.lower()}.zip"
    tail, etag, span = _range(url, "bytes=-65536")
    pos = tail.rfind(b"PK\x05\x06")
    if pos < 0 or pos + 22 > len(tail):
        raise ValueError("Missing ZIP directory")
    footer = struct.unpack("<4s4H2LH", tail[pos : pos + 22])
    _, disk, central_disk, on_disk, count, size, start, comment = footer
    if (
        disk
        or central_disk
        or on_disk != count
        or not 1 <= count <= 300
        or size > 100_000
        or comment
    ):
        raise ValueError("Unsupported ZIP directory")
    if start + size > span[2] - 22:
        raise ValueError("Invalid ZIP directory range")
    central, _, actual = _range(url, f"bytes={start}-{start + size - 1}", etag, 100_000)
    if actual != (start, start + size - 1, span[2]):
        raise ValueError("Wrong directory range")
    # Rebase central-directory offset only; local member offsets remain original.
    rebased = struct.pack("<4s4H2LH", *footer[:6], 0, 0)
    with zipfile.ZipFile(io.BytesIO(central + rebased)) as archive:
        infos = archive.infolist()
    return url, etag, span[2], infos


def _member(url, etag, total, info):
    if info.compress_type != zipfile.ZIP_DEFLATED or info.flag_bits & 1:
        raise ValueError("Unsupported member encoding")
    if not 0 < info.compress_size <= MAX_COMPRESSED or not 0 < info.file_size <= MAX_EXPANDED:
        raise ValueError("Municipal packet exceeds budget")
    raw, _, span = _range(url, f"bytes={info.header_offset}-{info.header_offset + 29}", etag, 30)
    if span != (info.header_offset, info.header_offset + 29, total):
        raise ValueError("Wrong member header range")
    header = struct.unpack("<4s5H3I2H", raw)
    if header[0] != b"PK\x03\x04" or header[3] != 8:
        raise ValueError("Invalid member header")
    start = info.header_offset + 30 + header[-2] + header[-1]
    end = start + info.compress_size - 1
    if end >= total:
        raise ValueError("Invalid member extent")
    compressed, _, actual = _range(url, f"bytes={start}-{end}", etag, MAX_COMPRESSED)
    if actual != (start, end, total):
        raise ValueError("Wrong member range")
    return compressed


def _text(element, path):
    value = element.findtext("/".join(NS + part for part in path.split("/")), "")
    return value.strip()[:600]


def _number(value):
    try:
        if isinstance(value, bool) or not re.fullmatch(r"\d+(?:\.\d+)?", str(value)):
            return None
        number = float(value)
        return number if math.isfinite(number) and number >= 0 else None
    except (ValueError, TypeError):
        return None


def _date(value):
    try:
        return date.fromisoformat(value).isoformat()
    except (ValueError, TypeError):
        return ""


def _int(value, low=0, high=100_000):
    return int(value) if re.fullmatch(r"-?\d{1,6}", value) and low <= int(value) <= high else None


# Explication areas (BuildingOrPremiseGroupExplicationData) in source nesting order.
AREAS = {
    "TotalArea": "total",
    "ExpedientArea": "useful",
    "FlatTotalArea": "flats",
    "LivingArea": "living",
    "FlatAuxArea": "flatAuxiliary",
    "FlatOuterArea": "flatOuter",
    "NonlivingTotalArea": "nonResidential",
    "SharedArea": "shared",
}


ELEMENT_ORDER = [
    "Pamati",
    "Sienas (vertikālā konstrukcija)",
    "Pārsegumi",
    "Jumta nesošā konstrukcija",
    "Jumta segums",
    "Fasāde",
    "Inženierbūve",
    "Neklasificēts",
]


def _building_detail(element, basic):
    facts = _wear(basic)
    count = _int(_text(basic, "BuildingPregCount"))
    if count is not None:
        facts["premiseGroupCount"] = count
    kind = _text(element, "BuildingTypeData/BuildingKind/BuildingKindName")
    if kind:
        facts["kindName"] = kind
    if elements := _construction_elements(element):
        facts["elements"] = elements
    if volume := _volume(element):
        facts["volumeM3"] = volume
    if areas := _explication_areas(element):
        facts["areas"] = areas
    improvements = [
        _text(row, "ImprovementTypeName")
        for row in element.findall(
            f"{NS}ImprovementItemData/{NS}ImprovementList/{NS}ImprovementData"
        )
    ]
    if any(improvements):
        facts["improvements"] = sorted({i for i in improvements if i})[:30]
    # VZD records unauthorised construction in the official building name.
    if "patvaļīga būvniecība" in _text(basic, "BuildingName").lower():
        facts["unauthorised"] = True
    return facts


def _wear(basic):
    facts = {}
    wear = _text(basic, "BuildingDeprecation")
    # Groups V1–V5 are MK 2020-02-18 Nr. 103, annex 6; a few objects carry a bare percentage.
    if re.fullmatch(r"V[1-5]", wear):
        facts["wearGroup"] = wear
    elif _int(wear, 0, 100) is not None:
        facts["wearPercent"] = int(wear)
    if wear and _date(_text(basic, "BuildingDepValDate")):
        facts["wearDate"] = _date(_text(basic, "BuildingDepValDate"))
    return facts


def _construction_elements(element):
    elements = []
    for row in element.findall(f"{NS}BuildingElementData/{NS}ConstructionDataList"):
        name = _text(row, "BuildingElementName")
        materials = [
            _text(m, "MaterialKindName")
            for m in row.findall(
                f"{NS}BuildingElementMaterialKindList/{NS}BuildingElementMaterialKind"
            )
        ]
        year = _int(_text(row, "BuildingElementExploitYear"), 1000, 2100)
        if name and (any(materials) or year):
            elements.append(
                {"name": name, "materials": [m for m in materials if m][:6], "year": year}
            )
    # Canonical order: duplicate source records list the same elements in varying order.
    elements.sort(
        key=lambda e: (
            ELEMENT_ORDER.index(e["name"]) if e["name"] in ELEMENT_ORDER else 99,
            e["name"],
        )
    )
    return elements[:20]


def _volume(element):
    """The last published construction volume in cubic metres, or None."""
    volume = None
    for row in element.findall(f"{NS}BuildingAmountList/{NS}BuildingAmountData"):
        amount = _number(_text(row, "BuildingAmountQuantity"))
        if (
            _text(row, "BuildingAmountKind/AmountKindName") == "Būvtilpums"
            and _text(row, "BuildingAmountMeasure/MeasureKindName") == "kub.m."
            and amount
        ):
            volume = amount
    return volume


def _explication_areas(element):
    explication = element.find(f"{NS}BuildingOrPremiseGroupExplicationData")
    if explication is None:
        return {}
    areas = {}
    for tag, target in AREAS.items():
        found = explication.find(f".//{NS}{tag}")
        number = _number((found.text or "").strip()) if found is not None else None
        if number is not None:
            areas[target] = number
    return areas


PERSONS = ("fiziska persona", "juridiska persona", "valsts", "pašvaldība", "cits")
STATUSES = (
    "Īpašnieks",
    "Tiesiskais valdītājs",
    "Lietotājs",
    "Apbūves tiesīgais (īpašnieks)",
    "Apbūves tiesīgais (tiesiskais valdītājs)",
)
PROPERTY_OBJECTS = {
    "Zemes vienība": "parcel",
    "Būve": "building",
    "Būve(FSO)": "building",
    "Telpu grupa": "premisegroup",
}
OBJECT_PATTERNS = {
    "parcel": r"\d{11}",
    "property": r"\d{11}",
    "building": r"\d{14}",
    "premisegroup": r"\d{17}",
}


def _relation(element, allowed):
    kind = _text(element, "ObjectRelation/ObjectType").lower().replace(" ", "")
    reference = _text(element, "ObjectRelation/ObjectCadastreNr")
    if kind in allowed and re.fullmatch(OBJECT_PATTERNS[kind], reference):
        return kind, reference
    return None


def _premisegroup_rows(element):
    basic = element.find(f"{NS}PremiseGroupBasicData")
    relation = _relation(element, ("building",))
    if basic is None or relation is None:
        return None
    reference = _text(basic, "PremiseGroupCadastreNr")
    if not re.fullmatch(r"\d{17}", reference):
        return None
    facts = {"reference": reference}
    for target, field in [
        ("name", "PremiseGroupName"),
        ("useCode", "PremiseGroupUseKind/PremiseGroupUseKindId"),
        ("use", "PremiseGroupUseKind/PremiseGroupUseKindName"),
        ("acceptedYears", "PremiseGroupAcceptionYears"),
    ]:
        if value := _text(basic, field):
            facts[target] = value[:200]
    floor = _int(_text(basic, "PremiseGroupBuildingFloor"), -10, 200)
    premises = _int(_text(basic, "PremiseGroupPremiseCount"))
    area = _number(_text(basic, "PremiseGroupArea"))
    facts.update(
        {
            k: v
            for k, v in [("floor", floor), ("premises", premises), ("areaM2", area)]
            if v is not None
        }
    )
    # Child rows are keyed "<building>:<group>" for an indexed range lookup.
    return [("premisegroup", f"{relation[1]}:{reference}", facts)]


def _property_rows(element):
    reference = _text(element, "CadastreObjectIdData/ProCadastreNr")
    kind = _text(element, "CadastreObjectIdData/PropertyKind")
    if not re.fullmatch(r"\d{11}", reference) or not kind:
        return None
    objects = _property_objects(element)
    facts = {"reference": reference, "kind": kind, "objects": objects[:500]}
    if division := _text(element, "CadastreObjectIdData/ShareFlatProperty"):
        facts["division"] = division
    # One summary row plus "<object>:<property>" index rows for reverse lookup.
    return [("property", reference, facts)] + [
        ("property", f"{o['reference']}:{reference}", {}) for o in objects[:500]
    ]


def _property_objects(element):
    objects = []
    for row in element.findall(f"{NS}PropertyContentData/{NS}ObjectList/{NS}ObjectData"):
        typ = PROPERTY_OBJECTS.get(_text(row, "ObjectKindData"))
        ref = _text(row, "ObjectCadastreNrData")
        if typ and re.fullmatch(OBJECT_PATTERNS[typ], ref):
            parts, total = (
                _int(_text(row, "ShareParts"), 0, 10**9),
                _int(_text(row, "NrOfShares"), 1, 10**9),
            )
            share = [parts, total] if parts is not None and total else None
            objects.append({"type": typ, "reference": ref, "share": share})
    return objects


def _ownership_rows(element):
    relation = _relation(element, ("property", "building"))
    if relation is None:
        return None
    owners = []
    for row in element.findall(f"{NS}OwnershipStatusKindList/{NS}OwnershipStatusKind"):
        status, person = _text(row, "OwnershipStatus"), _text(row, "PersonStatus")
        # Only the public legal status and person type exist in the source; no names.
        if status in STATUSES and person in PERSONS and [status, person] not in owners:
            owners.append([status, person])
    return [(*relation, {"owners": owners[:20]})]


def _mark_rows(element):
    relation = _relation(element, ("parcel", "building", "property"))
    if relation is None:
        return None
    marks = []
    for row in element.findall(f"{NS}MarkList/{NS}MarkRecData"):
        code, name = _text(row, "MarkType"), _text(row, "MarkDescription")
        if re.fullmatch(r"\d{2,4}", code) and name:
            marks.append(
                {
                    "code": code,
                    "name": name,
                    "date": _date(_text(row, "MarkDate")),
                    "area": _number(_text(row, "MarkArea")),
                }
            )
    return [(*relation, {"marks": marks[:50]})] if marks else None


# Resources whose items may yield several index rows each.
NEW_RECORDS = {
    "premisegroup": _premisegroup_rows,
    "property": _property_rows,
    "ownership": _ownership_rows,
    "mark": _mark_rows,
}


def _new_record(resource, element):
    rows = NEW_RECORDS.get(resource)
    if rows is None:
        raise ValueError("Unknown cadastral resource")
    return rows(element)


def _object_relation(element):
    """The (kind, reference) of a parcel or building relation, or None."""
    kind = _text(element, "ObjectRelation/ObjectType")
    reference = _text(element, "ObjectRelation/ObjectCadastreNr")
    if kind not in ("PARCEL", "BUILDING") or not re.fullmatch(
        r"\d{11}" if kind == "PARCEL" else r"\d{14}", reference
    ):
        return None
    return kind.lower(), reference


def _encumbrance_record(element):
    relation = _object_relation(element)
    if relation is None:
        return None
    items = []
    for row in element.findall(f"{NS}EncumbranceList/{NS}EncumbranceRowData"):
        code = _text(row, "EncumbranceKind/EncumbranceKindId")
        name = _text(row, "EncumbranceKind/EncumbranceKindName")
        if not code or not name:
            continue
        items.append(
            {
                "code": code,
                "name": name,
                "date": _date(_text(row, "EncumbranceEstablishDate")),
                "area": _number(_text(row, "EncumbranceArea")),
                "unit": _text(row, "EncumbranceMeasure"),
                "number": _text(row, "EncumbranceNr"),
            }
        )
    return *relation, {"encumbrances": items[:100], "encumbranceCount": len(items)}


def _valuation_record(element):
    relation = _object_relation(element)
    if relation is None:
        return None
    values = []
    for row in element.findall(f"{NS}ValuationDataList/{NS}ValuationRowData"):
        typ = _text(row, "ValueType")
        amount = _number(_text(row, "ObjectCadastralValue"))
        dated = _date(_text(row, "ObjectCadastralValueDate"))
        # Forecast/projected values are deliberately not represented as current.
        if typ in ("fisc", "univ") and amount is not None and dated:
            values.append(
                {
                    "kind": typ,
                    "amount": amount,
                    "date": dated,
                    "description": _text(row, "ValDescription"),
                }
            )
    return *relation, {"values": values}


RELATION_RECORDS = {"encumbrance": _encumbrance_record, "valuation": _valuation_record}

BUILDING_TEXTS = [
    ("name", "BuildingName"),
    ("useCode", "BuildingUseKind/BuildingUseKindId"),
    ("use", "BuildingUseKind/BuildingUseKindName"),
    ("useStartYear", "BuildingExploitYear"),
    ("acceptedYears", "BuildingAcceptionYears"),
    ("surveyDate", "BuildingSurveyDate"),
]
BUILDING_FLAGS = [
    ("Prereg", "preregistered"),
    ("NotExist", "notExisting"),
    ("NotForLandBook", "notForLandBook"),
]
BUILDING_NUMBERS = {
    "footprintM2": "BuildingConstrArea",
    "floors": "BuildingGroundFloors",
    "undergroundFloors": "BuildingUndergroundFloors",
}


def _record(resource, element):
    if resource in NEW_RECORDS:
        return _new_record(resource, element)
    if resource in RELATION_RECORDS:
        return RELATION_RECORDS[resource](element)
    return _register_record(resource, element)


def _register_record(resource, element):
    """A parcel or building record from its own register resource."""
    stem = resource.title()
    basic = element.find(f"{NS}{stem}BasicData")
    if basic is None:
        return None
    reference = _text(basic, stem + "CadastreNr")
    if not re.fullmatch(r"\d{11}" if resource == "parcel" else r"\d{14}", reference):
        return None
    mappings = {"areaM2": stem + "Area"}
    if resource == "building":
        mappings.update(BUILDING_NUMBERS)
        facts = _building_facts(element, basic)
    else:
        facts = _parcel_facts(element)
    for target, field in mappings.items():
        number = _number(_text(basic, field))
        if number is not None:
            facts[target] = number
    return resource, reference, facts


def _building_facts(element, basic):
    facts = {target: value for target, field in BUILDING_TEXTS if (value := _text(basic, field))}
    facts.update({target: True for field, target in BUILDING_FLAGS if _text(basic, field)})
    facts.update(_building_detail(element, basic))
    # Explicit source relation only: not cadastral-prefix inference.
    relations = [
        _text(relation, "ObjectCadastreNr")
        for relation in element.findall(f"{NS}ObjectRelation")
        if _text(relation, "ObjectType") == "PARCEL"
    ]
    relations = [cad for cad in relations if re.fullmatch(r"\d{11}", cad)]
    if relations:
        facts["parcelReferences"] = sorted(set(relations))
    return facts


def _parcel_facts(element):
    purposes = []
    for purpose in element.findall(f"{NS}LandPurposeList/{NS}LandPurposeData"):
        name = _text(purpose, "LandPurposeKind/LandPurposeKindName")
        code = _text(purpose, "LandPurposeKind/LandPurposeKindId")
        area = _number(_text(purpose, "LandPurposeArea"))
        if name and code:
            purposes.append({"code": code, "name": name, "areaM2": area})
    facts = {"purposes": purposes[:30]}
    surveys = [
        _date(_text(e, "SurveyDate")) for e in element.findall(f"{NS}SurveyList/{NS}SurveyData")
    ]
    if any(surveys):
        facts["surveyDate"] = max(surveys)
    return facts


PACKET_METADATA = ("PreparedDate", "PacketId", "FilePartCount", "FilePartNr", "ATVK")
MAX_RECORDS = 4_000_000


class _PacketReader:
    """Streams one inflated municipal XML packet into the facts table within its budgets."""

    def __init__(self, info, resource, db):
        self.info = info
        self.resource = resource
        self.db = db
        self.parser = ET.XMLPullParser(events=("start", "end"))
        self.expanded = self.checksum = self.count = 0
        self.started = time.monotonic()
        self.stack = []
        self.metadata = {}
        self.prior_tail = b""
        self.root_tag = NS + RESOURCES[resource][1] + "FullData"
        self.expected_item = RESOURCES[resource][1] + "ItemData"

    def feed(self, raw):
        self._account(raw)
        self.parser.feed(raw)
        for event, element in self.parser.read_events():
            if event == "start":
                self._open(element)
            else:
                self._close(element)

    def _account(self, raw):
        """Track size and CRC, enforce the expansion/time budgets and refuse DTDs."""
        self.expanded += len(raw)
        self.checksum = zlib.crc32(raw, self.checksum)
        if (
            self.expanded > min(self.info.file_size, MAX_EXPANDED)
            or time.monotonic() - self.started > MAX_SECONDS
        ):
            raise ValueError("Municipal XML budget exceeded")
        scan = self.prior_tail + raw
        self.prior_tail = scan[-16:]
        if b"<!DOCTYPE" in scan or b"<!ENTITY" in scan:
            raise ValueError("DTD is not allowed")

    def _open(self, element):
        if not self.stack and element.tag != self.root_tag:
            raise ValueError("Wrong source XML schema")
        self.stack.append(element)

    def _close(self, element):
        tag = element.tag.removeprefix(NS)
        if len(self.stack) == 2 and tag in PACKET_METADATA:
            self.metadata[tag] = element.text or ""
        if tag == self.expected_item:
            record = _record(self.resource, element)
            for kind, ref, facts in [record] if isinstance(record, tuple) else record or []:
                self._store(kind, ref, facts)
            self.stack[-2].remove(element)
            element.clear()
        self.stack.pop()

    def _store(self, kind, ref, facts):
        payload = json.dumps(facts, ensure_ascii=False, allow_nan=False)
        try:
            self.db.execute("INSERT INTO facts VALUES(?,?,?)", (kind, ref, payload))
        except sqlite3.IntegrityError:
            # VZD repeats a few identical building records in Riga.
            # Deduplicate exact public facts only; never pick a winner
            # when two source records disagree about the same object.
            prior = self.db.execute(
                "SELECT value FROM facts WHERE kind=? AND reference=?", (kind, ref)
            ).fetchone()
            if prior is None or json.loads(prior[0]) != facts:
                raise ValueError("Conflicting cadastral records") from None
        self.count += 1
        if self.count > MAX_RECORDS:
            raise ValueError("Municipal record budget exceeded")


def _inflate(compressed, inflater, feed):
    """Inflate raw-deflate bytes in bounded steps, passing each piece to feed."""
    for offset in range(0, len(compressed), 65536):
        chunk = compressed[offset : offset + 65536]
        while chunk:
            feed(inflater.decompress(chunk, 2 * 1024 * 1024))
            chunk = inflater.unconsumed_tail
    feed(inflater.flush())


def _parse_packet(compressed, info, resource, region, db):
    reader = _PacketReader(info, resource, db)
    inflater = zlib.decompressobj(-15)
    _inflate(compressed, inflater, reader.feed)
    reader.parser.close()
    if (
        not inflater.eof
        or inflater.unused_data
        or reader.expanded != info.file_size
        or reader.checksum != info.CRC
    ):
        raise ValueError("Corrupt or truncated municipal packet")
    _check_packet_identity(reader.metadata, region)
    return reader.metadata


def _check_packet_identity(metadata, region):
    if metadata.get("ATVK") != region or not _date(metadata.get("PreparedDate", "")):
        raise ValueError("Wrong municipal packet identity")
    if metadata.get("FilePartCount") != "1" or metadata.get("FilePartNr") != "1":
        raise ValueError("Multi-part municipal packet not supported")


def _cache_path(resource, region):
    if resource not in RESOURCES or not re.fullmatch(r"\d{7}", region):
        raise ValueError("Invalid municipal identity")
    return ROOT / f"{resource}-{region}.sqlite"


def _ensure(resource, region):
    path = _cache_path(resource, region)
    prior = {}
    if path.exists():
        with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as db:
            prior = json.loads(db.execute("SELECT value FROM metadata").fetchone()[0])
    current = bool(prior) and prior.get("version", 1) == VERSIONS.get(resource, 1)
    if current and time.time() - path.stat().st_mtime < TTL:
        return path
    url, etag, total, infos = _directory(resource)
    if current and prior.get("etag") == etag:
        os.utime(path, None)
        return path
    stem = RESOURCES[resource][1]
    matches = [
        i
        for i in infos
        if re.fullmatch(rf"{stem}/{region}_\d{{8}}_\d+/[A-Fa-f0-9-]+\.xml", i.filename)
    ]
    if len(matches) != 1:
        raise ValueError("Missing or ambiguous municipal packet")
    info = matches[0]
    compressed = _member(url, etag, total, info)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix("." + uuid.uuid4().hex + ".tmp")
    try:
        with closing(sqlite3.connect(temp)) as db:
            db.executescript(
                "CREATE TABLE facts(kind TEXT, reference TEXT, value TEXT, PRIMARY KEY(kind,reference)); CREATE TABLE metadata(value TEXT);"
            )
            meta = _parse_packet(compressed, info, resource, region, db)
            source = {
                "name": "Valsts zemes dienests",
                "url": SOURCE,
                "licence": "CC-BY-4.0",
                "preparedAt": meta["PreparedDate"],
                "fetchedAt": datetime.now(UTC).isoformat(),
                "etag": etag,
                "version": VERSIONS.get(resource, 1),
            }
            db.execute("INSERT INTO metadata VALUES(?)", (json.dumps(source),))
            db.commit()
        os.replace(temp, path)
        return path
    finally:
        temp.unlink(missing_ok=True)


def _index(resource, region):
    key = (resource, region)
    with _LOCK:
        future = _FLIGHTS.get(key)
        if future is None:
            if not _WORKERS.acquire(blocking=False):
                raise ValueError("Cadastral imports busy")

            def task():
                try:
                    return _ensure(resource, region)
                finally:
                    _WORKERS.release()

            future = _POOL.submit(task)
            _FLIGHTS[key] = future
    try:
        return future.result(timeout=150)
    finally:
        if future.done():
            with _LOCK:
                if _FLIGHTS.get(key) is future:
                    del _FLIGHTS[key]


def _query(resource, region, sql, params):
    path = _index(resource, region)
    with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as db:
        rows = db.execute(sql, params).fetchall()
        source = json.loads(db.execute("SELECT value FROM metadata").fetchone()[0])
    source.pop("etag", None)
    source.pop("version", None)
    return rows, source


def load_facts(resource, region, kind, reference):
    rows, source = _query(
        resource, region, "SELECT value FROM facts WHERE kind=? AND reference=?", (kind, reference)
    )
    return json.loads(rows[0][0]) if rows else {}, source


def lookup_facts(resource, region, kind, references):
    """Exact facts for several references of one kind: {reference: facts}."""
    references = sorted(set(references))[:1000]
    marks = ",".join("?" * len(references))
    rows, source = _query(
        resource,
        region,
        f"SELECT reference, value FROM facts WHERE kind=? AND reference IN ({marks})",
        (kind, *references),
    )
    return {ref: json.loads(value) for ref, value in rows}, source


def child_facts(resource, region, kind, parent, limit=1000):
    """Rows keyed "<parent>:<child>" by the source's explicit relation."""
    rows, source = _query(
        resource,
        region,
        "SELECT reference, value FROM facts WHERE kind=? AND reference>? AND reference<? ORDER BY reference LIMIT ?",
        (kind, parent + ":", parent + ";", limit),
    )
    return [(ref.split(":", 1)[1], json.loads(value)) for ref, value in rows], source


def region_of(kind, reference):
    from ..vector.cadastre import connect

    with connect() as db:
        rows = db.execute(
            "SELECT DISTINCT region FROM features WHERE kind=? AND reference=? LIMIT 2",
            ("parcels" if kind == "parcel" else "buildings", reference),
        ).fetchall()
    if len(rows) != 1:
        raise HTTPException(404, "Kadastra objekta pašvaldība nav viennozīmīgi noteikta.")
    return rows[0][0]


def profile(kind, reference):
    region = region_of(kind, reference)
    result = {
        "kind": kind,
        "reference": reference,
        "facts": {},
        "values": [],
        "encumbrances": [],
        "encumbranceCount": 0,
        "sources": [],
        "unavailable": [],
    }
    for resource in (kind, "valuation", "encumbrance"):
        try:
            data, source = load_facts(resource, region, kind, reference)
            result["sources"].append(source)
            if resource == "valuation":
                result["values"] = data.get("values", [])
            elif resource == "encumbrance":
                result["encumbrances"] = data.get("encumbrances", [])
                result["encumbranceCount"] = data.get("encumbranceCount", 0)
            else:
                result["facts"] = data
        except Exception:  # noqa: BLE001 - one failed source is reported as unavailable
            result["unavailable"].append(resource)
    if len(result["unavailable"]) == 3:
        raise HTTPException(503, "Kadastra papilddati šobrīd nav pieejami.")
    return result


@router.get("/{kind}/{reference}")
def get_profile(kind: Literal["parcel", "building"], reference: str, response: Response):
    if not re.fullmatch(r"\d{11}" if kind == "parcel" else r"\d{14}", reference):
        raise HTTPException(400, "Nederīgs kadastra apzīmējums.")
    result = profile(kind, reference)
    response.headers["Cache-Control"] = (
        "no-store" if result["unavailable"] else "public, max-age=900"
    )
    return result
