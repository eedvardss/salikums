"""Build the base company snapshot (``ur_data.db``) from public open data.

Run from ``backend/``::

    .venv/bin/python -m atlas.companies.build_ur_snapshot [DIR] [--skip-download]

Downloads the Uzņēmumu reģistrs and VID register files, the EIS procurement results and the
CFLA EU-fund files from data.gov.lv into DIR (default ``.runtime/ur-source``), then loads
the register files into ``DIR/SQLite/ur_data.db``. ``atlas-import DIR/SQLite/ur_data.db``
publishes it; the importer reads the EIS and EU-fund CSVs straight from DIR.

Files are found by listing each publisher's datasets in the data.gov.lv catalogue (CKAN)
and matching the published file name. A file that is missing, published twice, or under a
licence outside ``LICENCES`` stops the build before anything is replaced. The chosen URLs
and licences go to ``DIR/sources.json``, which the importer uses for its source list.
Nothing here runs on a schedule.

Loading keeps the published text. A column becomes NUMERIC only when every filled value
is a plain decimal number without a leading zero and its name does not mark an
identifier, so registration numbers, codes and names always stay text. Empty values are
stored as NULL; rows with a different field count than the header are skipped and counted.

VID publishes only the latest quarter of quarterly tax totals. Earlier quarters are carried
over from the previous ``ur_data.db`` in DIR (or ``--history-from``), so the history grows
with each build instead of resetting.
"""

import argparse
import csv
import json
import re
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlencode, urlparse

from ..core.paths import ROOT
from ..funding.projects import PROGRAMS
from ..registers.environment import download_file, read_url
from .import_ur import COMPANY_KEYS, REQUIRED_TABLES

DEFAULT_DIR = ROOT / ".runtime/ur-source"
HOSTS = ("data.gov.lv",)
API = "https://data.gov.lv/dati/api/3/action/"
MAX_BYTES = 4 * 1024**3
LICENCES = {"cc0-1.0", "cc-zero", "cc-by-4.0", "cc-by"}

# Every table the importer reads, by publisher (data.gov.lv organisation).
REGISTER_TABLES = (
    *REQUIRED_TABLES,
    *COMPANY_KEYS,
    "members_joint_owners",
    "stockholders_joint_owners",
    "reorganizations",
)
REGISTER_PUBLISHERS = ("ur", "valsts-ienemumu-dienests")
EIS_PUBLISHER = "vdaa"
EIS_FILE = re.compile(r"eis_e_iepirkumi_rezultati_\d{4}\.csv")
EU_FUND_FILES = {
    "saraksts": "es_fondu_projektu_saraksts.csv",
    "partneri": "es_fondu_projektu_sadarbibas_partneri.csv",
    "ligumi": "es_fondu_projektu_iepirkumu_ligumi.csv",
    "maksajumi": "es_fondu_projektu_veiktie_maksajumi.csv",
}

# Address-register, postal and municipality codes (addressid, index, region, city), Latvian "kods"
# columns and URIs are identifiers too, even while every published value happens to be a plain number.
IDENTIFIER = re.compile(
    r"(^id$|_id$|regcode|registracijas|reg_?nr|regno|numurs|^atvk$|(number|identifier|code|kods)$"
    r"|^(addressid|index|region|city|uri)$)",
    re.IGNORECASE,
)
DECIMAL = re.compile(r"-?(0|[1-9]\d*)(\.\d+)?")
# Quarterly VID totals: stored as published text, older quarters kept between builds.
QUARTERLY_TAX = "pdb_samaksato_nodoklu_kopsummas_cet"
QUARTER = "Taksacijas_gads_ceturksnis"
QUARTER_LABEL = re.compile(r"[0-9]{4}\. gada [1-4]\. ceturksnis")
UNIT = {"ONES": 1, "THOUSANDS": 1000}


def log(message):
    print(message, flush=True)


# --- Download ------------------------------------------------------------------


def ckan(action, **query):
    body = read_url(f"{API}{action}?{urlencode(query)}", HOSTS, 128 * 1024 * 1024)
    reply = json.loads(body)
    if not reply.get("success"):
        raise ValueError(f"Catalogue request {action} failed")
    return reply["result"]


def published_files(package):
    """{file name: resource url} for a dataset's downloads hosted on data.gov.lv."""
    files = {}
    for resource in package.get("resources", []):
        parts = urlparse(resource.get("url") or "")
        if parts.scheme == "https" and parts.hostname in HOSTS:
            files[parts.path.rsplit("/", 1)[-1]] = resource["url"]
    return files


