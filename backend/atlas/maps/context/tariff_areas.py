"""Locality tariff indicators on official VZD cities/parishes, not network coverage."""

import json
import re
import threading
import unicodedata
from functools import lru_cache
from pathlib import Path

from shapely.geometry import Point, box, mapping, shape
from shapely.strtree import STRtree

from ...core.paths import RUNTIME

SNAPSHOT = RUNTIME / "utility-sources/boundaries.json"
BOUNDARY_SOURCE = "https://data.gov.lv/dati/dataset/varis-atvertie-dati/resource/b643b1b3-223f-4394-9beb-18524f8b0b82"
_MEMO_LOCK = threading.Lock()
_INDEX = None
_GROUPS = None


def normalise(value):
    value = unicodedata.normalize("NFC", value).casefold()
    value = re.sub(r"\bpagast(?:s|ā)\b|\bpag\.", "pagasts", value)
    return re.sub(r"\s+", " ", value).strip()


@lru_cache(maxsize=8192)
def name_forms(name):
    # Name inflections still require the official parent to contain the SPRK point.
    name = normalise(name)
    forms = {name}
    for ending, replacement in [("a", "as"), ("e", "es"), ("i", "u"), ("s", "a"), ("š", "ša")]:
        if name.endswith(ending):
            forms.add(name[: -len(ending)] + replacement)
    return forms


@lru_cache(maxsize=8192)
def _name_pattern(name):
    forms = sorted(name_forms(name), key=len, reverse=True)
    return re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, forms)) + r")(?!\w)")


def named(territory, name):
    return _name_pattern(name).search(territory) is not None


@lru_cache(maxsize=2)
def _load(path, version):
    data = json.loads(Path(path).read_text())
    if (
        data.get("version") != 1
        or not data.get("areas")
        or not data.get("source", {}).get("updatedAt")
    ):
        raise ValueError("Invalid boundary snapshot")
    return data, {a["code"]: shape(a["geometry"]) for a in data["areas"]}


def load_boundaries():
    return _load(str(SNAPSHOT), SNAPSHOT.stat().st_mtime_ns)


class _AreaIndex:
    """STRtree and simplified GeoJSON of one immutable boundary geometry mapping."""

    def __init__(self, geometries):
        self.geometries = geometries
        self.identity = tuple(map(id, geometries.values()))
        self.codes = list(geometries)
        self.tree = STRtree(list(geometries.values()))
        self.simplified = {}

    def current(self, geometries):
        return (
            geometries is self.geometries and tuple(map(id, geometries.values())) == self.identity
        )

    def covering(self, point):
        return {self.codes[i] for i in self.tree.query(point, predicate="covered_by")}

    def intersecting(self, area):
        return {self.codes[i] for i in self.tree.query(area, predicate="intersects")}

    def geometry(self, code, tolerance):
        """GeoJSON simplified once per tolerance; areas are reused across requests."""
        cached = self.simplified.setdefault(tolerance, {})
        if code not in cached:
            cached[code] = mapping(
                self.geometries[code].simplify(tolerance, preserve_topology=True)
            )
        return cached[code]


def _area_index(geometries):
    global _INDEX
    with _MEMO_LOCK:
        if _INDEX is None or not _INDEX.current(geometries):
            _INDEX = _AreaIndex(geometries)
        return _INDEX


def match_area(record, boundaries, geometries, index=None):
    geometry = record.get("geometry")
    if not geometry or geometry.get("type") != "Point":
        return None
    point = Point(geometry["coordinates"])
    if index is None:
        contained = {code for code, poly in geometries.items() if poly.covers(point)}
    else:
        contained = index.covering(point)
    territory = normalise(record["territory"])
    candidates = {
        loc["area"]
        for loc in boundaries["localities"]
        if loc["area"] in contained and named(territory, loc["name"])
    }
    if not candidates:
        candidates = {
            a["code"]
            for a in boundaries["areas"]
            if a["code"] in contained and named(territory, a["name"])
        }
    if not candidates:
        # A full, unique published locality name is sufficient even when SPRK's
        # representative pin falls outside it. Never resolve duplicated names
        # by nearest distance or provider name.
        terms = {territory, re.sub(r" ciem(?:s|ā|ats)$", "", territory)}
        exact = [loc for loc in boundaries["localities"] if name_forms(loc["name"]) & terms]
        if len(exact) == 1 and exact[0]["area"] in geometries:
            candidates = {exact[0]["area"]}
    return next(iter(candidates)) if len(candidates) == 1 else None


def _grouped(tariffs, boundaries, index):
    """Records per matched area, computed once per tariff and boundary snapshot."""
    global _GROUPS
    with _MEMO_LOCK:
        if (
            _GROUPS is not None
            and _GROUPS[0] is tariffs
            and _GROUPS[1] is boundaries
            and _GROUPS[2] is index
        ):
            return _GROUPS[3]
    groups, unmatched = {}, []
    for record in tariffs["records"]:
        code = match_area(record, boundaries, index.geometries, index)
        if code is None:
            unmatched.append(record["id"])
        else:
            groups.setdefault(code, []).append(record)
    with _MEMO_LOCK:
        # Snapshots are replaced, never mutated, so identity marks a version.
        _GROUPS = (tariffs, boundaries, index, (groups, unmatched))
    return groups, unmatched


def _label(prices):
    def euros(value):
        return f"{value:.2f}".replace(".", ",")

    if len(prices) > 1:
        return f"{euros(prices[0])}–{euros(prices[-1])}"
    return euros(prices[0]) if prices else ""


def area_collection(tariffs, boundaries, geometries, bounds=None, zoom=7):
    index = _area_index(geometries)
    groups, unmatched = _grouped(tariffs, boundaries, index)
    visible = index.intersecting(box(*bounds)) if bounds else None
    tolerance = 0.0007 if zoom < 9 else 0.0001 if zoom < 13 else 0
    features = []
    for area in boundaries["areas"]:
        code = area["code"]
        if visible is not None and code not in visible:
            continue
        records = groups.get(code, [])
        prices = sorted({r["tariff"] for r in records})
        label = _label(prices)
        props = {
            "id": "heat-area-" + code,
            "kind": "heatTariffs",
            "area": area["name"],
            "areaAddress": area["address"],
            "hasTariff": bool(prices),
            "title": area["name"] + (" · " + label + " €/MWh" if prices else " · nav tarifu datu"),
            "label": label + " €" if prices else "",
            "tariffMin": prices[0] if prices else None,
            "tariffMax": prices[-1] if prices else None,
            "tariffCount": len(records),
            "sourceUpdatedAt": tariffs["source"]["updatedAt"],
            "boundaryUpdatedAt": boundaries["source"]["updatedAt"],
            "scope": "administrative-locality-indicator",
            "records": json.dumps(
                [
                    {
                        k: r.get(k)
                        for k in ("id", "provider", "territory", "tariff", "vat", "decisionUrl")
                    }
                    for r in records
                ],
                ensure_ascii=False,
            ),
        }
        geometry = index.geometry(code, tolerance) if tolerance else area["geometry"]
        features.append(
            {"type": "Feature", "id": props["id"], "geometry": geometry, "properties": props}
        )
    return {
        "type": "FeatureCollection",
        "features": features,
        "source": tariffs["source"],
        "boundarySource": boundaries["source"],
        "mode": "tariff-areas",
        "matchedRecords": sum(map(len, groups.values())),
        "unmatchedRecords": len(unmatched),
        "matchedAreas": len(groups),
        "total": len(features),
        "limited": False,
    }
