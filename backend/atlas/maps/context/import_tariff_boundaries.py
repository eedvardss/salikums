"""Manual VZD import: python -m atlas.maps.context.import_tariff_boundaries [--archive ZIP]."""

import argparse
import hashlib
import io
import json
import os
import tempfile
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from urllib.request import Request, urlopen

import shapefile
from pyproj import Transformer
from shapely.geometry import mapping, shape
from shapely.ops import transform

from ...core.crawler import USER_AGENT
from .tariff_areas import BOUNDARY_SOURCE, SNAPSHOT

RESOURCE = (
    "https://data.gov.lv/dati/api/3/action/resource_show?id=b643b1b3-223f-4394-9beb-18524f8b0b82"
)
URL = "https://data.gov.lv/dati/dataset/6b06a7e8-dedf-4705-a47b-2a7c51177473/resource/b643b1b3-223f-4394-9beb-18524f8b0b82/download/aw_shp.zip"
MAX_BYTES = 100 * 1024 * 1024


def fetch(url):
    with urlopen(Request(url, headers={"User-Agent": USER_AGENT}), timeout=90) as response:
        if response.url != url:
            raise ValueError("Unexpected redirect")
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Source exceeds size limit")
    return data


def convert(raw, metadata):
    if len(raw) != int(metadata["size"]) or metadata["url"] != URL or not metadata["last_modified"]:
        raise ValueError("Source size or identity mismatch")
    areas = []
    localities = []
    to_wgs = Transformer.from_crs(3059, 4326, always_xy=True).transform
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        for name in ("Pilsetas", "Pagasti", "Ciemi", "Mazciemi"):
            if "3059" not in archive.read(name + ".prj").decode():
                raise ValueError("Unexpected CRS")
            reader = shapefile.Reader(
                **{
                    ext: io.BytesIO(archive.read(name + "." + ext)) for ext in ("shp", "shx", "dbf")
                },
                encoding=archive.read(name + ".cpg").decode().strip(),
            )
            for row in reader.iterShapeRecords():
                p = row.record.as_dict()
                if p["STATUSS"] != "EKS" or p["DAT_BEIG"]:
                    continue
                code = str(p["KODS"])
                if name in ("Pilsetas", "Pagasti"):
                    geom = shape(row.shape.__geo_interface__)
                    if not geom.is_valid or geom.is_empty:
                        raise ValueError("Invalid official area")
                    # Three metres in the source CRS. This is not cadastral geometry.
                    geom = transform(to_wgs, geom.simplify(3, preserve_topology=True))
                    areas.append(
                        {
                            "code": code,
                            "name": p["SORT_NOS"],
                            "address": p["STD"],
                            "geometry": mapping(geom),
                        }
                    )
                if name != "Pagasti":
                    localities.append(
                        {
                            "name": p["NOSAUKUMS"],
                            "code": code,
                            "area": code if name == "Pilsetas" else str(p["VKUR_CD"]),
                        }
                    )
    if not 550 <= len(areas) <= 700:
        raise ValueError("Incomplete boundary publication")
    return {
        "version": 1,
        "source": {
            "url": BOUNDARY_SOURCE,
            "downloadUrl": URL,
            "license": "CC BY 4.0",
            "updatedAt": metadata["last_modified"],
            "importedAt": datetime.now(UTC).isoformat(),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "simplificationMetres": 3,
        },
        "areas": areas,
        "localities": localities,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    metadata = json.loads(fetch(RESOURCE))["result"]
    raw = args.archive.read_bytes() if args.archive else fetch(URL)
    data = convert(raw, metadata)
    SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=SNAPSHOT.parent, delete=False) as handle:
        json.dump(data, handle, ensure_ascii=False, separators=(",", ":"))
        stage = handle.name
    os.replace(stage, SNAPSHOT)
    print(
        json.dumps(
            {
                "areas": len(data["areas"]),
                "localities": len(data["localities"]),
                "path": str(SNAPSHOT),
            }
        )
    )


if __name__ == "__main__":
    main()
