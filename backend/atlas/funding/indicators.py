"""Allowlisted CFLA planned/achieved indicators, linked by exact project numbers.

2014–2020 publishes planned output values only. Missing achieved values are
never interpreted as zero or derived from gender/category subtotals.
"""

import argparse
import csv
import hashlib
import json
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from fastapi import HTTPException
from psycopg.types.json import Jsonb
from sqlalchemy import text

from ..core.crawler import USER_AGENT
from ..core.db import engine, psycopg_url
from ..core.domain import clean
from .projects import PROGRAMS, project_key, public_amount
from .published_projects import ready

RESOURCES = {
    "1420": "4a008b7d-de8b-4d87-890f-9c0189842591",
    "2127": "70baa2e5-9f40-481e-a035-1fea0fe8fbec",
    "af": "bc1797fa-f5d9-4da6-8d51-4ef258b050d3",
}
REQUIRED = {"ProjektaNumurs", "Nosaukums", "PlanotaVertiba", "Mervieniba"}
MAX_BYTES = 25 * 1024 * 1024


def source_url(program):
    return f"https://data.gov.lv/dati/dataset/{PROGRAMS[program][1]}/resource/{RESOURCES[program]}"


def official_download_url(url):
    try:
        parsed = urllib.parse.urlsplit(url)
        return (
            parsed.scheme == "https"
            and parsed.hostname == "data.gov.lv"
            and not parsed.username
            and not parsed.password
            and parsed.port in (None, 443)
        )
    except ValueError:
        return False


def indicator_record(program, row, source_row, observed):
    number = clean(row.get("ProjektaNumurs"))
    label = clean(row.get("Nosaukums"))
    if not number or not label:
        raise ValueError("Indicator lacks exact project number or source label")
    return {
        "id": f"{program}:{source_row}",
        "project_id": project_key(program, number),
        "project_number": number,
        "label": label,
        "kind": clean(row.get("RaditajaVeids")),
        "category": clean(row.get("Kategorija")),
        "unit": clean(row.get("Mervieniba")),
        "planned": public_amount(row.get("PlanotaVertiba")),
        "achieved": public_amount(row.get("SasniegtaVertiba")) if program != "1420" else None,
        "achieved_published": program != "1420" and "SasniegtaVertiba" in row,
        "deadline_text": clean(row.get("PlanotaisSasniegsanasTermins")),
        "source_url": source_url(program),
        "snapshot_at": observed,
    }


