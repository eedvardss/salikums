"""Regenerate the time machine's LNB map catalogue (apps/web/lib/map-history-archives.json).

Reads every object in the Latvian National Library map catalogue and keeps the
georeferenced maps that the time machine may show:

* the record says "Nav aizsargāts ar autortiesībām" and exactly "Pieejams
  tīmeklī" — maps LNB marks "bez iespējas lejupielādēt" (no download) are never
  used, curated or not; dropped entries are printed;
* the georeferenced footprint intersects Latvia and is not absurdly large;
* the map's own WMS answers a GetMap inside that footprint with a non-blank image.

Names and places already in the catalogue are kept (curated names win; edit the
JSON to curate, delete an entry to re-derive it). New maps get a short Latvian
name and a place derived only from the LNB record (title, LNB groups) and the
footprint. Each entry also records the scan resolution (metres per scanned pixel,
from LNB's scan tile descriptions), which sets the map's top zoom in the app, and
a simplified footprint for sheet series whose bounding box has gaps.

  PYTHONPATH=backend backend/.venv/bin/python scripts/update_map_history_archives.py
  ... --cache .runtime/map-history/lnb-catalogue   # reuse catalogue pages and scan sizes
  ... --dry-run                                     # print the decisions, write nothing

Each run fetches ~65 catalogue pages, one scan description per scanned sheet and
one or more GetMap requests per map, with at most --concurrency (default 3, max 4)
requests at a time and a pause after each. The output is formatted with the web
app's Prettier when apps/web/node_modules is present.
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import json
import math
import re
import subprocess
import sys
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "apps/web/lib/map-history-archives.json"
CATALOGUE = "https://kartes.lndb.lv/app/api/dom/digitalobject/"
PAGE = 100
USER_AGENT = "company-atlas map-history catalogue builder"

UNPROTECTED = "Nav aizsargāts ar autortiesībām"
WEB = "Pieejams tīmeklī"
# Same box as the time machine's country-wide layers (lib/map-history-catalog.ts).
LATVIA_BOUNDS = (20.7, 55.65, 28.3, 58.1)
# Larger footprints are continent-scale overviews or broken georeferencing.
MAX_AREA_KM2 = 1_000_000
# A map covering this share of Latvia's box is a country-scale map.
COUNTRY_SHARE = 0.5
NAME_LENGTH = 44
# A map without a named place, at most this large and this close to a town that
# has its own map, is labelled as that town's vicinity.
LOCAL_KM2 = 5_000
NEAR_KM = 40

REGIONS = ("Vidzeme", "Latgale", "Kurzeme un Zemgale")
# LNB groups that name a whole area larger than Latvia (most specific first).
WIDE_GROUPS = (
    ("Krievijas impērija", "Krievijas impērija"),
    ("Eiropa", "Eiropa"),
    ("Baltija", "Baltija"),
)

# Thematic LNB groups and title words -> Latvian map noun. Order is priority.
GROUP_NOUNS = (
    ("Ceļu kartes", "ceļu karte"),
    ("Dzelzceļu kartes", "dzelzceļu karte"),
    ("Hidrogrāfiskās kartes", "hidrogrāfiskā karte"),
    ("Tūrisma kartes", "tūrisma karte"),
    ("Militārās kartes", "militārā karte"),
    ("armija", "militārā karte"),
    ("Administratīvās kartes", "administratīvā karte"),
    ("Vēstures kartes", "vēstures karte"),
    ("Tematiskās kartes", "tematiskā karte"),
)
TITLE_NOUNS = (
    (re.compile(r"plan-?shema"), "shematiskais plāns"),
    (re.compile(r"\b[no]-3[45]-\d|topogra"), "topogrāfiskā karte"),
    (re.compile(r"fliegerkarte"), "aviācijas karte"),
    (re.compile(r"eisenbahn|zheleznyh|zheleznih|zhelznih|dzelzcel"), "dzelzceļu karte"),
    (re.compile(r"\bplan|stadtplan"), "plāns"),
)

CYRILLIC = dict(
    zip(
        "абвгдеёжзийклмнопрстуфхцчшщъыьэюяіѣ",
        [
            "a",
            "b",
            "v",
            "g",
            "d",
            "e",
            "jo",
            "zh",
            "z",
            "i",
            "i",
            "k",
            "l",
            "m",
            "n",
            "o",
            "p",
            "r",
            "s",
            "t",
            "u",
            "f",
            "h",
            "c",
            "ch",
            "sh",
            "shch",
            "",
            "y",
            "",
            "e",
            "ju",
            "ja",
            "i",
            "e",
        ],
        strict=True,
    )
)
LATVIAN_LETTERS = set("āēīūčšžņļķģ")


# ---------------------------------------------------------------- record text


def text(value) -> str | None:
    """Catalogue rights fields are strings, older records nest them in objects."""
    if value is None:
        return None
    if isinstance(value, dict):
        for key in ("name", "title", "label", "value"):
            if isinstance(value.get(key), str):
                return value[key].strip()
        return None
    if isinstance(value, list):
        return text(value[0]) if value else None
    return str(value).strip() or None


def qualifies(record: dict) -> tuple[bool, str]:
    """Only unprotected maps LNB marks plainly "Pieejams tīmeklī" (no download restriction)."""
    if not record.get("wms_url"):
        return False, "nav WMS"
    if not record.get("the_geom"):
        return False, "nav ģeoreferences"
    rights, access = text(record.get("copyright")), text(record.get("access_right"))
    if rights != UNPROTECTED:
        return False, f"autortiesības: {rights}"
    if access == WEB:
        return True, ""
    return False, f"pieejamība: {access}"


def display_date(record: dict) -> str | None:
    """Creation date as LNB writes it (brackets keep its uncertainty), else the issue date."""
    return text(record.get("date_created")) or text(record.get("date_issued"))


def sort_year(value: str | None) -> int | None:
    """First year in a catalogue date: "[187-]" is the 1870s, "[ap 1720]" is 1720."""
    if not value:
        return None
    match = re.search(r"(\d{4})|(\d{3})-", value)
    if not match:
        return None
    return int(match.group(1)) if match.group(1) else int(match.group(2)) * 10


SCALE = re.compile(r"1\s*:\s*\d[\d\s.,]*\d|1\s*:\s*\d")


def scale_text(record: dict) -> str | None:
    """LNB's scale statement, else the scale printed in the title (e.g. "Latvia 1:50,000")."""
    values = record.get("scale") or []
    if isinstance(values, str):
        values = [values]
    for value in values:
        if value and SCALE.search(value):
            return value.strip()
    match = SCALE.search(record.get("title") or "")
    return match.group(0).strip() if match else None


