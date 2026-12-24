"""Manual official energy/population snapshot import. No recurring job is created.

Run from backend: python -m atlas.maps.context.import_energy_population
"""

import argparse
import io
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request

from ...core.crawler import USER_AGENT
from ...core.paths import ROOT
from ..cache import no_redirect_opener
from .energy_population import (
    ENERGY_SOURCE,
    OBJECT_SOURCE,
    POPULATION_SOURCE,
    building_energy_collection,
    population_density_collection,
    publish,
)

ENERGY_RESOURCE = "212c0946-a06e-4c2c-8112-833b2969b44b"
OBJECT_RESOURCE = "b043490e-dd6f-4ae0-9bc6-d08332b13e4f"
ENERGY_PACKAGE = "075498f5-0136-47d7-af86-0066acb0264c"
OBJECT_PACKAGE = "b7ae9c99-583b-4e8a-9b5d-bc2369ad6da2"


HTTP = no_redirect_opener("Unexpected upstream redirect")


def download(url, maximum):
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or parsed.netloc not in ("data.gov.lv", "geo.stat.gov.lv")
        or parsed.username
        or parsed.password
        or parsed.fragment
    ):
        raise ValueError("Unapproved public source URL")
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"})
    with HTTP.open(request, timeout=45) as response:
        if (
            response.headers.get("Content-Length")
            and int(response.headers["Content-Length"]) > maximum
        ):
            raise ValueError("Upstream source exceeds size limit")
        raw = response.read(maximum + 1)
        if len(raw) > maximum:
            raise ValueError("Upstream source exceeds size limit")
        return raw


def resource(resource_id, package_id):
    url = "https://data.gov.lv/dati/api/3/action/resource_show?" + urlencode({"id": resource_id})
    result = json.loads(download(url, 100_000))
    data = result.get("result", {})
    prefix = f"https://data.gov.lv/dati/dataset/{package_id}/resource/{resource_id}/download/"
    if (
        result.get("success") is not True
        or data.get("id") != resource_id
        or data.get("package_id") != package_id
        or not data.get("url", "").startswith(prefix)
        or not data["url"].endswith(".csv")
    ):
        raise ValueError("Official BIS resource identity changed")
    return data


def import_energy(output, cadastre, fetched_at):
    certs = resource(ENERGY_RESOURCE, ENERGY_PACKAGE)
    objects = resource(OBJECT_RESOURCE, OBJECT_PACKAGE)
    raw_certs = download(certs["url"], 48 * 1024 * 1024)
    raw_objects = download(objects["url"], 16 * 1024 * 1024)
    source = {
        "publisher": "BIS / Būvniecības valsts kontroles birojs",
        "url": ENERGY_SOURCE,
        "licence": "CC0-1.0",
        "fetchedAt": fetched_at,
        "updatedAt": certs.get("last_modified"),
        "resourceUrl": certs["url"],
        "objectRelationsUrl": OBJECT_SOURCE,
        "objectRelationsUpdatedAt": objects.get("last_modified"),
    }
    data = building_energy_collection(
        io.StringIO(raw_certs.decode("utf-8-sig")),
        io.StringIO(raw_objects.decode("utf-8-sig")),
        cadastre,
        source,
    )
    result = publish(data, output / "buildingEnergy.geojson")
    return {**result, "excluded": data["metadata"]["excluded"]}


def import_population(output, fetched_at):
    # This is the public map's own published 1 km export; no admin/unpublished data.
    metadata_url = "https://geo.stat.gov.lv/s2c/varspat?" + urlencode(
        {"lang": "lv", "var_tree_id": "26", "unpublished": "false"}
    )
    metadata = json.loads(download(metadata_url, 1_000_000))
    if metadata.get("legend_title") != "Starp 1 un 10 norādīts kā 5.":
        raise ValueError("CSP disclosure rule changed; review the importer before publishing")
    grids = [
        r
        for r in metadata.get("result", [])
        if r.get("su_id") == "20" and r.get("name") == "Režģis 1 km² (sauszeme)"
    ]
    if len(grids) != 1:
        raise ValueError("Official population grid identity changed")
    grid = grids[0]
    periods = [
        d
        for d in grid.get("dates", [])
        if re.fullmatch(r"\d+", str(d.get("id")))
        and d.get("maintable") == "TER010"
        and d.get("subtable") == "_01"
        and str(d.get("date", ""))[:10] <= fetched_at[:10]
    ]
    if not periods:
        raise ValueError("No published population grid period")
    period = max(periods, key=lambda d: d["date"])
    values_url = "https://geo.stat.gov.lv/s2c/varval?" + urlencode(
        {"prop": "1", "var_values_id": period["id"], "lang": "lv", "limit": "0"}
    )
    values = json.loads(download(values_url, 40 * 1024 * 1024))
    source = {
        "publisher": "Centrālā statistikas pārvalde",
        "url": POPULATION_SOURCE,
        "licence": "CC BY 4.0",
        "fetchedAt": fetched_at,
        "updatedAt": period.get("maintable_lastupdated"),
        "publishedAt": period.get("publish_on"),
        "referenceDate": period["date"][:10],
        "resourceUrl": values_url,
        "metadataUrl": metadata_url,
        "table": "TER010",
        "licenceUrl": "https://geo.stat.gov.lv/stage2/locale.json",
    }
    data = population_density_collection(values, grid, source)
    result = publish(data, output / "populationDensity.geojson")
    return {
        **result,
        "year": data["metadata"]["year"],
        "suppressedCount": data["metadata"]["suppressedCount"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--kind", choices=("all", "buildingEnergy", "populationDensity"), default="all"
    )
    parser.add_argument("--output", type=Path, default=ROOT / ".runtime" / "map-community")
    parser.add_argument("--cadastre", type=Path, default=ROOT / ".runtime" / "cadastre.sqlite")
    args = parser.parse_args()
    fetched_at = datetime.now(UTC).isoformat()
    if args.kind in ("all", "buildingEnergy"):
        print(
            json.dumps(import_energy(args.output, args.cadastre, fetched_at), ensure_ascii=False),
            flush=True,
        )
    if args.kind in ("all", "populationDensity"):
        print(
            json.dumps(import_population(args.output, fetched_at), ensure_ascii=False), flush=True
        )


if __name__ == "__main__":
    main()
