"""Read a public UR SQLite snapshot, COPY staging tables, atomically publish.

The legacy application never serves requests for this product. The SQLite file is
an immutable migration input; PostgreSQL is the only runtime database.
"""

import argparse
import csv
import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

from ..core.db import create_indexes, psycopg_url, rename_staged_indexes
from ..core.domain import clean, public_record, search_text
from ..persons.identity_store import stage_identity
from ..persons.presentation import without_personal_codes
from ..procurement.contract_history import PROCUREMENT_CONTEXT_INDEX
from ..procurement.documents import SEARCH_INDEXES as PROCUREMENT_SEARCH_INDEXES

# Only source-shaped tables. Legacy synthesized specialty tables are excluded.
# ``stockholders`` and ``stockholders_joint_owners`` are left out on purpose: after a Constitutional
# Court ruling in autumn 2026 the register no longer publishes who holds shares in joint-stock
# companies, so an old copy must not be republished either.
COMPANY_KEYS = {
    "officers": "at_legal_entity_registration_number",
    "members": "at_legal_entity_registration_number",
    "beneficial_owners": "legal_entity_registration_number",
    "register_name_history": "regcode",
    "equity_capitals": "legal_entity_registration_number",
    "area_of_activity": "legal_entity_registration_number",
    "liquidations": "legal_entity_registration_number",
    "suspensions_prohibitions": "legal_entity_registration_number",
    "securing_measures": "legal_entity_registration_number",
    "insolvency_legal_person_proceeding": "debtor_registration_number",
    "special_statuses": "legal_entity_registration_number",
    "sanctions": "legal_entity_registration_number",
    "farm_land": "legal_entity_registration_number",
    "memorandum_date": "legal_entity_registration_number",
    "religious_affiliations": "legal_entity_registration_number",
    "areas_of_activity_of_associations_foundations": "regcode",
    "political_parties": "legal_entity_registration_number",
    "arbitration_list": "legal_entity_registration_number",
    "arbitration_members": "at_legal_entity_registration_number",
    "akf_data": "legal_entity_registration_number",
    "property_investment_appraisers_list": "legal_entity_registration_number",
    "pdb_nm_komersantu_samaksato_nodoklu_kopsumas_odata": "Registracijas_kods",
    "pdb_samaksato_nodoklu_kopsummas_cet": "Registracijas_kods",
    "pdb_pvnmaksataji_odata": "Numurs",
    "pdb_saimndarbibaaptureta_odata": "Registracijas_kods",
    "reitings_uznemumi": "Registracijas_kods",
    "ppi_public_persons_institutions": "registrationNumber",
    "ppi_delegated_entities": "delegatedEntityRegistrationNumber",
}
SOURCE_URLS = {
    "register": "https://data.gov.lv/dati/dataset/uz",
    "financial_statements": "https://data.gov.lv/dati/dataset/gada-parskati",
    "officers": "https://data.gov.lv/dati/dataset/officers",
    "members": "https://data.gov.lv/dati/dataset/members",
    "beneficial_owners": "https://data.gov.lv/dati/dataset/patiesie-labuma-guveji",
}