def scale_denominator(value: str | None) -> int | None:
    match = SCALE.search(value or "")
    if not match:
        return None
    digits = re.sub(r"[\s.,]", "", match.group(0).split(":", 1)[1])
    return int(digits) if digits.isdigit() and int(digits) > 0 else None


# ------------------------------------------------------------------ geometry


@functools.cache
def _transformers():
    from pyproj import Transformer

    return (
        Transformer.from_crs(3059, 4326, always_xy=True),
        Transformer.from_crs(4326, 3059, always_xy=True),
        Transformer.from_crs(3059, 3857, always_xy=True),
    )


def parse_geometry(ewkt: str):
    """EWKT footprint in LKS-92 (EPSG:3059) metres, repaired if self-intersecting."""
    import shapely
    from pyproj import Transformer
    from shapely import wkt
    from shapely.ops import transform

    srid, _, body = (
        ewkt.partition(";") if ewkt.upper().startswith("SRID=") else ("SRID=3059", "", ewkt)
    )
    geometry = wkt.loads(body)
    code = int(srid.split("=", 1)[1])
    if code != 3059:
        geometry = transform(Transformer.from_crs(code, 3059, always_xy=True).transform, geometry)
    return shapely.make_valid(geometry)


@functools.cache
def latvia_box():
    from shapely.geometry import box
    from shapely.ops import transform

    return transform(_transformers()[1].transform, box(*LATVIA_BOUNDS).segmentize(0.05))


