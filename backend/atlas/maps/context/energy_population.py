"""Offline, source-derived building energy and population map snapshots.

The map serving path reads prepared GeoJSON; it never fetches the upstream feeds.
Certificates for a building part or a proposed building must not colour a whole
existing building. CSP confidentiality buckets must not become exact counts.
"""

import csv
import json
import math
import re
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from datetime import date
from pathlib import Path

from pyproj import Transformer
from shapely import from_wkb
from shapely.geometry import mapping, shape
from shapely.ops import transform, unary_union

from ..cache import encode_snapshot, write_atomic

ENERGY_SOURCE = "https://data.gov.lv/dati/lv/dataset/bis_ygdi8jmgg-bneuijz7wiwq"
OBJECT_SOURCE = "https://data.gov.lv/dati/lv/dataset/bis_qbgz6cjn6lns86_-5svncq"
CADASTRE_SOURCE = (
    "https://data.gov.lv/dati/dataset/kadastra-informacijas-sistemas-atverti-telpiskie-dati"
)
POPULATION_SOURCE = "https://stat.gov.lv/en/statistics-themes/population/population/maps/k132-population-experimental-statistics"
WHOLE_BUILDINGS = frozenset(
    (
        "Visa ēka",
        "Dzīvojamā ēka",
        "Nedzīvojamā ēka",
        "Esoša ēka, kura ir lietošanā",
        "Esoša ēka pēc renovācijas",
        "Esoša ēka (bez ilgtermiņa lietošanas datiem)",
        "Liela publiska sektora ēkas",
    )
)
ENERGY_CLASSES = frozenset(("A+", "A", "B", "C", "D", "E", "F"))
TO_WGS84 = Transformer.from_crs(3857, 4326, always_xy=True).transform
LATVIA_BOUNDS = (20.8, 55.6, 28.4, 58.2)
CERTIFICATE_FIELDS = frozenset(
    (
        "Dokumenta_numurs",
        "Dokumenta_veids",
        "Statuss",
        "Izdosanas_datums",
        "Deriguma_termins",
        "Objekta_veids",
        "Objektu_identificejosie_kadastra_apzimejumi",
        "Ekas_energoefektivitates_klase",
        "Energoefektivitates_novertesanas_veids",
    )
)
LINK_FIELDS = frozenset(
    ("Energosertifikata_numurs", "Kadastra_objekta_veids", "Kadastra_objekta_apzimejums")
)
ENERGY_NOTE = "Pagaidu, projektēšanas, ēkas daļas, neskaidri un spēku zaudējuši sertifikāti nav iekrāsoti. Krāsojums rāda jaunāko atbilstošo sertifikātu, nevis pašreizējo rēķinu vai faktisko patēriņu."


def _text(value):
    return " ".join(str(value or "").split())[:300]


def _number(value):
    try:
        n = float(str(value).replace(",", "."))
        return n if math.isfinite(n) and n >= 0 else None
    except (ValueError, TypeError):
        return None


def _rows(stream, fields, limit=150_000):
    reader = csv.DictReader(stream)
    if not fields.issubset(reader.fieldnames or []):
        raise ValueError("Unexpected official CSV schema")
    for i, row in enumerate(reader):
        if i >= limit:
            raise ValueError("Official CSV row limit exceeded")
        yield row


def _date(value):
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _geometry(geom):
    if geom.geom_type not in ("Polygon", "MultiPolygon") or geom.is_empty or not geom.is_valid:
        raise ValueError("Invalid polygon geometry")
    w, s, e, n = geom.bounds
    if not all(math.isfinite(x) for x in (w, s, e, n)) or not (
        LATVIA_BOUNDS[0] <= w <= e <= LATVIA_BOUNDS[2]
        and LATVIA_BOUNDS[1] <= s <= n <= LATVIA_BOUNDS[3]
    ):
        raise ValueError("Geometry outside Latvia")

    def rounded(values):
        if isinstance(values[0], (int, float)):
            return [round(float(x), 7) for x in values]
        return [rounded(x) for x in values]

    result = mapping(geom)
    return {"type": result["type"], "coordinates": rounded(result["coordinates"])}


def _collection(features, source, **metadata):
    if not features:
        raise ValueError("Refusing to publish an empty snapshot")
    bounds = [math.inf, math.inf, -math.inf, -math.inf]
    for f in features:
        w, s, e, n = shape(f["geometry"]).bounds
        bounds = [min(bounds[0], w), min(bounds[1], s), max(bounds[2], e), max(bounds[3], n)]
    return {
        "type": "FeatureCollection",
        "features": features,
        "metadata": {"source": source, "count": len(features), "bounds": bounds, **metadata},
    }


def _certificate_links(object_stream):
    """Certificate number -> {(cadastral object kind, cadastral designation)}."""
    links = defaultdict(set)
    for row in _rows(object_stream, LINK_FIELDS):
        document = _text(row["Energosertifikata_numurs"])
        links[document].add(
            (_text(row["Kadastra_objekta_veids"]), _text(row["Kadastra_objekta_apzimejums"]))
        )
    return links


