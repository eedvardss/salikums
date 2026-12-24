"""National CC0 VMD forest inventory polygons, resumable by official region archive.

Only a complete five-region snapshot becomes forestStands. Raw source archives
are retained; each ZIP member is streamed without extracting its padded DBF.
These are VMD inventory polygons, not a claim of measured present-day tree cover.
"""

import argparse
import hashlib
import json
import re
import shutil
import sqlite3
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from urllib.request import Request, urlopen

import shapefile
from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform

from ...core.crawler import USER_AGENT
from ...core.lks import latvia_tm
from ..cache import file_sha256, retry, staging_file, stream_download, write_atomic
from .context import FOREST_STORE, ROOT
from .snapshot import SCHEMA, publish_snapshot

SOURCE_DIR = ROOT.parent / "context-vector-sources" / "forest"
REGIONS = {
    "austrumu": ("584ce572-e3f9-4fb4-94a6-7fc8c4c34330", 175319430),
    "centra": ("392dfb67-eeeb-43c2-b082-35f9cf986128", 156305167),
    "dienvidu": ("bbf4820e-4b77-4563-bc12-dc95df1cec60", 171583858),
    "kurzemes": ("5019d0a9-cf54-4509-8753-d4c159a872a8", 200901471),
    "vidzemes": ("9a755463-7271-41a1-9ee6-fce76e68e146", 239535308),
}
CATALOG = "https://data.gov.lv/dati/dataset/meza-valsts-registra-meza-dati"
MAX_ARCHIVE = 350 * 1024 * 1024
MAX_EXPANDED = 14 * 1024**3  # 7-Zip regions expand to 7-10 GB: the DBFs are space-padded
FIELDS = ["objectid", "zkat", "mt", "s10", "a10", "gtf"]
# Current VMD ZKAT_klasifikators, https://gis.vmd.gov.lv/Public/GetClasificators, checked2026-10-01.
LAND_CATEGORIES = {
    "10": "Mežaudze",
    "12": "Iznīkusi mežaudze",
    "14": "Izcirtums",
    "16": "Sēklu ieguves plantācija",
    "21": "Sūnu purvs",
    "22": "Zāļu purvs",
    "23": "Pārejas purvs",
    "31": "Meža lauce",
    "32": "Meža dzīvnieku barošanas lauce",
    "33": "Virsājs",
    "34": "Smiltājs",
    "41": "Pārplūstošs klajums",
    "42": "Bebru applūdinājums",
    "542": "Rekultivēta zeme",
    "543": "Kokmateriālu krautuves vieta",
    "544": "Rekreācijas platība",
}


def source_url(region):
    rid, _ = REGIONS[region]
    # VMD publishes 7-Zip archives since October 2026 (each in a <region>/ folder, stems nodala<code>).
    return f"https://data.gov.lv/dati/dataset/40014c0a-90f5-42be-afb2-fe3c4b8adf92/resource/{rid}/download/{region}.7z"


def download(region, refresh=False):
    SOURCE_DIR.mkdir(parents=True, exist_ok=True)
    target = archive_path(region)
    if target.exists() and not refresh:
        return target
    tmp = target.with_suffix(".tmp")

    def attempt():
        try:
            request = Request(source_url(region), headers={"User-Agent": USER_AGENT})
            with urlopen(request, timeout=120) as response:
                if not response.url.startswith("https://data.gov.lv/"):
                    raise ValueError("Unexpected archive redirect")
                stream_download(
                    response,
                    tmp,
                    MAX_ARCHIVE,
                    "Archive exceeds budget",
                    "Incomplete source archive",
                )
            validate_archive(region, archive_members(tmp))
            tmp.replace(target)
            return target
        except Exception:
            tmp.unlink(missing_ok=True)
            raise

    return retry(attempt, 3)


def archive_path(region):
    return SOURCE_DIR / (region + ".7z")


def _bsdtar():
    tool = shutil.which("bsdtar")
    if tool is None:
        raise RuntimeError(
            "bsdtar (libarchive; Debian: libarchive-tools) is needed to read the VMD 7-Zip archives"
        )
    return tool


def archive_members(path):
    """[(name, size)] of a 7-Zip archive, read with bsdtar without extracting it."""
    listing = subprocess.run(
        [_bsdtar(), "-tvf", str(path)], capture_output=True, text=True, check=True, timeout=600
    ).stdout
    members = []
    for line in listing.splitlines():
        parts = line.split(None, 8)
        if len(parts) != 9 or not parts[4].isdigit():
            raise ValueError("Unreadable archive listing")
        members.append((parts[8], int(parts[4])))
    return members


def validate_archive(region, members):
    """Member stems ('<region>/nodala2851') of a complete, bounded shapefile archive."""
    if len(members) > 200 or sum(size for _, size in members) > MAX_EXPANDED:
        raise ValueError("Source archive exceeds expansion budget")
    folder = re.escape(region)
    pattern = rf"(?:{folder}/)?(?:nodala)?[0-9]{{4}}\.(?:shp|shx|dbf|prj|cpg|sbn|sbx|qmd|shp\.xml)"  # .qmd: QGIS metadata sidecar (Vidzeme, 2026)
    names = {name for name, _ in members if name.rstrip("/") != region}
    if any(not re.fullmatch(pattern, name) for name in names):
        raise ValueError("Unexpected archive member")
    stems = sorted(n[:-4] for n in names if n.endswith(".shp"))
    if not stems or any(
        not {s + e for e in (".dbf", ".shx", ".prj", ".cpg")}.issubset(names) for s in stems
    ):
        raise ValueError("Incomplete shapefile set")
    return stems