def wgs84_bounds(geometry) -> list[float]:
    """[west, south, east, north] of the footprint; edges are densified because
    straight LKS-92 edges are curves in degrees."""
    from shapely.ops import transform

    to_wgs84 = _transformers()[0]
    return list(transform(to_wgs84.transform, geometry.segmentize(1000)).bounds)


def footprint_rings(geometry, tolerance: float = 250, min_gap: float = 0.1) -> list | None:
    """Simplified footprint rings in degrees (even-odd rule), for maps whose sheets
    leave more than `min_gap` of their bounding box empty; None when the box is exact enough."""
    import shapely
    from shapely.ops import transform

    envelope = geometry.envelope.area
    if not envelope or geometry.area / envelope >= 1 - min_gap:
        return None
    tolerance = min(tolerance, math.sqrt(geometry.area) / 40)
    # Close the slivers between adjacent sheets before simplifying.
    shape = (
        shapely.unary_union(geometry)
        .buffer(2 * tolerance, join_style="mitre")
        .buffer(-2 * tolerance, join_style="mitre")
    )
    shape = shapely.make_valid(shape.simplify(tolerance))
    polygons = [
        g for g in getattr(shape, "geoms", [shape]) if g.geom_type == "Polygon" and g.area > 0
    ]
    to_wgs84 = _transformers()[0]
    rings = []
    for polygon in polygons:
        for ring in [polygon.exterior, *polygon.interiors]:
            line = transform(to_wgs84.transform, ring)
            rings.append([[round(x, 5), round(y, 5)] for x, y in line.coords])
    return rings or None


def footprint_facts(geometry) -> dict:
    """Area and how the footprint relates to Latvia, for filtering and naming."""
    latvia = latvia_box()
    area = geometry.area
    inside = geometry.intersection(latvia).area if area else 0
    return {
        "area_km2": area / 1e6,
        # Share of Latvia's box the map covers, and share of the map inside it.
        "covers_latvia": inside / latvia.area,
        "inside_latvia": inside / area if area else 0,
    }


def usable_footprint(facts: dict) -> tuple[bool, str]:
    if facts["area_km2"] <= 0:
        return False, "tukša ģeometrija"
    if facts["area_km2"] > MAX_AREA_KM2:
        return False, f"pārāk liels apgabals ({facts['area_km2']:,.0f} km²)"
    if facts["inside_latvia"] <= 0:
        return False, "ģeoreference ārpus Latvijas"
    return True, ""


def scan_resolution(area_m2: float, scans: list[tuple[int, int] | None]) -> float | None:
    """Metres per scan pixel: the footprint spread over the scanned sheets.

    Sheets whose size is unknown count as the average known sheet. Scans include
    paper margins, so this errs towards finer detail (a sharper top zoom)."""
    known = [w * h for size in scans if size for w, h in [size] if w > 0 and h > 0]
    if not known or area_m2 <= 0:
        return None
    pixels = sum(known) / len(known) * len(scans)
    return round(math.sqrt(area_m2 / pixels), 3)


def tms_size(xml: str) -> tuple[int, int] | None:
    """Pixel size of a scan from LNB's TMS description (a BoundingBox in pixels)."""
    match = re.search(r"<BoundingBox[^>]*>", xml)
    if not match:
        return None
    values = dict(re.findall(r'(\w+)="(-?[\d.]+)"', match.group(0)))
    try:
        width = abs(float(values["maxx"]) - float(values["minx"]))
        height = abs(float(values["maxy"]) - float(values["miny"]))
    except (KeyError, ValueError):
        return None
    return (round(width), round(height)) if width and height else None