REQUIRED_TABLES = (
    "register",
    "financial_statements",
    "income_statements",
    "balance_sheets",
    "cash_flow_statements",
)
PUBLISHED_TABLES = ("companies", "financial_reports", "source_records", "snapshots")
# Register tables counted per source_records table name (EIS/EU counts are keyed by file name).
REGISTER_RECORD_TABLES = (
    *COMPANY_KEYS,
    "members_joint_owners",
    "reorganizations",
)
# A snapshot that would empty one of these previously filled tables is refused without --allow-large-drop.
ESSENTIAL_TABLES = (
    "officers",
    "members",
    "beneficial_owners",
    "equity_capitals",
    "register_name_history",
    "area_of_activity",
    "pdb_nm_komersantu_samaksato_nodoklu_kopsumas_odata",
    "pdb_pvnmaksataji_odata",
)
STAGING = "_staging"
SCHEMA = {
    "companies": """registration_number text PRIMARY KEY, name text NOT NULL, search_name text NOT NULL,
        status text NOT NULL, address text, registered_on text, data jsonb NOT NULL""",
    "financial_reports": """company_number text NOT NULL, source_id text NOT NULL, year integer,
        metadata jsonb NOT NULL, income jsonb NOT NULL, balance jsonb NOT NULL, cash_flow jsonb NOT NULL""",
    "source_records": """company_number text NOT NULL, table_name text NOT NULL, source_id text NOT NULL,
        data jsonb NOT NULL""",
    "snapshots": """id integer PRIMARY KEY, imported_at timestamptz NOT NULL,
        observed_at timestamptz NOT NULL, source_path text NOT NULL, counts jsonb NOT NULL, sources jsonb NOT NULL""",
}
# Every read path's filter/join/sort key. (name, table, definition), see db.create_indexes.
INDEXES = (
    # Company search: trigram substring on folded names, prefix on registration numbers.
    ("companies_search_name_trgm_idx", "companies", "USING gin (search_name gin_trgm_ops)"),
    ("companies_registration_prefix_idx", "companies", "(registration_number text_pattern_ops)"),
    # Registered co-location: company address page, map address/property company lists.
    ("companies_address_code_idx", "companies", "((data->>'addressid'))"),
    ("financial_reports_company_year_idx", "financial_reports", "(company_number, year DESC)"),
    # Per-company record reads in (table, source) order and exact occurrence joins.
    (
        "source_records_company_table_idx",
        "source_records",
        "(company_number, table_name, source_id)",
    ),
    # Whole-table scans (one source table) and occurrence lookups without a company.
    ("source_records_table_source_idx", "source_records", "(table_name, source_id)"),
    # Reverse corporate ownership in the relationship graph.
    (
        "source_records_corporate_owner_idx",
        "source_records",
        "((data->>'legal_entity_registration_number')) WHERE table_name IN ('members','stockholders')",
    ),
    PROCUREMENT_CONTEXT_INDEX,
    # Procurement search: folded title/lot/ID text and the buyer/supplier numbers.
    *PROCUREMENT_SEARCH_INDEXES,
)
EIS_SOURCE_URL = "https://data.gov.lv/dati/dataset/iepirkumu-rezultatu-datu-grupa"
EU_FUNDS_SOURCE_URL = "https://data.gov.lv/dati/organization/centrala-finansu-un-ligumu-agentura"
FILE_DATE_NOTE = "Vietējās avota kopijas faila datums; tas nav oficiālais datu aktualitātes datums."


def file_date(path):
    return datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat()


def copy_companies(conn, src, counts):
    known = set()
    with conn.cursor().copy("COPY companies_staging FROM STDIN") as cp:
        for r in src.execute("SELECT * FROM register"):
            d = public_record(dict(r))
            reg = clean(d.get("regcode"))
            if not reg:
                continue
            known.add(reg)
            status = (
                "inactive" if clean(d.get("terminated")) or clean(d.get("closed")) else "active"
            )
            row = (reg, d.get("name") or reg, search_text(d.get("name")), status)
            cp.write_row((*row, clean(d.get("address")), clean(d.get("registered")), Jsonb(d)))
    counts["companies"] = len(known)
    print(f"Companies copied: {len(known):,}", flush=True)
    return known


def copy_financial_reports(conn, src, counts):
    # SQLite generates nested JSON directly, avoiding repeated per-report queries.
    columns = {
        t: [r[1] for r in src.execute(f'PRAGMA table_info("{t}")')] for t in REQUIRED_TABLES[1:]
    }

    def json_expr(alias, table):
        pairs = ",".join(f"'{col}',{alias}.\"{col}\"" for col in columns[table])
        return f"CASE WHEN {alias}.{columns[table][0]} IS NULL THEN '{{}}' ELSE json_object({pairs}) END"

    query = f"""SELECT f.legal_entity_registration_number,f.id,f.year,
        {json_expr("f", "financial_statements")}, {json_expr("i", "income_statements")},
        {json_expr("b", "balance_sheets")}, {json_expr("c", "cash_flow_statements")}
        FROM financial_statements f
        LEFT JOIN income_statements i ON i.statement_id=f.id
        LEFT JOIN balance_sheets b ON b.statement_id=f.id
        LEFT JOIN cash_flow_statements c ON c.statement_id=f.id"""
    n = 0
    with conn.cursor().copy("COPY financial_reports_staging FROM STDIN") as cp:
        for row in src.execute(query):
            cp.write_row(tuple(row[:3]) + tuple(Jsonb(json.loads(v)) for v in row[3:]))
            n += 1
            if n % 250000 == 0:
                print(f"Reports copied: {n:,}", flush=True)
    counts["financial_reports"] = n


def _company_table_number(table, record, key):
    """The company number a register row belongs to; VAT numbers drop their LV prefix."""
    reg = clean(record.get(key))
    if reg and table == "pdb_pvnmaksataji_odata" and reg.startswith("LV"):
        reg = reg[2:]
    return reg