def source(package, url):
    licence = (package.get("license_id") or "").lower()
    if licence not in LICENCES:
        raise ValueError(
            f"{package['name']}: licence {licence or 'missing'} is not on the reuse list"
        )
    return {
        "url": url,
        "dataset": f"https://data.gov.lv/dati/dataset/{package['name']}",
        "publisher": package.get("organization", {}).get("title"),
        "licence": package.get("license_title") or package["license_id"],
    }


def _offered_files():
    """{file name: [(package, url), ...]} across the register and EIS publishers' datasets."""
    offered = {}
    for publisher in (*REGISTER_PUBLISHERS, EIS_PUBLISHER):
        for package in ckan("package_search", fq=f"organization:{publisher}", rows=1000)["results"]:
            for name, url in published_files(package).items():
                offered.setdefault(name, []).append((package, url))
    return offered


def _register_plan(offered):
    """Each register table's CSV, which must be published exactly once."""
    plan = {}
    for table in REGISTER_TABLES:
        matches = offered.get(f"{table}.csv", [])
        if len(matches) != 1:
            raise ValueError(
                f"{table}.csv is published {len(matches)} times in the register catalogue, expected once"
            )
        plan[f"{table}.csv"] = source(*matches[0])
    return plan


def _eis_plan(offered):
    """Every yearly EIS procurement result file, each published exactly once."""
    years = sorted(name for name in offered if EIS_FILE.fullmatch(name))
    if not years:
        raise ValueError("No EIS procurement result files in the catalogue")
    if twice := [name for name in years if len(offered[name]) != 1]:
        raise ValueError(
            f"{', '.join(twice)} published more than once in the EIS catalogue, expected once"
        )
    return {name: source(*offered[name][0]) for name in years}


def _eu_fund_plan():
    """The EU-fund files of every programme period, from each period's own dataset."""
    plan = {}
    for period, (_, dataset) in PROGRAMS.items():
        package = ckan("package_show", id=dataset)
        files = published_files(package)
        for kind, name in EU_FUND_FILES.items():
            if name not in files:
                raise ValueError(f"{package['name']}: {name} is no longer published")
            plan[f"es_fondi_{kind}_{period}.csv"] = source(package, files[name])
    return plan


def plan_downloads():
    """{local file name: source} for every file the build needs, or ValueError."""
    offered = _offered_files()
    plan = _register_plan(offered)
    plan.update(_eis_plan(offered))
    plan.update(_eu_fund_plan())
    return plan


def download_all(target):
    plan = plan_downloads()
    target.mkdir(parents=True, exist_ok=True)
    for name, entry in plan.items():
        part = target / f"{name}.part"
        digest, size = download_file(entry["url"], HOSTS, part, MAX_BYTES)
        if not size:
            part.unlink()
            raise ValueError(f"{name} downloaded empty")
        part.replace(target / name)
        entry.update(
            sha256=digest, bytes=size, downloaded_at=datetime.now(UTC).isoformat(timespec="seconds")
        )
        log(f"Downloaded {name} ({size / 1e6:,.1f} MB)")
    (target / "sources.json").write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n")
    return plan


# --- Load ----------------------------------------------------------------------


def open_csv(path):
    """(header, row iterator, stream); the separator is whichever of ; and , splits the header more."""
    stream = path.open(encoding="utf-8-sig", newline="")
    first = stream.readline()
    separator = max(";,", key=first.count)
    header = next(csv.reader([first], delimiter=separator))
    return header, csv.reader(stream, delimiter=separator), stream


def numeric_columns(path, table):
    header, reader, stream = open_csv(path)
    with stream:
        if table == QUARTERLY_TAX:
            return header, set()
        candidates = {i for i, name in enumerate(header) if not IDENTIFIER.search(name)}
        for row in reader:
            if len(row) != len(header):
                continue
            candidates -= {
                i for i in candidates if (v := row[i].strip()) and not DECIMAL.fullmatch(v)
            }
            if not candidates:
                break
    return header, candidates


def quote(name):
    return '"' + name.replace('"', '""') + '"'


