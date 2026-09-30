"""Read a public UR SQLite snapshot, COPY staging tables, atomically publish.

The legacy application never serves requests for this product. The SQLite file is
an immutable migration input; PostgreSQL is the only runtime database.
"""
import argparse
import csv
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
import psycopg
from psycopg.types.json import Jsonb
from .db import psycopg_url
from .domain import public_record, search_text, clean
from .person_lookup import PERSON_NAME_SQL, PERSON_PREDICATE
from .identity_store import stage_identity

# Only source-shaped tables. Legacy synthesized specialty tables are excluded.
COMPANY_KEYS = {
    "officers": "at_legal_entity_registration_number", "members": "at_legal_entity_registration_number",
    "stockholders": "at_legal_entity_registration_number", "beneficial_owners": "legal_entity_registration_number",
    "register_name_history": "regcode", "equity_capitals": "legal_entity_registration_number",
    "area_of_activity": "legal_entity_registration_number", "liquidations": "legal_entity_registration_number",
    "suspensions_prohibitions": "legal_entity_registration_number", "securing_measures": "legal_entity_registration_number",
    "insolvency_legal_person_proceeding": "debtor_registration_number", "special_statuses": "legal_entity_registration_number",
    "sanctions": "legal_entity_registration_number", "farm_land": "legal_entity_registration_number",
    "memorandum_date": "legal_entity_registration_number", "religious_affiliations": "legal_entity_registration_number",
    "areas_of_activity_of_associations_foundations": "regcode", "political_parties": "legal_entity_registration_number",
    "arbitration_list": "legal_entity_registration_number", "arbitration_members": "at_legal_entity_registration_number",
    "akf_data": "legal_entity_registration_number", "property_investment_appraisers_list": "legal_entity_registration_number",
    "pdb_nm_komersantu_samaksato_nodoklu_kopsumas_odata": "Registracijas_kods",
    "pdb_samaksato_nodoklu_kopsummas_cet": "Registracijas_kods", "pdb_pvnmaksataji_odata": "Numurs",
    "pdb_saimndarbibaaptureta_odata": "Registracijas_kods", "reitings_uznemumi": "Registracijas_kods",
    "deminimis": "person_reg_nr", "ppi_public_persons_institutions": "registrationNumber",
    "ppi_delegated_entities": "delegatedEntityRegistrationNumber",
}
SOURCE_URLS = {
    "register": "https://data.gov.lv/dati/dataset/uznemumu-registrs",
    "financial_statements": "https://data.gov.lv/dati/dataset/gada-parskati",
    "officers": "https://data.gov.lv/dati/dataset/officers",
    "members": "https://data.gov.lv/dati/dataset/members",
    "stockholders": "https://data.gov.lv/dati/dataset/8a66567b-3583-4aa0-841b-eb13f025cd78",
    "beneficial_owners": "https://data.gov.lv/dati/dataset/patiesie-labuma-guveji",
}