def stem_code(stem):
    """The forestry-unit code of a stem ('austrumu/nodala2851' -> '2851'); source IDs keep this form."""
    return re.search(r"([0-9]{4})$", stem)[1]


@contextmanager
def extracted(region, path):
    """(folder, stems) of a validated archive extracted to a temporary folder, removed afterwards."""
    stems = validate_archive(region, archive_members(path))
    with tempfile.TemporaryDirectory(dir=SOURCE_DIR, prefix=f".{region}-") as folder:
        # Member names were validated above; bsdtar also refuses absolute and '..' paths by default.
        subprocess.run([_bsdtar(), "-xf", str(path), "-C", folder], check=True, timeout=3600)
        yield Path(folder), stems


def archive_features(region, path):
    with extracted(region, path) as (folder, stems):
        for stem in stems:
            base = folder / stem
            crs = latvia_tm(base.with_suffix(".prj").read_text())
            if crs is None:
                raise ValueError("Unexpected forest source CRS")
            project = Transformer.from_crs(crs, 3857, always_xy=True).transform
            if base.with_suffix(".cpg").read_text().strip().upper() != "UTF-8":
                raise ValueError("Unexpected source encoding")
            expected = (base.with_suffix(".shx").stat().st_size - 100) // 8
            code = stem_code(stem)
            with (
                open(base.with_suffix(".shp"), "rb") as shp,
                open(base.with_suffix(".dbf"), "rb") as dbf,
            ):
                reader = shapefile.Reader(shp=shp, dbf=dbf, encoding="utf-8")
                if reader.numRecords != expected:
                    raise ValueError("Geometry and attribute counts differ")
                names = {f[0] for f in reader.fields[1:]}
                if not set(FIELDS).issubset(names):
                    raise ValueError("Forest classification schema changed")
                count = 0
                for item in reader.iterShapeRecords(fields=FIELDS):
                    record = item.record.as_dict()
                    geometry = shape(item.shape.__geo_interface__)
                    if geometry.is_empty or geometry.geom_type not in ("Polygon", "MultiPolygon"):
                        raise ValueError("Invalid inventory polygon")
                    identity = record["objectid"]
                    if not isinstance(identity, str) or not identity.isdigit():
                        raise ValueError("Invalid forest object identity")
                    props = {
                        "category": record["zkat"],
                        "forest_type_code": record["mt"],
                        "species_code": record["s10"],
                        "inventory_year": record["gtf"],
                        "age_at_inventory": record["a10"],
                    }
                    yield {
                        "kind": "forestStands",
                        "source_id": region + ":" + code + ":" + identity,
                        "geometry": transform(project, geometry),
                        "properties": props,
                    }
                    count += 1
                if count != expected:
                    raise ValueError("Incomplete forest geometry import")
            print(region, code, count, flush=True)


def region_metadata(region, path):
    return {
        "geometryType": "Polygon",
        "sourceURL": source_url(region),
        "sourceSHA256": file_sha256(path),
        "licence": "CC0-1.0",
        "catalogURL": CATALOG,
    }


def prepare_region(region, refresh=False):
    archive = download(region, refresh)
    target = ROOT / ("forest-" + region + ".sqlite")
    meta = region_metadata(region, archive)
    if target.exists() and not refresh:
        with closing(sqlite3.connect(f"file:{target}?mode=ro", uri=True)) as db:
            previous = json.loads(db.execute("SELECT metadata FROM layers").fetchone()[0])
            if previous.get("sourceSHA256") == meta["sourceSHA256"]:
                return target
    publish_snapshot(target, {"forestStands": meta}, archive_features(region, archive))
    return target


def _check_regional_snapshot(db):
    """Return the attached region's (generation, layer metadata) if it is complete."""
    metadata = dict(db.execute("SELECT key,value FROM source.metadata"))
    layer = json.loads(
        db.execute("SELECT metadata FROM source.layers WHERE kind='forestStands'").fetchone()[0]
    )
    count = db.execute("SELECT count(*) FROM source.features").fetchone()[0]
    indexed = db.execute("SELECT count(*) FROM source.spatial").fetchone()[0]
    if (
        metadata.get("complete") != "true"
        or layer.get("complete") is not True
        or count != layer.get("featureCount")
        or indexed != count
    ):
        raise ValueError("Incomplete regional snapshot")
    return metadata["generation"], layer