# ------------------------------------------------------------- place & name


def fold(value: str) -> str:
    """Lowercase ASCII: Latvian diacritics dropped, Cyrillic transliterated."""
    value = "".join(CYRILLIC.get(c, c) for c in value.lower())
    return unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()


def is_category(group: str) -> bool:
    return bool(re.search(r"kartes|armija|impērija", group)) or group in (
        "Eiropa",
        "Baltija un visa Latvija",
    )


def place_groups(record: dict) -> tuple[list[str], list[str]]:
    groups = [g for g in record.get("group") or [] if isinstance(g, str)]
    regions = [g for g in groups if g in REGIONS]
    towns = [g for g in groups if g not in REGIONS and not is_category(g)]
    return towns, regions


def place_stem(name: str) -> str:
    """Folded stem matching inflected and foreign forms ("Rīga" ~ "Rigasch", "Рижский")."""
    folded = fold(name)
    return folded[:-2] if len(folded) >= 7 else folded[:-1] if len(folded) >= 4 else folded


def title_place(title: str, places: list[str]) -> str | None:
    """The first known place the title names (places come from LNB's own groups)."""
    words = re.findall(r"[a-z]+", fold(title))
    hits = []
    for place in places:
        stem = place_stem(place.split(" un ")[0])
        if len(stem) < 3:
            continue
        positions = [i for i, w in enumerate(words) if w.startswith(stem) or w == fold(place)]
        if positions:
            hits.append((positions[0], -len(stem), place))
    return min(hits)[2] if hits else None


def nearest_town(centre, town_centres: dict) -> tuple[str, float] | None:
    """Closest town that has its own LNB town map, and the distance in km."""
    best = None
    for place, points in town_centres.items():
        for x, y in points:
            distance = math.hypot(x - centre[0], y - centre[1]) / 1000
            if best is None or distance < best[1]:
                best = (place, distance)
    return best


def country_place(record: dict, facts: dict) -> str | None:
    """Country-scale maps are "Latvija", or the wider area LNB groups them under
    when they mostly show land outside Latvia; None for smaller maps."""
    groups = " ".join(record.get("group") or [])
    if facts["covers_latvia"] < COUNTRY_SHARE:
        return None
    if facts["inside_latvia"] >= 0.5:
        return "Latvija"
    return next((label for needle, label in WIDE_GROUPS if needle in groups), "Latvija")


def geographic_place(record: dict) -> str | None:
    """LNB's first geographic name without its qualifiers ("Daugava, upe" -> "Daugava")."""
    for name in record.get("geographic_name") or []:
        clean = re.sub(r"\s*\(.*?\)|,.*$", "", name).strip()
        if clean:
            return clean
    return None


def named_place(record: dict, facts: dict, known_places: list[str]) -> str | None:
    """The place the record names: an LNB town group, its single region group, the
    country (or wider area) for country-scale maps, the title, LNB's geographic name."""
    towns, regions = place_groups(record)
    if towns:
        return towns[0]
    if len(regions) == 1:
        return regions[0]
    country = country_place(record, facts)
    if country is not None:
        return country
    return title_place(record.get("title") or "", known_places) or geographic_place(record)


def vicinity_place(facts: dict, town_centres: dict) -> str | None:
    """The nearest town with its own map, for a local map close enough to it."""
    if facts["area_km2"] <= LOCAL_KM2 and facts.get("centre"):
        near = nearest_town(facts["centre"], town_centres)
        if near and near[1] <= NEAR_KM:
            return near[0]
    return None


def derive_place(
    record: dict, facts: dict, known_places: list[str], town_centres: dict
) -> tuple[str, str]:
    """(place, how). The place the record names ("named"); else a local map is the
    vicinity of the nearest town with its own map ("vicinity"); anything else is a
    part of Latvia ("part")."""
    place = named_place(record, facts, known_places)
    if place is not None:
        return place, "named"
    town = vicinity_place(facts, town_centres)
    if town is not None:
        return town, "vicinity"
    return "Latvija", "part"