def import_snapshot(source_path, allow_large_drop=False):
    path = Path(source_path).resolve()
    if not path.is_file(): raise FileNotFoundError(path)
    src = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    src.row_factory = sqlite3.Row
    tables = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    required = {"register", "financial_statements", "income_statements", "balance_sheets", "cash_flow_statements"}
    if not required <= tables: raise ValueError(f"Missing source tables: {required - tables}")
    observed = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
    counts = {}
    with psycopg.connect(psycopg_url()) as conn:
        # Session advisory lock serializes imports; staged publication is transactional.
        conn.execute("SELECT pg_advisory_lock(621913)")
        conn.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
        for name in ("companies", "financial_reports", "source_records", "snapshots"):
            conn.execute(f"DROP TABLE IF EXISTS {name}_staging")
        conn.execute("CREATE TABLE companies_staging (registration_number text PRIMARY KEY,name text NOT NULL, search_name text NOT NULL,status text NOT NULL,address text,registered_on text,data jsonb NOT NULL)")
        conn.execute("CREATE TABLE financial_reports_staging (company_number text NOT NULL,source_id text NOT NULL,year integer,metadata jsonb NOT NULL,income jsonb NOT NULL,balance jsonb NOT NULL,cash_flow jsonb NOT NULL)")
        conn.execute("CREATE TABLE source_records_staging (company_number text NOT NULL,table_name text NOT NULL,source_id text NOT NULL,data jsonb NOT NULL)")
        conn.execute("CREATE TABLE snapshots_staging (id integer PRIMARY KEY, imported_at timestamptz NOT NULL, observed_at timestamptz NOT NULL, source_path text NOT NULL, counts jsonb NOT NULL, sources jsonb NOT NULL)")
        known_companies=set()
        with conn.cursor().copy("COPY companies_staging FROM STDIN") as cp:
            n = 0
            for r in src.execute("SELECT * FROM register"):
                d = public_record(dict(r)); reg = clean(d.get("regcode"))
                if not reg: continue
                known_companies.add(reg)
                status = "inactive" if clean(d.get("terminated")) or clean(d.get("closed")) else "active"
                cp.write_row((reg,d.get("name") or reg,search_text(d.get("name")),status,clean(d.get("address")),clean(d.get("registered")),Jsonb(d)))
                n += 1
            counts["companies"] = n
        print(f"Companies copied: {n:,}", flush=True)
        # SQLite generates nested JSON directly, avoiding repeated per-report queries.
        columns = {t: [r[1] for r in src.execute(f'PRAGMA table_info("{t}")')] for t in required - {"register"}}
        def json_expr(alias, table):
            pairs = ','.join(f"'{col}',{alias}.\"{col}\"" for col in columns[table])
            return f"CASE WHEN {alias}.{columns[table][0]} IS NULL THEN '{{}}' ELSE json_object({pairs}) END"
        query = f'''SELECT f.legal_entity_registration_number,f.id,f.year,
            {json_expr('f','financial_statements')}, {json_expr('i','income_statements')},
            {json_expr('b','balance_sheets')}, {json_expr('c','cash_flow_statements')}
            FROM financial_statements f
            LEFT JOIN income_statements i ON i.statement_id=f.id
            LEFT JOIN balance_sheets b ON b.statement_id=f.id
            LEFT JOIN cash_flow_statements c ON c.statement_id=f.id'''
        with conn.cursor().copy("COPY financial_reports_staging FROM STDIN") as cp:
            n=0
            for row in src.execute(query):
                cp.write_row(tuple(row[:3]) + tuple(Jsonb(json.loads(v)) for v in row[3:]))
                n+=1
                if n % 250000 == 0: print(f"Reports copied: {n:,}",flush=True)
            counts["financial_reports"] = n
        extra_sources=[]
        with conn.cursor().copy("COPY source_records_staging FROM STDIN") as cp:
            for table,key in COMPANY_KEYS.items():
                if table not in tables: continue
                n=0
                for row in src.execute(f'SELECT * FROM "{table}"'):
                    d=public_record(dict(row)); reg=clean(d.get(key))
                    if not reg: continue
                    if table == "pdb_pvnmaksataji_odata" and reg.startswith("LV"): reg=reg[2:]
                    if reg not in known_companies: continue
                    cp.write_row((reg,table,str(d.get("id") or d.get("proceeding_id") or n),Jsonb(d))); n+=1
                counts[table]=n
            for table,parent in (("members_joint_owners","members"),("stockholders_joint_owners","stockholders")):
                if table not in tables or parent not in tables: continue
                n=0
                for row in src.execute(f'SELECT j.*,p.at_legal_entity_registration_number AS company_number FROM {table} j JOIN {parent} p ON j.member_id=p.id'):
                    d=public_record(dict(row)); reg=d.pop("company_number")
                    if reg not in known_companies: continue
                    cp.write_row((reg,table,str(d.get("id") or n),Jsonb(d)));n+=1
                counts[table]=n
            if "reorganizations" in tables:
                n=0
                for row in src.execute('SELECT * FROM reorganizations'):
                    d=public_record(dict(row))
                    for key in ("source_entity_regcode","final_entity_regcode"):
                        reg=clean(d.get(key))
                        if reg in known_companies: cp.write_row((reg,"reorganizations",str(d["id"]),Jsonb(d)));n+=1
                counts["reorganizations"]=n
            # Supplement directly from public CSVs, avoiding legacy aggregate tables.
            raw_dir=path.parent.parent
            for raw in sorted(raw_dir.glob("eis_e_iepirkumi_rezultati_*.csv")):
                n=0
                with raw.open(encoding="utf-8-sig",newline="") as stream:
                    for row in csv.DictReader(stream):
                        d=public_record(row)
                        winner=clean(row.get("Uzvaretaja_registracijas_numurs"))
                        if winner not in known_companies and "Personas kods" in (row.get("Uzvaretaja_registracijas_numura_veids") or ""):
                            d.pop("Uzvaretaja_registracijas_numurs",None)
                        for key,role in (("Uzvaretaja_registracijas_numurs","Piegādātājs"),("Pasutitaja_registracijas_numurs","Pasūtītājs")):
                            reg=clean(row.get(key))
                            if key=="Uzvaretaja_registracijas_numurs" and row.get("Uzvaretaja_valsts") not in ("LVA","LV",""):
                                continue
                            if reg in known_companies:
                                payload={**d,"role":role,"source_file":raw.name}
                                cp.write_row((reg,"eis_contracts",f"{raw.stem}:{n}",Jsonb(payload)));n+=1
                counts[raw.name]=n
                extra_sources.append({"name":"eis_contracts","url":"https://data.gov.lv/dati/dataset/iepirkumu-rezultatu-datu-grupa","observed_at":datetime.fromtimestamp(raw.stat().st_mtime,timezone.utc).isoformat(),"description":raw.name+" · līguma dokumenta summa nav faktiskais maksājums."})
            for raw in sorted(raw_dir.glob("es_fondi_*.csv")):
                n=0
                with raw.open(encoding="utf-8-sig",newline="") as stream:
                    for row in csv.DictReader(stream):
                        d=public_record(row)
                        for key in ("IesniedzejaRegNo","RegNr","IzpilditajaRegNo"):
                            reg=clean(row.get(key))
                            if reg in known_companies:
                                cp.write_row((reg,"eu_projects",f"{raw.stem}:{n}",Jsonb({**d,"source_file":raw.name,"relationship_field":key})));n+=1
                counts[raw.name]=n
                if n: extra_sources.append({"name":"eu_projects","url":"https://data.gov.lv/dati/organization/centrala-finansu-un-ligumu-agentura","observed_at":datetime.fromtimestamp(raw.stat().st_mtime,timezone.utc).isoformat(),"description":raw.name+" · piešķirtais finansējums nav faktiskais maksājums."})
        # Read URLs only from public build configuration; never load local config/secrets.
        urls=dict(SOURCE_URLS)
        public_config=path.parent.parent.parent / "registrs/build/config.php"
        if public_config.is_file():
            import re
            for url, filename in re.findall(r'(https://[^"\s]+/download/([^/"#]+)\.csv)(?:#[^"]*)?"',public_config.read_text()):
                urls[filename]=url
        sources=[]
        for table in ["register","financial_statements","income_statements","balance_sheets","cash_flow_statements",*COMPANY_KEYS]:
            if table not in tables: continue
            raw=path.parent.parent / f"{table}.csv"
            at=datetime.fromtimestamp(raw.stat().st_mtime,timezone.utc).isoformat() if raw.exists() else observed
            sources.append({"name":table,"url":urls.get(table,"https://data.gov.lv"),"observed_at":at,"description":"Vietējās avota kopijas faila datums; tas nav oficiālais datu aktualitātes datums."})
        sources.extend(extra_sources)
        conn.execute("INSERT INTO snapshots_staging VALUES (1,now(),%s,%s,%s,%s)",(observed,str(path),Jsonb(counts),Jsonb(sources)))
        print("Building indexes…",flush=True)
        conn.execute("CREATE INDEX ON companies_staging USING gin (search_name gin_trgm_ops)")
        conn.execute("CREATE INDEX ON companies_staging (registration_number text_pattern_ops)")
        conn.execute("CREATE INDEX ON financial_reports_staging (company_number,year DESC)")
        conn.execute("CREATE INDEX ON source_records_staging (company_number,table_name)")
        conn.execute("CREATE INDEX ON source_records_staging (table_name,source_id)")
        conn.execute(f"CREATE INDEX ON source_records_staging (({PERSON_NAME_SQL})) WHERE {PERSON_PREDICATE}")
        conn.execute("CREATE INDEX ON source_records_staging ((data->>'legal_entity_registration_number')) WHERE table_name IN ('members','stockholders')")
        if counts["companies"] < 1 or counts["financial_reports"] < 1: raise ValueError("Empty import cannot be published")
        expected_reports=src.execute("SELECT count(*) FROM financial_statements").fetchone()[0]
        if counts["financial_reports"] != expected_reports:
            raise ValueError("Statement join cardinality changed; refusing ambiguous publication")
        if conn.execute("SELECT to_regclass('public.snapshots')").fetchone()[0]:
            previous=conn.execute("SELECT counts FROM snapshots WHERE id=1").fetchone()[0]
            if not allow_large_drop:
                for key in ("companies","financial_reports"):
                    if counts[key] < previous[key]*0.9:
                        raise ValueError(f"{key} dropped by more than 10%; verify source and explicitly use --allow-large-drop")
        print("Resolving private person evidence…", flush=True)
        stage_identity(conn, src, "source_records_staging")
        for name in ("companies", "financial_reports", "source_records", "snapshots"):
            conn.execute(f"DROP TABLE IF EXISTS {name}")
            conn.execute(f"ALTER TABLE {name}_staging RENAME TO {name}")
            conn.execute(f"ANALYZE {name}")
        from .discovery import rebuild
        rebuild(conn)
        conn.commit()
    src.close()
    print(json.dumps(counts,indent=2),flush=True)
    return counts

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",help="Read-only input ur_data.db path")
    parser.add_argument("--allow-large-drop",action="store_true",help="Allow a verified snapshot with a >10% company/report count reduction")
    args=parser.parse_args()
    import_snapshot(args.source,args.allow_large_drop)

if __name__ == "__main__": main()