def download(folder):
    """Verify official resource identity and CC0, then save originals+hashes."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    metadata = {}
    for program, resource_id in RESOURCES.items():
        package_id = PROGRAMS[program][1]
        request = urllib.request.Request(
            f"https://data.gov.lv/dati/api/3/action/package_show?id={package_id}",
            headers={"User-Agent": USER_AGENT},
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            if not official_download_url(response.url):
                raise ValueError("Unexpected CFLA metadata redirect")
            package = json.load(response)["result"]
        if package.get("id") != package_id or package.get("license_id") != "CC0-1.0":
            raise ValueError("Unexpected CFLA source identity or licence")
        resource = next((r for r in package["resources"] if r["id"] == resource_id), None)
        url = resource["url"] if resource else ""
        if not official_download_url(url):
            raise ValueError("Unexpected CFLA download URL")
        with urllib.request.urlopen(
            urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=45
        ) as response:
            if not official_download_url(response.url):
                raise ValueError("Unexpected CFLA file redirect")
            content = response.read(MAX_BYTES + 1)
        if len(content) > MAX_BYTES:
            raise ValueError("CFLA indicator file exceeds maximum size")
        path = folder / f"indicators_{program}.csv"
        path.write_bytes(content)
        metadata[program] = {
            "resource_id": resource_id,
            "source_url": source_url(program),
            "download_url": url,
            "licence": "CC0-1.0",
            "observed_at": datetime.now(UTC).isoformat(),
            "sha256": hashlib.sha256(content).hexdigest(),
        }
    (folder / "sources.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def import_indicators(folder):
    folder = Path(folder)
    metadata = json.loads((folder / "sources.json").read_text(encoding="utf-8"))
    rows = []
    for program, resource_id in RESOURCES.items():
        path = folder / f"indicators_{program}.csv"
        if path.stat().st_size > MAX_BYTES:
            raise ValueError("CFLA indicator file exceeds maximum size")
        info = metadata[program]
        if (
            info.get("resource_id") != resource_id
            or info.get("licence") != "CC0-1.0"
            or hashlib.sha256(path.read_bytes()).hexdigest() != info.get("sha256")
        ):
            raise ValueError("Indicator source identity, licence or hash mismatch")
        with path.open(encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source)
            if not REQUIRED.issubset(reader.fieldnames or []):
                raise ValueError("CFLA indicator source schema changed")
            if program != "1420" and "SasniegtaVertiba" not in reader.fieldnames:
                raise ValueError("CFLA achieved indicator source schema changed")
            items = [
                indicator_record(program, row, index, info["observed_at"])
                for index, row in enumerate(reader, 1)
            ]
        if not items:
            raise ValueError("Empty indicator source")
        rows.extend(items)
    with psycopg.connect(psycopg_url()) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(621914)")
        known = {r[0] for r in conn.execute("SELECT id FROM funding_projects")}
        linked = [r for r in rows if r["project_id"] in known]
        if not linked:
            raise ValueError("No indicators match existing exact project identities")
        old = conn.execute("SELECT to_regclass('funding_indicators')").fetchone()[0]
        if (
            old
            and len(linked)
            < conn.execute("SELECT count(*) FROM funding_indicators").fetchone()[0] * 0.9
        ):
            raise ValueError("Unexpected indicator coverage drop")
        conn.execute("DROP TABLE IF EXISTS funding_indicators_next")
        conn.execute(
            """CREATE TABLE funding_indicators_next(project_id text,source_id text,data jsonb NOT NULL,
            PRIMARY KEY(project_id,source_id))"""
        )
        with conn.cursor().copy("COPY funding_indicators_next FROM STDIN") as copy:
            for row in linked:
                copy.write_row((row["project_id"], row["id"], Jsonb(row)))
        conn.execute("DROP TABLE IF EXISTS funding_indicators")
        conn.execute("ALTER TABLE funding_indicators_next RENAME TO funding_indicators")
        conn.execute("ANALYZE funding_indicators")
    return {
        "source_rows": len(rows),
        "matched_rows": len(linked),
        "projects": len({r["project_id"] for r in linked}),
        "unmatched_rows": len(rows) - len(linked),
        "sources": metadata,
    }


def load(reference, limit=10, offset=0):
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout = '8s'"))
        ready(conn)
        if not conn.execute(
            text("SELECT 1 FROM funding_projects WHERE id=:id"), {"id": reference}
        ).scalar():
            raise HTTPException(404, "Projekts nav atrasts.")
        if not conn.execute(text("SELECT to_regclass('funding_indicators')")).scalar():
            return {"available": False, "items": [], "total": 0, "limit": limit, "offset": offset}
        params = {"id": reference, "limit": limit, "offset": offset}
        total = conn.execute(
            text("SELECT count(*) FROM funding_indicators WHERE project_id=:id"), params
        ).scalar_one()
        items = list(
            conn.execute(
                text(
                    """SELECT data FROM funding_indicators WHERE project_id=:id
                    ORDER BY data->>'label',source_id LIMIT :limit OFFSET :offset"""
                ),
                params,
            ).scalars()
        )
    return {"available": True, "items": items, "total": total, "limit": limit, "offset": offset}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_dir")
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    if args.download:
        download(args.source_dir)
    print(json.dumps(import_indicators(args.source_dir), ensure_ascii=False, indent=2))