def genitive_word(word: str) -> str:
    if word.endswith(("pils", "us")) or not word:
        return word
    if word.endswith(("is", "as", "es")):
        return word[:-2] + "u"
    if word.endswith("i"):
        return word[:-1] + "u"
    if word.endswith("s"):
        return word[:-1] + "a"
    if word.endswith(("a", "e")):
        return word + "s"
    return word


def genitive(place: str) -> str:
    """Latvian genitive of a place name; inflects the head noun of each "X un Y" part."""
    parts = []
    for part in place.split(" un "):
        words = part.split(" ")
        words[-1] = genitive_word(words[-1])
        parts.append(" ".join(words))
    return " un ".join(parts)


def is_latvian(title: str) -> bool:
    return bool(set(title.lower()) & LATVIAN_LETTERS) and not re.search(r"[а-яё]", title.lower())


def clean_title(title: str) -> str:
    """Main title without subtitle, responsibility or bracketed additions."""
    main = re.split(r"\s+[:/;]\s+", title.strip())[0]
    for pair in (r"\[.*?\]", r"\(.*?\)"):
        if re.sub(pair, "", main).strip():
            main = re.sub(r"\s*" + pair, "", main)
    main = re.sub(r"[\[\]]", "", main)
    main = re.sub(r"\s+-\s+", "–", main)
    main = re.sub(r"\s+", " ", main).strip(" .,:;")
    return main[:1].upper() + main[1:]


def shorten(value: str, length: int = NAME_LENGTH) -> str:
    if len(value) <= length:
        return value
    cut = value[: length - 1].rsplit(" ", 1)[0].rstrip(" ,;:(")
    return cut + "…"


def map_noun(record: dict) -> str:
    title = fold(record.get("title") or "")
    for pattern, noun in TITLE_NOUNS:
        if pattern.search(title):
            return noun
    groups = record.get("group") or []
    for needle, noun in GROUP_NOUNS:
        if any(needle in g for g in groups):
            return noun
    return "karte"


def derive_name(record: dict, place: str, how: str = "named") -> str:
    """Short Latvian display name: the LNB title when it is Latvian, else place + map type."""
    title = record.get("title") or ""
    if is_latvian(title):
        main = clean_title(title)
        if main:
            return shorten(main)
    noun = map_noun(record)
    if how == "part":
        return shorten(f"{noun[:1].upper()}{noun[1:]} (Latvijas daļa)")
    area = f"{genitive(place)} apkārtnes" if how == "vicinity" else genitive(place)
    return shorten(f"{area} {noun}")


# ------------------------------------------------------------------ network


class Fetcher:
    """Polite HTTP: a pause between requests per worker; optional on-disk cache for
    catalogue pages and scan sizes (WMS checks always go to the service)."""

    def __init__(self, cache: Path | None, delay: float = 0.25):
        self.cache = cache
        self.delay = delay
        if cache:
            cache.mkdir(parents=True, exist_ok=True)

    def get(self, url: str, cached: bool = True, timeout: int = 60) -> tuple[bytes, str]:
        path = None
        if self.cache and cached:
            path = self.cache / hashlib.sha1(url.encode()).hexdigest()
            if path.exists():
                data = json.loads(path.read_text())
                return bytes.fromhex(data["body"]), data["type"]
        request = Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urlopen(request, timeout=timeout) as response:
                body, kind = response.read(), response.headers.get("Content-Type", "")
        finally:
            time.sleep(self.delay)
        if path:
            path.write_text(json.dumps({"url": url, "type": kind, "body": body.hex()}))
        return body, kind


