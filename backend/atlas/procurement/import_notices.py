"""Import open tenders, bids and offer counts from EIS and IUB open data.

    python -m atlas.procurement.import_notices [--from-year 2018] [--iub-days 730]

Every EIS resource is resolved through the data.gov.lv catalogue (IUB, CC0-1.0)
and every IUB daily notice file through ``open.iub.gov.lv`` after checking the
IUB catalogue entry (CC0-1.0). Only the columns and notice fields the
import reads are cached under the ignored ``.runtime/procurement-notices/``
directory (never contact persons, e-mails or phone numbers; the original
download's SHA-256 is recorded); unchanged EIS resources and older IUB days are
reused. All tables are swapped in one transaction, so a failed
import leaves the previous publication in place.
"""

import argparse
import csv
import gzip
import hashlib
import json
import re
import shutil
import urllib.error
import urllib.request
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode, urlsplit

import psycopg
from psycopg.types.json import Jsonb

from ..core.crawler import USER_AGENT
from ..core.db import psycopg_url
from ..core.paths import RUNTIME
from . import notices

ROOT = RUNTIME / "procurement-notices"
CATALOG = "https://data.gov.lv/dati/api/3/action/package_show?"
LICENCE = "CC0-1.0"
EIS_DATASETS = {
    # key: (package, resource kind in EIS_E_IEPIRKUMI_{KIND}_{YEAR}.csv, title)
    "eis_announced": (
        "izsludinato-iepirkumu-datu-grupa",
        "IZSLUDINATIE",
        "EIS izsludinātie iepirkumi",
    ),
    "eis_amendments": ("iepirkumu-grozijumu-datu-grupa", "GROZIJUMI", "EIS iepirkumu grozījumi"),
    "eis_openings": (
        "iepirkumu-piedavajumu-atversanu-datu-grupa",
        "ATVERSANA",
        "EIS piedāvājumu atvēršana",
    ),
}
# The EIS datasets moved from VDAA to IUB in December 2026; names and licence stayed the same.
EIS_PUBLISHER = "iub"
IUB_PACKAGE = "publisko-iepirkumu-pazinojumi"
IUB_PUBLISHER = "iub"
IUB_BASE = "https://open.iub.gov.lv/data/notice"
IUB_FIRST_DAY = date(2023, 10, 25)  # eForms notices start here.
MAX_CSV = 200 * 1024 * 1024
MAX_JSON = 40 * 1024 * 1024
MAX_DROP = 0.8
LOCK = 621942
HEADERS = {"User-Agent": USER_AGENT}
EIS_COLUMNS = {
    "eis_announced": notices.ANNOUNCED_COLUMNS,
    "eis_amendments": notices.AMENDMENT_COLUMNS,
    "eis_openings": notices.OPENING_COLUMNS,
}

TABLES = {
    "procurement_tenders": """id text PRIMARY KEY, source text NOT NULL, eis_procurement_id text,
        iub_notice_id text, title text NOT NULL, reference text, buyer_number text NOT NULL,
        buyer_name text NOT NULL, cpv_code text, cpv_label text, cpv_additional jsonb NOT NULL,
        subject_type text, procedure text, legal_framework text, published_on date,
        deadline_at timestamptz NOT NULL, deadline_changed_on date, lot_count integer,
        value_kind text, value numeric, value_min numeric, value_max numeric, currency text,
        eis_url text, iub_url text, search_text text NOT NULL""",
    "procurement_bids": """procurement_id text NOT NULL, lot text NOT NULL, buyer_number text, buyer_name text,
        bidder_kind text NOT NULL, bidder_number text, dps boolean NOT NULL, title text,
        reference text, procedure text, opened_on date, year integer""",
    "procurement_lot_offers": """procurement_id text NOT NULL, lot text NOT NULL, buyer_number text,
        source text NOT NULL, offers integer NOT NULL, opened_on date, year integer""",
    "procurement_cpv_labels": "code text PRIMARY KEY, label text NOT NULL",
}
INDEXES = {
    "procurement_tenders": ["(deadline_at, id)", "(buyer_number)", "(cpv_code)"],
    "procurement_bids": [
        "(bidder_number) WHERE bidder_number IS NOT NULL",
        "(procurement_id, lot)",
    ],
    "procurement_lot_offers": ["(buyer_number, year)"],
    "procurement_cpv_labels": [],
}
SOURCE_TABLE = """CREATE TABLE IF NOT EXISTS {table}(
    key text PRIMARY KEY, title text NOT NULL, publisher text NOT NULL, dataset_url text NOT NULL,
    licence text NOT NULL, files jsonb NOT NULL, source_modified_at timestamptz,
    acquired_at timestamptz NOT NULL, rows integer NOT NULL)"""