def load_csv(db, path):
    """Load one CSV into a table named after it; return (rows loaded, rows skipped)."""
    table = path.stem
    header, numeric = numeric_columns(path, table)
    columns = ", ".join(
        f"{quote(name)} {'NUMERIC' if i in numeric else 'TEXT'}" for i, name in enumerate(header)
    )
    db.execute(f"DROP TABLE IF EXISTS {quote(table)}")
    db.execute(f"CREATE TABLE {quote(table)} ({columns})")
    insert = f"INSERT INTO {quote(table)} VALUES ({','.join('?' * len(header))})"
    loaded = skipped = 0
    header, reader, stream = open_csv(path)
    with stream:
        batch = []
        for row in reader:
            if len(row) != len(header):
                skipped += 1
                continue
            batch.append(
                [
                    (v.strip() or None) if i in numeric else (v if v.strip() else None)
                    for i, v in enumerate(row)
                ]
            )
            if len(batch) == 50_000:
                db.executemany(insert, batch)
                loaded += len(batch)
                batch.clear()
        db.executemany(insert, batch)
        loaded += len(batch)
    for name in header:
        if IDENTIFIER.search(name):
            db.execute(
                f"CREATE INDEX {quote(f'{table}__{name}')} ON {quote(table)} ({quote(name)})"
            )
    db.commit()
    return loaded, skipped


def keep_quarter_history(db, previous):
    """Put quarters from ``previous`` that the new file no longer lists ahead of the new rows."""
    if previous is None or not previous.is_file():
        return 0
    db.execute("ATTACH DATABASE ? AS previous", (f"file:{previous}?mode=ro",))
    try:
        table = quote(QUARTERLY_TAX)
        if not db.execute(
            "SELECT 1 FROM previous.sqlite_master WHERE type='table' AND name=?", (QUARTERLY_TAX,)
        ).fetchone():
            return 0
        columns = [row[1] for row in db.execute(f"PRAGMA main.table_info({table})")]
        if columns != [row[1] for row in db.execute(f"PRAGMA previous.table_info({table})")]:
            raise ValueError(
                f"{QUARTERLY_TAX} columns changed; refusing to merge the previous quarters"
            )
        # A blank or reworded quarter label would drop (NOT IN with a NULL) or double-count quarters.
        for schema in ("main", "previous"):
            labels = [
                row[0]
                for row in db.execute(f"SELECT DISTINCT {quote(QUARTER)} FROM {schema}.{table}")
            ]
            if bad := [
                label for label in labels if label is None or not QUARTER_LABEL.fullmatch(label)
            ]:
                raise ValueError(
                    f"{QUARTERLY_TAX} ({schema}) has unrecognised quarters {bad[:3]}; refusing to merge"
                )
        listed = ",".join(quote(c) for c in columns)
        db.execute(f"ALTER TABLE {table} RENAME TO latest_quarter")
        db.execute(f"CREATE TABLE {table} ({', '.join(f'{quote(c)} TEXT' for c in columns)})")
        kept = db.execute(
            f"""INSERT INTO {table} SELECT {listed} FROM previous.{table}
            WHERE {quote(QUARTER)} NOT IN (SELECT DISTINCT {quote(QUARTER)} FROM latest_quarter) ORDER BY rowid"""
        ).rowcount
        db.execute(f"INSERT INTO {table} SELECT {listed} FROM latest_quarter")
        db.execute("DROP TABLE latest_quarter")
        db.execute(
            f"CREATE INDEX {quote(f'{QUARTERLY_TAX}__Registracijas_kods')} ON {table} (Registracijas_kods)"
        )
        db.commit()
        return kept
    finally:
        db.execute("DETACH DATABASE previous")