def catalogue_records(fetch, total: int | None = None, log=print) -> tuple[list[dict], list[int]]:
    """Every catalogue object. A page that fails is split into smaller pages so only
    the single broken records (LNB answers HTTP 500 for a few) are skipped."""

    def page(offset: int, limit: int):
        body, _ = fetch(
            f"{CATALOGUE}?{urlencode({'format': 'json', 'limit': limit, 'offset': offset})}"
        )
        return json.loads(body)

    records: list[dict] = []
    skipped: list[int] = []

    def walk(offset: int, limit: int):
        try:
            records.extend(page(offset, limit)["results"])
        except (HTTPError, URLError, TimeoutError, ValueError) as error:
            if limit == 1:
                skipped.append(offset)
                log(f"  skipped catalogue record at offset {offset}: {error}")
                return
            step = max(1, limit // 10)
            for start in range(offset, offset + limit, step):
                walk(start, step)

    count = total if total is not None else page(0, 1)["count"]
    for offset in range(0, count, PAGE):
        walk(offset, min(PAGE, count - offset))
    unique = {r["id"]: r for r in records}
    return list(unique.values()), skipped


def blank_image(data: bytes) -> bool | None:
    """True when a decoded image has no visible pixels; None when it cannot be decoded."""
    from PIL import Image

    try:
        image = Image.open(BytesIO(data))
        image.load()
    except Exception:  # noqa: BLE001 - Pillow raises many types for undecodable scans; skip the scan
        return None
    rgba = image.convert("RGBA")
    if rgba.getchannel("A").getextrema()[1] == 0:
        return True
    extrema = rgba.convert("RGB").getextrema()
    return all(low == high for low, high in extrema)


def probe_points(geometry) -> list[tuple[float, float]]:
    """Points inside the footprint to request, best first."""
    points = [geometry.representative_point()]
    parts = sorted(getattr(geometry, "geoms", [geometry]), key=lambda g: -g.area)
    points += [p.representative_point() for p in parts[:2]]
    points.append(geometry.centroid)
    return [(p.x, p.y) for p in points if geometry.buffer(1).contains(p)]


def verify_wms(fetch, record_id: str, wms: str, geometry) -> dict:
    """A 512 px GetMap around points inside the map must return a non-blank image."""
    to_mercator = _transformers()[2]
    side = max(150.0, min(3000.0, math.sqrt(geometry.area) / 8))
    last = "nav atbildes"
    for x, y in probe_points(geometry):
        cx, cy = to_mercator.transform(x, y)
        query = urlencode(
            {
                "SERVICE": "WMS",
                "VERSION": "1.1.1",
                "REQUEST": "GetMap",
                "LAYERS": record_id,
                "STYLES": "",
                "SRS": "EPSG:3857",
                "BBOX": ",".join(f"{v:.2f}" for v in (cx - side, cy - side, cx + side, cy + side)),
                "WIDTH": "512",
                "HEIGHT": "512",
                "FORMAT": "image/png",
                "TRANSPARENT": "TRUE",
            }
        )
        try:
            body, kind = fetch(f"{wms}?{query}", cached=False)
        except (HTTPError, URLError, TimeoutError) as error:
            last = f"GetMap kļūda: {error}"
            continue
        if not kind.startswith("image/"):
            last = f"GetMap atbilde nav attēls ({kind or 'bez tipa'})"
            continue
        blank = blank_image(body)
        if blank is None:
            last = "GetMap attēlu neizdevās nolasīt"
        elif blank:
            last = "GetMap attēls tukšs"
        else:
            return {"ok": True, "imageBytes": len(body), "imageType": kind.split(";")[0]}
    return {"ok": False, "reason": last}


# ------------------------------------------------------------------- build


def build_entry(
    record: dict, facts: dict, geometry, curated: dict | None, verification: dict, verified_at: str
):
    rid = str(record["id"])
    entry = {
        "id": rid,
        "title": record.get("title"),
        "date": display_date(record),
        "copyright": text(record.get("copyright")),
        "access": text(record.get("access_right")),
        "source": record.get("uri") or f"https://dom.lndb.lv/data/obj/{rid}",
        "wms": record["wms_url"],
        "bounds": wgs84_bounds(geometry),
        "scale": scale_text(record),
        "imageBytes": verification["imageBytes"],
        "imageType": verification["imageType"],
        "name": curated["name"] if curated else facts["name"],
        "place": curated["place"] if curated else facts["place"],
        "metadataUrl": f"{CATALOGUE}{rid}/",
        "verifiedAt": verified_at,
        "scanMetresPerPixel": facts.get("resolution"),
        "footprint": footprint_rings(geometry),
    }
    return entry


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--cache", type=Path, help="cache catalogue pages and scan sizes here")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--concurrency", type=int, default=3)
    parser.add_argument("--verified-at", default=date.today().isoformat())
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args(argv)