def _exclusion(row, issued, expiry, today):
    """Why a certificate cannot colour a whole existing building, or None."""
    if (
        row["Statuss"].casefold() != "ir spēkā"
        or not expiry
        or expiry < today
        or not issued
        or issued > today
    ):
        return "notCurrent"
    if (
        "pagaidu" in _text(row["Dokumenta_veids"]).casefold()
        or "projekt" in row["Energoefektivitates_novertesanas_veids"].casefold()
    ):
        return "temporaryOrDesign"
    if row["Objekta_veids"] not in WHOLE_BUILDINGS:
        return "notExplicitWholeBuilding"
    if _text(row["Ekas_energoefektivitates_klase"]) not in ENERGY_CLASSES:
        return "missingClass"
    return None


def _certified_building(row, relations):
    """The single building both the link file and the certificate declare, or None."""
    ids = {ident for kind, ident in relations if kind == "Ēka" and re.fullmatch(r"\d{14}", ident)}
    declared = {
        v.strip()
        for v in row["Objektu_identificejosie_kadastra_apzimejumi"].split(";")
        if re.fullmatch(r"\d{14}", v.strip())
    }
    if len(ids) != 1 or ids != declared or any(kind == "Telpu grupa" for kind, _ in relations):
        return None
    return next(iter(ids))


def _certificate_facts(row, reference, document, issued, expiry):
    return {
        "cadastralReference": reference,
        "energyClass": _text(row["Ekas_energoefektivitates_klase"]),
        "documentNumber": document,
        "documentType": _text(row["Dokumenta_veids"]),
        "sourceStatus": _text(row["Statuss"]),
        "validity": "current",
        "issuedAt": issued.isoformat(),
        "expiresAt": expiry.isoformat(),
        "assessmentType": _text(row.get("Novertejuma_veids")),
        "assessmentPurpose": _text(row["Energoefektivitates_novertesanas_veids"]),
        "buildingType": _text(row.get("Ekas_veids")),
        "address": _text(row.get("Objekta_adrese")),
        "heatingKwhM2Year": _number(row.get("Energija_apkurei_kwh_m_2_gada")),
        "referenceAreaM2": _number(row.get("References_platiba_m2")),
    }


def _current_certificates(energy_stream, links, today, excluded):
    """Eligible certificates per building, conflicting duplicates and the row count."""
    candidates = defaultdict(dict)
    conflicts = set()
    scanned = 0
    for row in _rows(energy_stream, CERTIFICATE_FIELDS):
        scanned += 1
        issued, expiry = _date(row["Izdosanas_datums"]), _date(row["Deriguma_termins"])
        reason = _exclusion(row, issued, expiry, today)
        if reason:
            excluded[reason] += 1
            continue
        document = _text(row["Dokumenta_numurs"])
        reference = _certified_building(row, links.get(document, set()))
        if reference is None:
            excluded["ambiguousBuildingRelation"] += 1
            continue
        facts = _certificate_facts(row, reference, document, issued, expiry)
        previous = candidates[reference].get(document)
        if previous is not None and previous != facts:
            conflicts.add((reference, document))
        candidates[reference][document] = facts
    return candidates, conflicts, scanned


def _unconflicted(reference, records, conflicts):
    """Non-conflicting certificates for a building, latest first."""
    available = [r for doc, r in records.items() if (reference, doc) not in conflicts]
    available.sort(key=lambda r: (r["issuedAt"], r["documentNumber"]), reverse=True)
    return available


def _cadastre_metadata(db):
    return dict(db.execute("SELECT key,value FROM metadata"))


def _footprint(db, reference):
    """The building's WGS84 footprint from local VZD geometry, or None."""
    raw = db.execute(
        "SELECT geometry FROM features WHERE kind='buildings' AND reference=?", (reference,)
    ).fetchall()
    if not raw:
        return None
    # A source building can consist of multiple footprint pieces.
    return _geometry(transform(TO_WGS84, unary_union([from_wkb(r[0]) for r in raw])))


def _energy_feature(reference, facts, certificate_count, geometry):
    ident = "energy:" + reference
    properties = {
        "id": ident,
        "kind": "buildingEnergy",
        "title": facts["address"] or "Ēka " + reference,
        **facts,
        "certificateCount": certificate_count,
    }
    return {
        "type": "Feature",
        "id": ident,
        "geometry": geometry,
        "properties": {k: v for k, v in properties.items() if v is not None and v != ""},
    }


def _energy_features(db, candidates, conflicts, excluded):
    features = []
    for reference, records in sorted(candidates.items()):
        available = _unconflicted(reference, records, conflicts)
        if not available:
            excluded["conflictingAssessments"] += 1
            continue
        geometry = _footprint(db, reference)
        if geometry is None:
            excluded["missingFootprint"] += 1
            continue
        features.append(_energy_feature(reference, available[0], len(available), geometry))
    return features