def fix_unit_flags(db, tolerance=5, jump=200):
    """Correct ``rounded_to_nearest`` on reports that sit ~1000x off their own neighbours.

    Only companies whose reports use both units are checked. Within one company and report
    type, a report's turnover in euros is compared with the nearest earlier and later
    years. The flag is switched when the published unit puts it at least ``jump`` times
    away from every neighbour and the other unit brings it within ``tolerance`` times of
    each. A report at either end of its series needs a second witness: a report of another
    type for the same year that the other unit also matches. A neighbour or witness is
    evidence only while it is not itself a candidate for switching: every report is judged
    against the published flags, so two adjacent suspects would otherwise flip each other
    (and a correct report between two wrong ones would be switched). Returns
    [(report id, old flag, new flag)].
    """
    rows = db.execute(
        """SELECT f.legal_entity_registration_number, COALESCE(f.source_type, ''), f.year, f.id,
            f.rounded_to_nearest, i.net_turnover
        FROM financial_statements f JOIN income_statements i ON i.statement_id = f.id
        WHERE f.rounded_to_nearest IN ('ONES','THOUSANDS') AND i.net_turnover > 0
          AND f.legal_entity_registration_number IN (
            SELECT legal_entity_registration_number FROM financial_statements
            WHERE rounded_to_nearest IN ('ONES','THOUSANDS')
            GROUP BY 1 HAVING COUNT(DISTINCT rounded_to_nearest) > 1)
        ORDER BY 1, 2, 3, 4"""
    ).fetchall()
    series, by_year = {}, {}
    for company, kind, year, report, flag, turnover in rows:
        entry = (int(year), report, flag, float(turnover) * UNIT[flag], float(turnover))
        series.setdefault((company, kind), []).append(entry)
        by_year.setdefault((company, int(year)), []).append((kind, entry))

    def matches(value, others):
        return all(max(value / o, o / value) <= tolerance for o in others)

    def far(value, others):
        return all(max(value / o, o / value) >= jump for o in others)

    candidates = {}  # report: (old flag, new flag, neighbour reports, witness reports or None)
    for (company, kind), entries in series.items():
        for year, report, flag, euros, raw in entries:
            other = "ONES" if flag == "THOUSANDS" else "THOUSANDS"
            alternative = raw * UNIT[other]
            neighbours = [e for e in entries if e[0] < year][-1:] + [
                e for e in entries if e[0] > year
            ][:1]
            values = [e[3] for e in neighbours]
            if not neighbours or not far(euros, values) or not matches(alternative, values):
                continue
            witnesses = None
            if len(neighbours) == 1:
                witnesses = [
                    e[1] for k, e in by_year[(company, year)]
                    if k != kind and far(euros, [e[3]]) and matches(alternative, [e[3]])
                ]  # fmt: skip
                if not witnesses:
                    continue
            candidates[report] = (flag, other, [e[1] for e in neighbours], witnesses)
    changes = [
        (report, flag, other)
        for report, (flag, other, neighbours, witnesses) in candidates.items()
        if not any(n in candidates for n in neighbours)
        and (witnesses is None or any(w not in candidates for w in witnesses))
    ]
    db.executemany(
        "UPDATE financial_statements SET rounded_to_nearest = ? WHERE id = ?",
        [(new, r) for r, _, new in changes],
    )
    db.commit()
    return changes


def build_database(directory, history=None):
    names = [f"{table}.csv" for table in REGISTER_TABLES]
    if missing := [name for name in names if not (directory / name).is_file()]:
        raise FileNotFoundError(f"Missing in {directory}: {', '.join(missing)}")
    output = directory / "SQLite/ur_data.db"
    output.parent.mkdir(parents=True, exist_ok=True)
    partial = output.with_suffix(".db.part")
    partial.unlink(missing_ok=True)
    db = sqlite3.connect(partial)
    db.execute("PRAGMA journal_mode = OFF")
    db.execute("PRAGMA synchronous = OFF")
    for name in names:
        loaded, skipped = load_csv(db, directory / name)
        log(
            f"Loaded {name}: {loaded:,} rows"
            + (f", skipped {skipped:,} malformed" if skipped else "")
        )
    log(f"Earlier VID quarters kept: {keep_quarter_history(db, history or output):,} rows")
    changes = fix_unit_flags(db)
    log(f"Unit flags corrected: {len(changes)}")
    # The VID suspension list wraps registration numbers in apostrophes; no other list does.
    db.execute(
        "UPDATE pdb_saimndarbibaaptureta_odata SET Registracijas_kods = trim(Registracijas_kods, '''')"
    )
    db.commit()
    db.close()
    partial.replace(output)
    log(f"Wrote {output}")
    return output


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "directory", nargs="?", type=Path, default=DEFAULT_DIR, help="Where the files go"
    )
    parser.add_argument(
        "--skip-download", action="store_true", help="Use the CSVs already in the directory"
    )
    parser.add_argument(
        "--history-from",
        type=Path,
        help="An earlier ur_data.db whose older VID quarters to keep (default: DIR/SQLite/ur_data.db)",
    )
    args = parser.parse_args(argv)
    directory = args.directory.resolve()
    try:
        if not args.skip_download:
            download_all(directory)
        build_database(directory, args.history_from)
    except (ValueError, OSError) as error:
        sys.exit(f"Snapshot build stopped: {error}")


if __name__ == "__main__":
    main()