def _check_url(url, host):
    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or parts.hostname != host
        or parts.username
        or parts.password
        or parts.port not in (None, 443)
    ):
        raise ValueError(f"Unexpected source URL: {url}")


def open_source(url, host):
    _check_url(url, host)
    response = urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=120)
    if urlsplit(response.url).hostname != host:
        response.close()
        raise ValueError("Unexpected source redirect")
    return response


def read_source(url, host, maximum):
    with open_source(url, host) as response:
        body = response.read(maximum + 1)
    if len(body) > maximum:
        raise ValueError(f"Source exceeds import bound: {url}")
    return body


def catalogue_package(name, publisher):
    package = json.loads(
        read_source(CATALOG + urlencode({"id": name}), "data.gov.lv", 2 * 1024 * 1024)
    )["result"]
    if (
        package.get("license_id") != LICENCE
        or (package.get("organization") or {}).get("name") != publisher
    ):
        raise ValueError(f"Licence or publisher changed; review required: {name}")
    return package


def eis_resources(key, years, root=ROOT):
    """Download (or reuse) each requested year's CSV after catalogue checks."""
    package_name, kind, _ = EIS_DATASETS[key]
    package = catalogue_package(package_name, EIS_PUBLISHER)
    pattern = re.compile(rf"EIS_E_IEPIRKUMI_{kind}_([0-9]{{4}})\.csv", re.IGNORECASE)
    files = []
    for resource in package["resources"]:
        match = pattern.fullmatch(resource.get("name") or "")
        if (
            not match
            or int(match[1]) not in years
            or (resource.get("format") or "").upper() != "CSV"
        ):
            continue
        folder = root / "eis" / key
        folder.mkdir(parents=True, exist_ok=True)
        manifest = folder / f"{match[1]}.json"
        modified = resource.get("last_modified") or resource.get("metadata_modified")
        known = json.loads(manifest.read_text()) if manifest.exists() else {}
        path = folder / f"{match[1]}.csv"
        current = known.get("last_modified") == modified and known.get("id") == resource["id"]
        if not (current and known.get("projected") and path.exists()):
            temporary = path.with_suffix(".part")
            digest = hashlib.sha256()
            with (
                open_source(resource["url"], "data.gov.lv") as response,
                temporary.open("wb") as out,
            ):
                size = 0
                while chunk := response.read(1024 * 1024):
                    size += len(chunk)
                    if size > MAX_CSV:
                        raise ValueError(f"EIS resource exceeds import bound: {resource['name']}")
                    digest.update(chunk)
                    out.write(chunk)
            project_csv(temporary, path, EIS_COLUMNS[key], resource["name"])
            known = {"id": resource["id"], "name": resource["name"], "url": resource["url"], "projected": True,
                     "last_modified": modified, "sha256": digest.hexdigest(), "bytes": size}  # fmt: skip
            manifest.write_text(json.dumps(known))
        files.append({**known, "year": int(match[1]), "path": str(path)})
    found = {f["year"] for f in files}
    if not found or max(years) not in found and max(years) - 1 not in found:
        raise ValueError(f"EIS {kind} resources for {sorted(years)} not found")
    return package, sorted(files, key=lambda f: f["year"])