def _copy_region(db, path, id_offset):
    """Append one regional snapshot; returns its (generation, layer metadata)."""
    db.execute("ATTACH DATABASE ? AS source", (f"file:{Path(path).resolve()}?mode=ro",))
    generation, layer = _check_regional_snapshot(db)
    db.execute(
        """INSERT INTO features SELECT id+?,kind,source_id,geometry,overview,area,
                json_set(properties,'$.category_code',json_extract(properties,'$.category'),'$.category',
                    coalesce((SELECT label FROM categories WHERE code=json_extract(properties,'$.category')),json_extract(properties,'$.category')))
                FROM source.features""",
        (id_offset,),
    )
    db.execute(
        "INSERT INTO spatial SELECT id+?,minx,maxx,miny,maxy FROM source.spatial", (id_offset,)
    )
    db.commit()
    db.execute("DETACH DATABASE source")
    print("Merged", Path(path).stem, layer["featureCount"], flush=True)
    return generation, layer


def _merge_regions(db, paths, metadata):
    """Fill an empty national snapshot; returns the published summary."""
    digest = hashlib.sha256(json.dumps([metadata, LAND_CATEGORIES], sort_keys=True).encode())
    repairs = 0
    db.execute("PRAGMA journal_mode=OFF")
    db.executescript(SCHEMA)
    db.execute("DROP INDEX feature_area")
    db.execute("CREATE TEMP TABLE categories(code TEXT PRIMARY KEY,label TEXT NOT NULL)")
    db.executemany("INSERT INTO categories VALUES(?,?)", LAND_CATEGORIES.items())
    db.commit()
    for path in paths:
        last_id = db.execute("SELECT max(id) FROM features").fetchone()[0] or 0
        generation, layer = _copy_region(db, path, last_id)
        digest.update(generation.encode())
        repairs += layer.get("repairedGeometries", 0)
    count = db.execute("SELECT count(*) FROM features").fetchone()[0]
    db.execute("CREATE INDEX feature_area ON features(area)")
    full = {
        **metadata["forestStands"],
        "id": "forestStands",
        "sourceLayer": "forestStands",
        "complete": True,
        "featureCount": count,
        "repairedGeometries": repairs,
    }
    db.execute("INSERT INTO layers VALUES(?,?)", ("forestStands", json.dumps(full)))
    generation = digest.hexdigest()[:24]
    db.executemany(
        "INSERT INTO metadata VALUES(?,?)", [("complete", "true"), ("generation", generation)]
    )
    db.commit()
    db.execute("PRAGMA optimize")
    return {
        "generation": generation,
        "counts": {"forestStands": count},
        "repairedGeometries": {"forestStands": repairs},
    }


def combine_snapshots(paths, metadata, target=None):
    """Copy already validated exact WKB/overview bytes, rebuilding IDs and RTree."""
    target = Path(target or FOREST_STORE.path)
    target.parent.mkdir(parents=True, exist_ok=True)
    stage = staging_file(target.parent, "forest-merge-")
    db = sqlite3.connect(stage)
    try:
        summary = _merge_regions(db, paths, metadata)
        db.close()
        stage.replace(target)
        return summary
    except Exception:
        db.close()
        stage.unlink(missing_ok=True)
        raise


def source_updated():
    # The official CKAN resource timestamps accompany the retained archives.
    path = SOURCE_DIR / "catalog.json"
    if not path.exists():
        return None
    catalog = json.loads(path.read_text())
    ids = {value[0] for value in REGIONS.values()}
    dates = [r.get("last_modified") for r in catalog.get("resources", []) if r.get("id") in ids]
    return max(dates) if len(dates) == len(REGIONS) and all(dates) else None


def prepare(refresh=False):
    SOURCE_DIR.mkdir(parents=True, exist_ok=True)
    catalog_path = SOURCE_DIR / "catalog.json"
    if refresh or not catalog_path.exists():
        url = "https://data.gov.lv/dati/api/3/action/package_show?id=meza-valsts-registra-meza-dati"
        with urlopen(url, timeout=30) as response:
            raw = response.read(2 * 1024 * 1024 + 1)
        if len(raw) > 2 * 1024 * 1024:
            raise ValueError("Catalog metadata exceeds budget")
        result = json.loads(raw)
        if not result.get("success") or result["result"].get("license_id") != "CC0-1.0":
            raise ValueError("Official source licence changed")
        write_atomic(catalog_path, json.dumps(result["result"]))
    with ThreadPoolExecutor(max_workers=2) as pool:
        paths = list(pool.map(lambda region: prepare_region(region, refresh), REGIONS))
    metadata = {
        "forestStands": {
            "geometryType": "Polygon",
            "sourceURL": CATALOG,
            "catalogURL": CATALOG,
            "licence": "CC0-1.0",
            "fetchedAt": datetime.fromtimestamp(
                min(archive_path(region).stat().st_mtime for region in REGIONS), UTC
            ).isoformat(),
            "sourceUpdated": source_updated(),
            "sourceDescription": "VMD Meža valsts reģistra inventarizētās zemes; visas piecas virsmežniecības.",
            "classificationURL": "https://gis.vmd.gov.lv/Public/GetClasificators",
            "classificationNote": "zkat is the original VMD land-category code; inventory_year and age_at_inventory are source inventory values.",
        }
    }
    return combine_snapshots(paths, metadata)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--refresh", action="store_true")
    print(json.dumps(prepare(parser.parse_args().refresh)))
