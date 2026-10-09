"""Import BVKB construction cases and the construction-merchant register (CC0-1.0).

    python -m atlas.import_bis_construction

Resolves five BIS datasets on data.gov.lv (publisher Būvniecības valsts kontroles
birojs, licence CC0-1.0) through the catalogue, reads only the allowlisted
columns (see ``atlas.bis_construction``) and publishes ``bis_construction_cases``,
``bis_case_buildings``, ``bis_builders``, ``bis_builder_activity`` in one
transaction. A failed or much smaller snapshot leaves the previous one in place.
"""

import argparse
import csv
import io
import json
from collections import Counter
from datetime import UTC, datetime
from urllib.parse import urlsplit

import psycopg

from . import bis_construction as bis
from . import import_procurement_notices as base
from .db import psycopg_url

LOCK = 621945
SOURCE_TABLE = "construction_sources"
PUBLISHER = "buvniecibas-valsts-kontroles-birojs"
DATASETS = {
    # key: (package, required columns, title)
    "cases": ("bis_jlyakg7hgslonjnwyrwc6w", bis.CASE_COLUMNS, "BIS būvniecības lietu saraksts"),
    "objects": ("bis_tln9s3hrpjlnucmjip9r3g", bis.OBJECT_COLUMNS, "BIS būvniecības lietu objekti"),
    "builders": ("bis_wq7zpdvxsjck04rrekp-eg", bis.BUILDER_COLUMNS, "BIS būvuzņēmumu saraksts"),
    "history": ("bis_jyjuxga3ihwkq31bv_qznq", bis.HISTORY_COLUMNS, "BIS būvkomersantu statusu izmaiņu vēsture"),
    "activity": ("bis_trsffj40aqhi52ch4mctsw", bis.ACTIVITY_COLUMNS, "BIS informācija par būvkomersanta darbību"),
}  # fmt: skip
TABLES = {
    "bis_construction_cases": """case_number text PRIMARY KEY, authority text, application_type text, object_name text,
        stage text NOT NULL, construction_kind text, created_on date""",
    "bis_case_buildings": "case_number text NOT NULL, building text NOT NULL, parcel text NOT NULL",
    "bis_builders": """registration_number text PRIMARY KEY, register_number text, registered_on date, status text NOT NULL,
        status_since date, class text, class_since date, areas integer NOT NULL""",
    "bis_builder_activity": """registration_number text NOT NULL, year integer NOT NULL, submitted_on date,
        works_lv numeric, works_abroad numeric, own_works_lv numeric, own_works_abroad numeric, services_lv numeric,
        services_abroad numeric, revenue numeric, staff integer""",
}
INDEXES = {
    "bis_construction_cases": [],
    "bis_case_buildings": ["(building)", "(parcel)"],
    "bis_builders": [],
    "bis_builder_activity": ["(registration_number, year)"],
}
MINIMUM = {
    "bis_construction_cases": 100_000,
    "bis_case_buildings": 100_000,
    "bis_builders": 10_000,
}


def resource(package, name):
    """The newest CSV resource of a catalogue entry, after licence and publisher checks."""
    candidates = [
        r for r in package["resources"] if (r.get("format") or "").upper() == "CSV"
    ]
    if not candidates:
        raise ValueError(f"No CSV resource: {name}")
    found = max(candidates, key=lambda r: r.get("last_modified") or "")
    parts = urlsplit(found["url"])
    if parts.hostname != "data.gov.lv" or "/dataset/" not in parts.path:
        raise ValueError(f"Unexpected resource URL: {found['url']}")
    return found


def read(name, columns, found):
    body = base._read(found["url"], "data.gov.lv", base.MAX_CSV)
    reader = csv.DictReader(io.StringIO(body.decode("utf-8-sig"), newline=""))
    base.notices.require_columns(reader.fieldnames, columns, name)
    return list(reader)


def collect():
    packages = {
        key: base._package(name, PUBLISHER) for key, (name, _, _) in DATASETS.items()
    }
    found = {key: resource(packages[key], key) for key in DATASETS}
    rows = {key: read(key, DATASETS[key][1], found[key]) for key in DATASETS}
    case_map = bis.cases(rows["cases"])
    builders = bis.builders(rows["builders"], rows["history"])
    data = {
        "bis_construction_cases": list(case_map.values()),
        "bis_case_buildings": [
            {"case_number": c, "building": b, "parcel": p}
            for c, b, p in bis.case_objects(rows["objects"], case_map)
        ],
        "bis_builders": list(builders.values()),
        "bis_builder_activity": bis.activity(rows["activity"], builders),
    }
    acquired = datetime.now(UTC)
    sources = []
    for key, (name, _, title) in DATASETS.items():
        modified = found[key].get("last_modified")
        sources.append({
            "key": f"bis_{key}", "title": title, "publisher": "Būvniecības valsts kontroles birojs",
            "dataset_url": f"https://data.gov.lv/dati/dataset/{name}", "licence": packages[key]["license_id"],
            "files": [{"name": found[key]["name"], "url": found[key]["url"], "last_modified": modified}],
            "source_modified_at": datetime.fromisoformat(modified).replace(tzinfo=UTC) if modified else None,
            "acquired_at": acquired, "rows": len(rows[key]),
        })  # fmt: skip
    return {"data": data, "sources": sources}


def publish(result, *, allow_coverage_drop=False):
    with psycopg.connect(psycopg_url()) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
        for table, records in result["data"].items():
            columns = [
                c.split()[0] for c in TABLES[table].replace("\n", " ").split(",")
            ]
            if len(records) < MINIMUM.get(table, 0):
                raise ValueError(f"Suspiciously small {table}: {len(records)} rows")
            base.check_drop(conn, table, len(records), allow_coverage_drop)
            base.swap_table(
                conn,
                table,
                TABLES[table],
                INDEXES[table],
                [tuple(r[c] for c in columns) for r in records],
            )
        for item in result["sources"]:
            base.save_source(conn, item, SOURCE_TABLE)
        for table in result["data"]:
            conn.execute(f"ANALYZE {table}")
    return {table: len(records) for table, records in result["data"].items()}


def summary(result):
    data = result["data"]
    stages = {}
    for case in data["bis_construction_cases"]:
        stages[case["stage"]] = stages.get(case["stage"], 0) + 1
    return {
        **{table: len(records) for table, records in data.items()},
        "stages": stages,
        "builder_statuses": dict(Counter(b["status"] for b in data["bis_builders"])),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument(
        "--dry-run", action="store_true", help="download and parse without publishing"
    )
    parser.add_argument("--allow-coverage-drop", action="store_true")
    args = parser.parse_args(argv)
    result = collect()
    report = summary(result)
    if not args.dry_run:
        report["published"] = publish(
            result, allow_coverage_drop=args.allow_coverage_drop
        )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