def load_previous(output: Path) -> dict:
    """Entries of the existing catalogue by id (curated names and places are kept)."""
    return {e["id"]: e for e in json.loads(output.read_text())} if output.exists() else {}


def screen_record(record: dict):
    """((record, geometry, facts), None) for a usable map; else (None, reason), with
    reason None for objects without a WMS, which are not reported."""
    ok, reason = qualifies(record)
    if not ok:
        return None, reason if record.get("wms_url") else None
    try:
        geometry = parse_geometry(record["the_geom"])
    except Exception as error:  # noqa: BLE001 - any unreadable geometry excludes the record with its reason
        return None, f"ģeometriju neizdevās nolasīt: {error}"
    facts = footprint_facts(geometry)
    ok, reason = usable_footprint(facts)
    if not ok:
        return None, reason
    return (record, geometry, facts), None


def select_candidates(records: list[dict]) -> tuple[list[tuple], list[tuple]]:
    """Maps that qualify and have a usable footprint, and (id, title, reason) for the rest."""
    candidates, excluded = [], []
    for record in records:
        rid = str(record["id"])
        candidate, reason = screen_record(record)
        if candidate:
            candidates.append(candidate)
        elif reason is not None:
            excluded.append((rid, record.get("title"), reason))
    return candidates, excluded


def known_places(candidates: list[tuple]) -> list[str]:
    """Places named by LNB groups, for matching titles."""
    return sorted(
        {p for r, _, _ in candidates for p in place_groups(r)[0] + place_groups(r)[1]} | {"Latvija"}
    )


def town_centres(candidates: list[tuple]) -> dict[str, list]:
    """Store each footprint's centre in its facts; collect those of local town maps by town."""
    centres: dict[str, list] = {}
    for record, geometry, facts in candidates:
        centre = geometry.representative_point()
        facts["centre"] = (centre.x, centre.y)
        towns, _ = place_groups(record)
        if towns and facts["area_km2"] <= LOCAL_KM2:
            centres.setdefault(towns[0], []).append(facts["centre"])
    return centres


def name_candidates(candidates: list[tuple]) -> None:
    """Derive each candidate's place and name into its facts."""
    known = known_places(candidates)
    centres = town_centres(candidates)
    for record, _, facts in candidates:
        facts["place"], how = derive_place(record, facts, known, centres)
        facts["name"] = derive_name(record, facts["place"], how)


def scan_sizes(fetcher: Fetcher, record: dict) -> list[tuple[int, int] | None]:
    """Pixel size of each scanned sheet (None where LNB's description fails)."""
    sizes = []
    for scan in record.get("access_files") or []:
        if scan.get("tile_type") != "image" or not scan.get("tile_map_resource"):
            continue
        try:
            body, _ = fetcher.get(scan["tile_map_resource"], timeout=30)
            sizes.append(tms_size(body.decode("utf-8", "replace")))
        except (HTTPError, URLError, TimeoutError):
            sizes.append(None)
    return sizes