def _write_company_table(cp, src, table, key, known):
    """Rows of one company-keyed register table; returns the number written."""
    n = 0
    for row in src.execute(f'SELECT * FROM "{table}"'):
        d = public_record(dict(row))
        reg = _company_table_number(table, d, key)
        if not reg or reg not in known:
            continue
        cp.write_row((reg, table, str(d.get("id") or d.get("proceeding_id") or n), Jsonb(d)))
        n += 1
    return n


def _write_joint_owners(cp, src, table, parent, known):
    """Joint owners of a member or stockholder share, keyed by the parent row's company."""
    n = 0
    joined = f"""SELECT j.*,p.at_legal_entity_registration_number AS company_number
        FROM {table} j JOIN {parent} p ON j.member_id=p.id"""
    for row in src.execute(joined):
        d = public_record(dict(row))
        reg = d.pop("company_number")
        if reg not in known:
            continue
        cp.write_row((reg, table, str(d.get("id") or n), Jsonb(d)))
        n += 1
    return n


def _write_reorganizations(cp, src, known):
    """A reorganisation row under both the source and the final company."""
    n = 0
    for row in src.execute("SELECT * FROM reorganizations"):
        d = public_record(dict(row))
        for key in ("source_entity_regcode", "final_entity_regcode"):
            reg = clean(d.get(key))
            if reg in known:
                cp.write_row((reg, "reorganizations", str(d["id"]), Jsonb(d)))
                n += 1
    return n


def write_register_tables(cp, src, tables, known, counts):
    for table, key in COMPANY_KEYS.items():
        if table in tables:
            counts[table] = _write_company_table(cp, src, table, key, known)
    for table, parent in (
        ("members_joint_owners", "members"),
        ("stockholders_joint_owners", "stockholders"),
    ):
        if table in tables and parent in tables:
            counts[table] = _write_joint_owners(cp, src, table, parent, known)
    if "reorganizations" in tables:
        counts["reorganizations"] = _write_reorganizations(cp, src, known)


def csv_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


def write_procurement_contracts(cp, raw, known):
    n = 0
    for row in csv_rows(raw):
        # A natural person's code is withheld whatever the number-type field says.
        d = without_personal_codes(public_record(row))
        winner = clean(row.get("Uzvaretaja_registracijas_numurs"))
        if winner not in known and "Personas kods" in (
            row.get("Uzvaretaja_registracijas_numura_veids") or ""
        ):
            d.pop("Uzvaretaja_registracijas_numurs", None)
        for key, role in (
            ("Uzvaretaja_registracijas_numurs", "Piegādātājs"),
            ("Pasutitaja_registracijas_numurs", "Pasūtītājs"),
        ):
            if key == "Uzvaretaja_registracijas_numurs" and row.get("Uzvaretaja_valsts") not in (
                "LVA",
                "LV",
                "",
            ):
                continue
            reg = clean(row.get(key))
            if reg in known:
                payload = {**d, "role": role, "source_file": raw.name}
                cp.write_row((reg, "eis_contracts", f"{raw.stem}:{n}", Jsonb(payload)))
                n += 1
    return n


def write_eu_projects(cp, raw, known):
    n = 0
    for row in csv_rows(raw):
        d = public_record(row)
        for key in ("IesniedzejaRegNo", "RegNr", "IzpilditajaRegNo"):
            reg = clean(row.get(key))
            if reg in known:
                payload = {**d, "source_file": raw.name, "relationship_field": key}
                cp.write_row((reg, "eu_projects", f"{raw.stem}:{n}", Jsonb(payload)))
                n += 1
    return n


def copy_source_records(conn, src, tables, known, raw_dir, counts):
    """Copy register rows plus public CSV supplements; return the CSV source entries."""
    extra_sources = []
    with conn.cursor().copy("COPY source_records_staging FROM STDIN") as cp:
        write_register_tables(cp, src, tables, known, counts)
        # Supplement directly from public CSVs, avoiding legacy aggregate tables.
        for raw in sorted(raw_dir.glob("eis_e_iepirkumi_rezultati_*.csv")):
            counts[raw.name] = write_procurement_contracts(cp, raw, known)
            extra_sources.append(
                {
                    "name": "eis_contracts",
                    "url": EIS_SOURCE_URL,
                    "observed_at": file_date(raw),
                    "description": raw.name + " · līguma dokumenta summa nav faktiskais maksājums.",
                }
            )
        for raw in sorted(raw_dir.glob("es_fondi_*.csv")):
            counts[raw.name] = write_eu_projects(cp, raw, known)
            if counts[raw.name]:
                extra_sources.append(
                    {
                        "name": "eu_projects",
                        "url": EU_FUNDS_SOURCE_URL,
                        "observed_at": file_date(raw),
                        "description": raw.name
                        + " · piešķirtais finansējums nav faktiskais maksājums.",
                    }
                )
    return extra_sources