def building_energy_collection(energy_stream, object_stream, cadastre_path, source, today=None):
    """Latest current non-temporary whole-building certificate, exact VZD join."""
    today = today or date.today()
    links = _certificate_links(object_stream)
    excluded = Counter()
    candidates, conflicts, scanned = _current_certificates(energy_stream, links, today, excluded)
    path = Path(cadastre_path).resolve()
    with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as db:
        if _cadastre_metadata(db).get("complete") != "true":
            raise ValueError("Local cadastral geometry is incomplete")
        features = _energy_features(db, candidates, conflicts, excluded)
        geometry_generation = _cadastre_metadata(db).get("generation")
    return _collection(
        features,
        source,
        asOf=today.isoformat(),
        inputRows=scanned,
        excluded=dict(excluded),
        coverage="Ēkas ar spēkā esošu visas ēkas energosertifikātu un precīzu kadastra sakritību.",
        geometrySource={
            "publisher": "Valsts zemes dienests",
            "url": CADASTRE_SOURCE,
            "licence": "CC BY 4.0",
            "generation": geometry_generation,
        },
        note=ENERGY_NOTE,
    )


def _population_cells(payload):
    """The parallel (codes, geometries, values) arrays as rows."""
    arrays = [payload.get(key) for key in ("codes", "geoms", "data")]
    if (
        not all(isinstance(array, list) for array in arrays)
        or len({len(array) for array in arrays}) != 1
        or len(arrays[0]) > 100_000
    ):
        raise ValueError("Mismatched or oversized population arrays")
    return list(zip(*arrays, strict=True))


def _published_population(raw_value):
    """The published count; 5 is the source's code for a confidential 1–10."""
    if not re.fullmatch(r"\d+", str(raw_value)):
        raise ValueError("Unexpected population value; refusing to coerce missing data")
    value = int(raw_value)
    if value > 100_000 or (0 < value <= 10 and value != 5):
        raise ValueError("Population confidentiality rule changed")
    return value


def _population_feature(code, value, geometry, period):
    suppressed = value == 5
    low, high = (1, 10) if suppressed else (value, value)
    label = "1–10" if suppressed else str(value)
    ident = "population:" + code
    properties = {
        "id": ident,
        "kind": "populationDensity",
        "title": label + " iedzīvotāji · 1 km²",
        "gridCode": code,
        "referenceDate": period,
        "year": int(period[:4]),
        "populationLabel": label,
        "populationLow": low,
        "populationHigh": high,
        "densityLabel": label + " iedz./km²",
        "densityLow": low,
        "densityHigh": high,
        "suppressed": suppressed,
        "cellKm2": 1,
        "experimental": True,
    }
    if not suppressed:
        properties["population"] = value
        properties["densityPerKm2"] = value
    return {"type": "Feature", "id": ident, "geometry": geometry, "properties": properties}


def population_density_collection(payload, spatial_metadata, source):
    """Keep publisher polygons and the 1–10-person confidentiality interval."""
    if spatial_metadata.get("su_id") != "20" or "1 km" not in spatial_metadata.get("name", ""):
        raise ValueError("Expected the official 1 km population grid")
    cells = _population_cells(payload)
    period = source.get("referenceDate", "")
    if not _date(period):
        raise ValueError("Missing population reference date")
    features, seen = [], set()
    for code, raw_geometry, raw_value in cells:
        if (
            not isinstance(code, str)
            or not re.fullmatch(r"1kmX\d{3,4}Y\d{3,4}", code)
            or code in seen
        ):
            raise ValueError("Invalid or duplicate population grid identity")
        seen.add(code)
        value = _published_population(raw_value)
        geometry = _geometry(shape(json.loads(raw_geometry)))
        if geometry["type"] != "Polygon":
            raise ValueError("Expected official grid polygons")
        features.append(_population_feature(code, value, geometry, period))
    return _collection(
        features,
        source,
        year=int(period[:4]),
        resolutionMeters=1000,
        suppressedCount=sum(feature["properties"]["suppressed"] for feature in features),
        totalSourceGridCells=int(payload["cnt"]),
        coverage="CSP publicētās 1 km² režģa šūnas ar iedzīvotāju skaitu; eksperimentālā statistika.",
        note="1–10 iedzīvotāji avotā aizstāti ar 5; šeit saglabāts intervāls. Neiekrāsota šūna nav apgalvojums par nulli. Šūnas nenorāda iedzīvotāju precīzas adreses vai cilvēku plūsmu.",
    )


def publish(collection, path):
    """Replace only a fully validated snapshot; a failed refresh keeps old data."""
    raw = encode_snapshot(collection, 80 * 1024 * 1024, "Snapshot size budget exceeded")
    write_atomic(path, raw)
    return {"path": str(path), "count": collection["metadata"]["count"], "bytes": len(raw)}