def inspect_candidate(fetcher: Fetcher, item: tuple) -> dict:
    """Store the scan resolution in the candidate's facts and check its WMS."""
    record, geometry, facts = item
    facts["resolution"] = scan_resolution(geometry.area, scan_sizes(fetcher, record))
    return verify_wms(fetcher.get, str(record["id"]), record["wms_url"], geometry)


def inspect_candidates(fetcher: Fetcher, candidates: list[tuple], workers: int) -> list[dict]:
    with ThreadPoolExecutor(workers) as pool:
        return list(pool.map(functools.partial(inspect_candidate, fetcher), candidates))


def build_entries(
    candidates, checks, previous: dict, verified_at: str
) -> tuple[list[dict], list[tuple]]:
    """Catalogue entries for maps whose WMS check passed, oldest first, and
    (id, title, reason) for those whose check failed."""
    entries, failed = [], []
    for (record, geometry, facts), check in zip(candidates, checks, strict=True):
        rid = str(record["id"])
        if not check["ok"]:
            failed.append((rid, record.get("title"), check["reason"]))
            continue
        entries.append(build_entry(record, facts, geometry, previous.get(rid), check, verified_at))
    entries.sort(key=lambda e: (sort_year(e["date"]) or 9999, int(e["id"])))
    return entries, failed


def print_changes(entries: list[dict], previous: dict, excluded: list[tuple]) -> None:
    """Kept, new and dropped counts, and why each previous map was dropped."""
    dropped = sorted(set(previous) - {e["id"] for e in entries})
    print(
        f"\n{len(entries)} maps ({len(set(previous) & {e['id'] for e in entries})} kept, "
        f"{len({e['id'] for e in entries} - set(previous))} new, {len(dropped)} dropped)"
    )
    for rid in dropped:
        reason = next((r for i, _, r in excluded if i == rid), "vairs nav katalogā")
        print(f"  DROPPED {rid} {previous[rid]['name']}: {reason}")


def print_exclusions(excluded: list[tuple], skipped: list[int]) -> None:
    print(f"\nExcluded ({len(excluded)}):")
    for rid, title, reason in sorted(excluded, key=lambda x: x[2]):
        print(f"  {rid:>8}  {reason}  ·  {(title or '')[:70]}")
    if skipped:
        print(f"\nCatalogue offsets LNB could not return: {', '.join(map(str, skipped))}")


def print_entries(entries: list[dict]) -> None:
    for e in entries:
        print(
            f"  {e['id']:>8}  {e['date']!s:<14} {e['place']:<20} {e['name']}  [{e['scale'] or '—'}; "
            f"{e['scanMetresPerPixel'] or '—'} m/px]"
        )


def write_output(entries: list[dict], output: Path) -> None:
    output.write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n")
    prettier = ROOT / "apps/web/node_modules/.bin/prettier"
    if prettier.exists():  # Match the repository's formatting when the web deps are installed.
        subprocess.run([str(prettier), "--write", str(output)], check=False, capture_output=True)
    print(f"\nWrote {output.relative_to(ROOT) if output.is_relative_to(ROOT) else output}")


def main(argv=None):
    args = parse_args(argv)
    workers = max(1, min(4, args.concurrency))

    fetcher = Fetcher(args.cache)
    previous = load_previous(args.output)

    print("Reading the LNB catalogue…")
    records, skipped = catalogue_records(fetcher.get)
    print(f"  {len(records)} objects, {sum(1 for r in records if r.get('wms_url'))} with a WMS")

    candidates, excluded = select_candidates(records)
    name_candidates(candidates)

    print(f"Reading scan sizes and checking {len(candidates)} WMS services…")
    checks = inspect_candidates(fetcher, candidates, workers)
    entries, failed = build_entries(candidates, checks, previous, args.verified_at)
    excluded += failed

    print_changes(entries, previous, excluded)
    print_exclusions(excluded, skipped)
    if args.dry_run:
        print_entries(entries)
        return 0
    write_output(entries, args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