def csv_reader(handle):
    header = handle.readline()
    handle.seek(0)
    # Files up to 2023 use semicolons, later ones commas.
    return csv.DictReader(handle, delimiter=";" if header.count(";") > header.count(",") else ",")


def project_csv(source, target, columns, label):
    """Keep only the columns the import reads, then drop the full download."""
    columns = sorted(columns)
    partial = target.with_suffix(".projecting")
    with (
        open(source, encoding="utf-8-sig", newline="") as handle,
        partial.open("w", newline="") as out,
    ):
        reader = csv_reader(handle)
        notices.require_columns(reader.fieldnames, set(columns), label)
        writer = csv.DictWriter(out, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(
            {k: notices.unwrap(v) for k, v in row.items() if k in columns} for row in reader
        )
    partial.replace(target)
    source.unlink()


def eis_rows(files, required, label):
    """Stream CSV rows (oldest year first) tagged with their file and year."""
    for item in files:
        with open(item["path"], encoding="utf-8-sig", newline="") as handle:
            reader = csv_reader(handle)
            notices.require_columns(reader.fieldnames, required, label)
            for row in reader:
                row = {key: notices.unwrap(value) for key, value in row.items()}
                row["_file"], row["_year"] = item["name"], item["year"]
                yield row


def iub_days(
    first, last, refresh_days, root=ROOT, folder="iub-notices", project=notices.iub_projection
):
    """Daily IUB notice files; days already archived are reused except the newest ones.

    ``project`` reduces each notice to an allowlist before it is cached under ``folder``;
    returning None drops the notice."""
    catalogue_package(IUB_PACKAGE, IUB_PUBLISHER)
    shutil.rmtree(root / "iub", ignore_errors=True)  # Unprojected files of an earlier version.
    files, day = [], first
    while day <= last:
        name = day.strftime("%d-%m-%Y.json")
        path = root / folder / str(day.year) / f"{name}.gz"
        missing = path.with_suffix(".missing")
        recent = (last - day).days < refresh_days
        if recent or not (path.exists() or missing.exists()):
            url = f"{IUB_BASE}/{day:%Y}/{day:%m}/{name}"
            try:
                with open_source(url, "open.iub.gov.lv") as response:
                    is_json = "json" in (response.headers.get("Content-Type") or "")
                    body = response.read(MAX_JSON + 1)
            except urllib.error.HTTPError as error:
                if error.code != 404:
                    raise
                is_json, body = False, b""
            if len(body) > MAX_JSON:
                raise ValueError(f"IUB notice file exceeds import bound: {name}")
            path.parent.mkdir(parents=True, exist_ok=True)
            if is_json:
                batch = json.loads(body)
                if not isinstance(batch, list):
                    raise ValueError(f"Unexpected IUB notice file: {name}")
                projected = [
                    p for p in (project(n) for n in batch if isinstance(n, dict)) if p is not None
                ]
                path.write_bytes(gzip.compress(json.dumps(projected, ensure_ascii=False).encode()))
                missing.unlink(missing_ok=True)
            elif not recent:
                missing.touch()  # The index has no file for this day.
        if path.exists():
            files.append({"day": day, "path": path})
        day += timedelta(days=1)
    return files


def iub_records(files):
    records = []
    for item in files:
        batch = json.loads(gzip.decompress(item["path"].read_bytes()))
        for notice in batch:
            notice["_day"] = item["day"]
        records += notices.iub_notices(batch)
    return records


def eis_opened(bids, offers):
    """Every EIS procurement with openings, dynamic purchasing systems (bids only, no offer rows) included."""
    return {o["procurement_id"] for o in offers} | {b["procurement_id"] for b in bids}


def collect(now, from_year, iub_first, refresh_days, root=ROOT):
    current = now.astimezone(notices.RIGA).year
    recent_years = {current - 1, current}
    announced_package, announced_files = eis_resources("eis_announced", recent_years, root)
    amendment_package, amendment_files = eis_resources("eis_amendments", recent_years, root)
    opening_package, opening_files = eis_resources(
        "eis_openings", set(range(from_year, current + 1)), root
    )
    eis = notices.announced(eis_rows(announced_files, notices.ANNOUNCED_COLUMNS, "EIS announced"))
    changes = notices.amendments(
        eis_rows(amendment_files, notices.AMENDMENT_COLUMNS, "EIS amendments")
    )
    bids, offers = notices.openings(
        eis_rows(opening_files, notices.OPENING_COLUMNS, "EIS openings")
    )
    iub_files = iub_days(iub_first, now.astimezone(notices.RIGA).date(), refresh_days, root)
    iub = iub_records(iub_files)
    labels = {
        t["cpv_code"]: t["cpv_label"] for t in eis.values() if t["cpv_code"] and t["cpv_label"]
    }
    labels.update(
        {c["code"]: c["label"] for t in eis.values() for c in t["cpv_additional"] if c["label"]}
    )
    tenders = notices.open_tenders(eis, changes, iub, now, labels)
    offers += notices.iub_offers(iub, eis_opened(bids, offers))
    acquired = datetime.now(UTC)

    def source(key, package, files, rows):
        _, _, title = EIS_DATASETS[key]
        listed = [{k: f[k] for k in ("name", "url", "last_modified", "sha256")} for f in files]
        modified = max((f["last_modified"] for f in files if f.get("last_modified")), default=None)
        if modified:
            # CKAN resource timestamps are naive UTC.
            modified = datetime.fromisoformat(modified).replace(tzinfo=UTC)
        return {"key": key, "title": title, "publisher": "IUB (EIS)",
                "dataset_url": f"https://data.gov.lv/dati/dataset/{package['name']}", "licence": package["license_id"],
                "files": listed, "source_modified_at": modified, "acquired_at": acquired, "rows": rows}  # fmt: skip

    iub_modified = max((f["day"] for f in iub_files), default=None)
    sources = [
        source("eis_announced", announced_package, announced_files, len(eis)),
        source("eis_amendments", amendment_package, amendment_files, len(changes)),
        source("eis_openings", opening_package, opening_files, len(bids)),
        {"key": "iub_notices", "title": "IUB publisko iepirkumu paziņojumi (eForms)",
         "publisher": "Iepirkumu uzraudzības birojs", "dataset_url": f"https://data.gov.lv/dati/dataset/{IUB_PACKAGE}",
         "licence": LICENCE, "files": [{"from": iub_first.isoformat(), "days": len(iub_files), "url": IUB_BASE}],
         "source_modified_at": datetime.combine(iub_modified, datetime.min.time(), UTC) if iub_modified else None,
         "acquired_at": acquired, "rows": len(iub)},
    ]  # fmt: skip
    cpv_labels = [{"code": code, "label": label} for code, label in sorted(labels.items())]
    return {
        "tenders": tenders,
        "bids": bids,
        "offers": offers,
        "cpv_labels": cpv_labels,
        "sources": sources,
    }


def _rows(table, records):
    columns = [c.split()[0] for c in TABLES[table].split(",")]
    return [
        tuple(Jsonb(r[c]) if c == "cpv_additional" else r.get(c) for c in columns) for r in records
    ]


def swap_table(conn, table, ddl, indexes, rows):
    """Load ``rows`` into ``table_next`` and swap it in; the old copy stays as ``table_previous``."""
    existing = conn.execute("SELECT to_regclass(%s)", (table,)).fetchone()[0]
    conn.execute(f"DROP TABLE IF EXISTS {table}_next")
    conn.execute(f"CREATE TABLE {table}_next ({ddl})")
    with conn.cursor().copy(f"COPY {table}_next FROM STDIN") as copy:
        for row in rows:
            copy.write_row(row)
    for position, expression in enumerate(indexes):
        conn.execute(f"CREATE INDEX {table}_next_{position} ON {table}_next {expression}")
    conn.execute(f"DROP TABLE IF EXISTS {table}_previous")
    if existing:
        conn.execute(f"ALTER TABLE {table} RENAME TO {table}_previous")
        for position in range(len(indexes)):
            conn.execute(
                f"ALTER INDEX IF EXISTS {table}_{position} RENAME TO {table}_previous_{position}"
            )
    conn.execute(f"ALTER TABLE {table}_next RENAME TO {table}")
    for position in range(len(indexes)):
        conn.execute(f"ALTER INDEX {table}_next_{position} RENAME TO {table}_{position}")


def save_source(conn, item, table="procurement_notice_sources"):
    conn.execute(SOURCE_TABLE.format(table=table))
    conn.execute(
        f"""INSERT INTO {table} VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT (key) DO UPDATE SET title=EXCLUDED.title, publisher=EXCLUDED.publisher,
        dataset_url=EXCLUDED.dataset_url, licence=EXCLUDED.licence, files=EXCLUDED.files,
        source_modified_at=EXCLUDED.source_modified_at, acquired_at=EXCLUDED.acquired_at,
        rows=EXCLUDED.rows""",
        (item["key"], item["title"], item["publisher"], item["dataset_url"], item["licence"],
         Jsonb(item["files"]), item["source_modified_at"], item["acquired_at"], item["rows"]),
    )  # fmt: skip


def check_drop(conn, table, count, allow):
    """Refuse a snapshot that lost most of the previous rows."""
    if allow or not conn.execute("SELECT to_regclass(%s)", (table,)).fetchone()[0]:
        return
    previous = conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
    if count < previous * MAX_DROP:
        raise ValueError(f"Unexpected coverage drop in {table}: {previous} -> {count}")


def publish(result, *, allow_coverage_drop=False):
    data = {"procurement_tenders": result["tenders"], "procurement_bids": result["bids"],
            "procurement_lot_offers": result["offers"], "procurement_cpv_labels": result["cpv_labels"]}  # fmt: skip
    with psycopg.connect(psycopg_url()) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
        for table, records in data.items():
            # Open tenders legitimately come and go; history tables only grow.
            if table in ("procurement_bids", "procurement_lot_offers"):
                check_drop(conn, table, len(records), allow_coverage_drop)
            swap_table(conn, table, TABLES[table], INDEXES[table], _rows(table, records))
        for item in result["sources"]:
            save_source(conn, item)
        for table in data:
            conn.execute(f"ANALYZE {table}")
    return {table: len(records) for table, records in data.items()}


def summary(result):
    bids = result["bids"]
    kinds = {}
    for bid in bids:
        kinds[bid["bidder_kind"]] = kinds.get(bid["bidder_kind"], 0) + 1
    return {
        "open_tenders": len(result["tenders"]),
        "open_tenders_from_iub_only": sum(1 for t in result["tenders"] if t["source"] == "iub"),
        "bids": len(bids),
        "bidder_kinds": kinds,
        "lots_with_offer_counts": len(result["offers"]),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument(
        "--from-year", type=int, default=2018, help="first year of EIS offer openings"
    )
    parser.add_argument("--iub-days", type=int, default=730, help="days of IUB notices to read")
    parser.add_argument(
        "--iub-refresh-days", type=int, default=7, help="recent IUB days to download again"
    )
    parser.add_argument("--folder", type=Path, default=ROOT)
    parser.add_argument(
        "--dry-run", action="store_true", help="download and parse without publishing"
    )
    parser.add_argument("--allow-coverage-drop", action="store_true")
    parser.add_argument("--clear-cache", action="store_true")
    args = parser.parse_args(argv)
    if args.clear_cache and args.folder.exists():
        shutil.rmtree(args.folder)
    now = datetime.now(UTC)
    first = max(IUB_FIRST_DAY, now.date() - timedelta(days=args.iub_days))
    result = collect(now, args.from_year, first, args.iub_refresh_days, args.folder)
    report = summary(result)
    if not args.dry_run:
        report["published"] = publish(result, allow_coverage_drop=args.allow_coverage_drop)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