def register_sources(path, tables, observed):
    # sources.json is written by atlas.companies.build_ur_snapshot next to the downloaded CSVs.
    urls = dict(SOURCE_URLS)
    manifest = path.parent.parent / "sources.json"
    if manifest.is_file():
        urls.update(
            {
                name.removesuffix(".csv"): entry["url"]
                for name, entry in json.loads(manifest.read_text()).items()
            }
        )
    sources = []
    for table in [*REQUIRED_TABLES, *COMPANY_KEYS]:
        if table not in tables:
            continue
        raw = path.parent.parent / f"{table}.csv"
        sources.append(
            {
                "name": table,
                "url": urls.get(table, "https://data.gov.lv"),
                "observed_at": file_date(raw) if raw.exists() else observed,
                "description": FILE_DATE_NOTE,
            }
        )
    return sources


def verify_counts(conn, src, counts, allow_large_drop):
    if counts["companies"] < 1 or counts["financial_reports"] < 1:
        raise ValueError("Empty import cannot be published")
    expected_reports = src.execute("SELECT count(*) FROM financial_statements").fetchone()[0]
    if counts["financial_reports"] != expected_reports:
        raise ValueError("Statement join cardinality changed; refusing ambiguous publication")
    if allow_large_drop or not conn.execute("SELECT to_regclass('public.snapshots')").fetchone()[0]:
        return
    previous = conn.execute("SELECT counts FROM snapshots WHERE id=1").fetchone()[0]
    for key in ("companies", "financial_reports"):
        if counts[key] < previous[key] * 0.9:
            raise ValueError(
                f"{key} dropped by more than 10%; verify source and explicitly use --allow-large-drop"
            )
    for table in ESSENTIAL_TABLES:
        if previous.get(table) and not counts.get(table):
            raise ValueError(
                f"{table} would be published empty (previously {previous[table]:,} rows); "
                "verify source and explicitly use --allow-large-drop"
            )


def recount_staged_records(conn, counts):
    """Count register rows as published: rights requests remove rows after they were copied."""
    staged = dict(
        conn.execute("SELECT table_name,count(*) FROM source_records_staging GROUP BY 1").fetchall()
    )
    for table in REGISTER_RECORD_TABLES:
        if table in counts:
            counts[table] = staged.get(table, 0)


def import_snapshot(source_path, allow_large_drop=False):
    path = Path(source_path).resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    src = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    src.row_factory = sqlite3.Row
    tables = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if missing := set(REQUIRED_TABLES) - tables:
        raise ValueError(f"Missing source tables: {missing}")
    observed = file_date(path)
    counts = {}
    with psycopg.connect(psycopg_url()) as conn:
        # Session advisory lock serializes imports; staged publication is transactional.
        conn.execute("SELECT pg_advisory_lock(621913)")
        conn.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
        for name, columns in SCHEMA.items():
            conn.execute(f"DROP TABLE IF EXISTS {name}{STAGING}")
            conn.execute(f"CREATE TABLE {name}{STAGING} ({columns})")
        known = copy_companies(conn, src, counts)
        copy_financial_reports(conn, src, counts)
        extra_sources = copy_source_records(conn, src, tables, known, path.parent.parent, counts)
        sources = register_sources(path, tables, observed) + extra_sources
        print("Building indexes…", flush=True)
        create_indexes(conn, INDEXES, STAGING)
        verify_counts(conn, src, counts, allow_large_drop)
        print("Resolving private person evidence…", flush=True)
        stage_identity(conn, src, "source_records_staging")
        recount_staged_records(conn, counts)
        conn.execute(
            "INSERT INTO snapshots_staging VALUES (1,now(),%s,%s,%s,%s)",
            (observed, str(path), Jsonb(counts), Jsonb(sources)),
        )
        for name in PUBLISHED_TABLES:
            conn.execute(f"DROP TABLE IF EXISTS {name}")
            conn.execute(f"ALTER TABLE {name}{STAGING} RENAME TO {name}")
        rename_staged_indexes(conn, INDEXES, STAGING)
        for name in PUBLISHED_TABLES:
            conn.execute(f"ANALYZE {name}")
        from .discovery import rebuild

        rebuild(conn)
        conn.commit()
    src.close()
    print(json.dumps(counts, indent=2), flush=True)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="Read-only input ur_data.db path")
    parser.add_argument(
        "--allow-large-drop",
        action="store_true",
        help="Allow a verified snapshot with a >10%% company/report count reduction",
    )
    args = parser.parse_args()
    import_snapshot(args.source, args.allow_large_drop)


if __name__ == "__main__":
    main()
