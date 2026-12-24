"""CFLA project-level funding, payments and contracts, joined by explicit source IDs."""

import argparse
import csv
import hashlib
import json
import re
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

import psycopg
from fastapi import HTTPException
from psycopg.types.json import Jsonb
from sqlalchemy import text

from ..core.db import engine, psycopg_url
from ..core.domain import clean, contains_pattern, public_name_sql, search_text

PROGRAMS = {
    "1420": ("2014–2020", "4ce3df9e-b3c4-4373-af8c-afb1dc6a9a61"),
    "2127": ("2021–2027", "bfa55ed7-f58c-48c4-bf8e-cb7ff4f12b05"),
    "af": ("Atveseļošanas fonds", "588f2204-ad9a-4576-bdf0-23cf5ca0bed0"),
}

# Official CFLA child resources, verified in the CC0 catalogue on 2026-09-30.
# The payment feed identifies projects, not individual payees.
EVIDENCE_RESOURCES = {
    "1420": {
        "payments": "8ce38e54-41ee-4532-972d-ddb5df190323",
        "contracts": "3eb18493-11bf-495c-b609-40fea4a27244",
    },
    "2127": {
        "payments": "b4a9c3e9-4202-417f-b825-a2824e9f471b",
        "contracts": "ce976d97-e701-42a0-8cb5-b2569c640186",
    },
    "af": {
        "payments": "69b685a4-9b44-4664-b1ba-0ffed7addfbd",
        "contracts": "9fd9a783-325f-46e0-b699-26eea3f85fe4",
    },
}


def evidence_source(program, kind):
    base = f"https://data.gov.lv/dati/dataset/{PROGRAMS[program][1]}"
    resource = EVIDENCE_RESOURCES.get(program, {}).get(kind)
    return f"{base}/resource/{resource}" if resource else base


def amount(value):
    if value is None or not str(value).strip():
        return None
    try:
        n = Decimal(str(value).replace("\u00a0", "").replace(" ", "").replace(",", "."))
        if not n.is_finite():
            raise ValueError("Nonfinite amount")
        return n
    except InvalidOperation as exc:
        raise ValueError("Invalid source amount") from exc


def public_amount(value):
    n = amount(value)
    return float(n) if n is not None else None


def source_date(value):
    s = clean(value)
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d.%m.%Y."):
        try:
            return datetime.strptime(s[:10] if fmt == "%Y-%m-%d" else s, fmt).date().isoformat()
        except ValueError:
            pass
    raise ValueError("Invalid source date")


# Latvian legal-entity registration / taxpayer numbers. Personal codes (which
# start with 0–3) are never retained as source entities.
ORGANISATION_ID = re.compile(r"[4-9][0-9]{10}")
NATURAL_PERSON_TYPES = {"Fiziska persona"}


def first(row, *keys):
    return next((row[k] for k in keys if clean(row.get(k)) is not None), None)


def project_key(program, number):
    return hashlib.sha256(f"{program}:{number}".encode()).hexdigest()[:24]


def project_record(program, row, observed):
    number = clean(row.get("ProjektaNumurs"))
    title = clean(row.get("ProjektaNosaukums"))
    if not number or not title:
        raise ValueError("Project lacks its source identity or title")
    source_updated = source_date(row.get("PedejasDatuAtjauninasanasDatums"))
    observed_day = datetime.fromisoformat(observed).date().isoformat()
    latest_possible = min(observed_day, datetime.now(UTC).date().isoformat())
    updated = source_updated if source_updated and source_updated <= latest_possible else None
    return {
        "id": project_key(program, number),
        "number": number,
        "name": title,
        "program": program,
        "program_label": PROGRAMS[program][0],
        "status": clean(row.get("ProjektaStatuss")),
        "start": source_date(first(row, "ProjektaIeviesanasSakumaDatums", "SakumaDatums")),
        "end": source_date(first(row, "ProjektaIeviesanasBeiguDatums", "BeiguDatums")),
        "agreement_signed_on": source_date(row.get("LigumaNoslegsanasDatums")),
        "updated_at": updated,
        "source_updated_at": source_updated,
        "total_cost": public_amount(first(row, "ProjektaKopejasIzmaksas", "KopejaisFinansejums")),
        "eu_funding": public_amount(
            first(row, "ProjektamPieskirtaisESFonduLidzfinansejums", "EsFonduLidzfinansejums")
        ),
        "currency": "EUR",
        "fund": clean(first(row, "Fonds", "EsFonds")),
        "description": clean(
            first(
                row,
                "KopsavilkumsKasPublicejamsEiropasSavienibasfondutimeklavietne",
                "ProjektaMerkis",
                "Kopsavilkums",
            )
        ),
        "source_url": f"https://data.gov.lv/dati/dataset/{PROGRAMS[program][1]}",
        "snapshot_at": observed,
    }


def read_rows(path, required):
    if not path.is_file():
        raise ValueError(f"Missing required file: {path.name}")
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not required.issubset(reader.fieldnames or []):
            raise ValueError(f"Changed schema: {path.name}")
        rows = list(reader)
    if not rows:
        raise ValueError(f"Empty file: {path.name}")
    return rows


class _Snapshot:
    """Rows of every program, accumulated before one atomic publication."""

    def __init__(self, companies):
        self.companies = companies
        self.projects, self.participants, self.payments, self.contracts = {}, set(), [], []
        # Organisations the publisher identifies by an exact registration number
        # that our company-register copy lacks (mostly public institutions).
        self.unlinked = set()

    def company(self, reg):
        return (
            {"registration_number": reg, "name": self.companies[reg]}
            if reg in self.companies
            else None
        )

    def source_entity(self, reg, name):
        """The publisher's exact identifier and name; never matched to a company by name."""
        if not reg or reg in self.companies or not ORGANISATION_ID.fullmatch(reg):
            return None
        return {"identifier": reg, "name": clean(name)}

    def add_unlinked(self, key, entity, role):
        if entity:
            self.unlinked.add((key, entity["identifier"], role, entity["name"]))

    def add_program(self, folder, program):
        paths = {
            kind: folder / f"es_fondi_{kind}_{program}.csv"
            for kind in ("saraksts", "partneri", "maksajumi", "ligumi")
        }
        observed = datetime.fromtimestamp(
            min(p.stat().st_mtime for p in paths.values()), UTC
        ).isoformat()
        by_number = self._add_projects(program, paths["saraksts"], observed)
        for row in read_rows(paths["partneri"], {"ProjektaNumurs", "RegNr"}):
            key = by_number.get(clean(row.get("ProjektaNumurs")))
            reg = clean(row.get("RegNr"))
            if key and reg in self.companies:
                self.participants.add((key, reg, "partner"))
            elif key:
                self.add_unlinked(key, self.source_entity(reg, row.get("Nosaukums")), "partner")
        self._add_payments(paths["maksajumi"], by_number)
        self._add_contracts(paths["ligumi"], by_number)

    def _add_projects(self, program, path, observed):
        by_number = {}
        for row in read_rows(path, {"ProjektaNumurs", "ProjektaNosaukums", "IesniedzejaRegNo"}):
            p = project_record(program, row, observed)
            key = p["id"]
            if key in self.projects:
                raise ValueError("Duplicate project ID; source needs review")
            reg = clean(row.get("IesniedzejaRegNo"))
            source = None
            if clean(row.get("ProjektaIesniedzejaTips")) not in NATURAL_PERSON_TYPES:
                source = self.source_entity(reg, row.get("IesniedzejaNosaukums"))
            p.update(
                recipient=self.company(reg),
                recipient_source=source,
                payment_count=0,
                payments_total=None,
                last_payment_at=None,
                # Contract rows identical in every published field are kept once; this counts the rest.
                contract_rows_collapsed=0,
            )
            self.projects[key] = p
            by_number[p["number"]] = key
            if reg in self.companies:
                self.participants.add((key, reg, "recipient"))
            self.add_unlinked(key, source, "recipient")
        return by_number

    def _add_payments(self, path, by_number):
        sums, valid = {}, {}
        for index, row in enumerate(read_rows(path, {"ProjektaNumurs", "Datums", "Summa"})):
            key = by_number.get(clean(row.get("ProjektaNumurs")))
            if not key:
                raise ValueError("Payment refers to a missing project")
            value = amount(row["Summa"])
            at = source_date(row["Datums"])
            self.payments.append((key, index, at, value))
            p = self.projects[key]
            p["payment_count"] += 1
            valid[key] = valid.get(key, True) and value is not None
            if value is not None:
                sums[key] = sums.get(key, Decimal(0)) + value
            if at and (not p["last_payment_at"] or at > p["last_payment_at"]):
                p["last_payment_at"] = at
        for key, value in sums.items():
            if valid[key]:
                self.projects[key]["payments_total"] = float(value)

    def _add_contracts(self, path, by_number):
        seen = set()
        for row in read_rows(
            path, {"ProjektaNumurs", "IzpilditajaRegNo", "IepirkumaProcedurasIdentifikacijasNr"}
        ):
            key = by_number.get(clean(row.get("ProjektaNumurs")))
            if not key:
                raise ValueError("Contract refers to a missing project")
            reg = clean(row.get("IzpilditajaRegNo"))
            signature = hashlib.sha256(
                json.dumps(row, sort_keys=True, ensure_ascii=False).encode()
            ).hexdigest()
            if signature in seen:
                self.projects[key]["contract_rows_collapsed"] += 1
                continue
            seen.add(signature)
            contract = {
                "reference": clean(row.get("IepirkumaProcedurasIdentifikacijasNr")),
                "procedure": clean(row.get("IepirkumaProcedurasVeids")),
                "date": source_date(row.get("LemumaPublicesanasDatums")),
                "amount": public_amount(
                    first(row, "SummaBezPvn", "UzProjektuAttiecinamaSummaBezPvn")
                ),
                "amount_scope": "contract" if "SummaBezPvn" in row else "project_share",
                "contractor": self.company(reg),
                "contractor_source": self.source_entity(reg, row.get("IzpilditajaNosaukums")),
            }
            self.contracts.append((key, signature, Jsonb(contract)))
            if reg in self.companies:
                self.participants.add((key, reg, "contractor"))
            self.add_unlinked(key, contract["contractor_source"], "contractor")


TABLES = {
    "funding_projects": "id text PRIMARY KEY, program text, search_text text, data jsonb NOT NULL",
    "funding_participants": """project_id text, company_number text, role text,
        PRIMARY KEY(project_id,company_number,role)""",
    "funding_payments": "project_id text, row_id integer, paid_on date, amount numeric, PRIMARY KEY(project_id,row_id)",
    "funding_contracts": "project_id text, source_id text, data jsonb, PRIMARY KEY(project_id,source_id)",
    # One row per exact (identifier, role, published name); never joined to companies by name.
    "funding_unlinked_participants": "project_id text NOT NULL, identifier text NOT NULL, role text NOT NULL, name text",
}
INDEXES = (
    "funding_projects_next USING gin(search_text gin_trgm_ops)",
    # Company filter (project ids of one company) and company-name search joins.
    "funding_participants_next(company_number,project_id)",
    # Default listing order: newest source update first.
    "funding_projects_next(((data->>'updated_at')) DESC NULLS LAST, id)",
    "funding_unlinked_participants_next(project_id)",
    # Exact-identifier project filter for organisations absent from the company copy.
    "funding_unlinked_participants_next(identifier,project_id)",
)


def _unlinked_order(row):
    return row[0], row[1], row[2], row[3] or ""


def _read_snapshot(conn, folder):
    """Every programme's projects and roles, linked to companies by exact registration number."""
    companies = dict(
        conn.execute(f"SELECT registration_number,{public_name_sql()} FROM companies").fetchall()
    )
    snapshot = _Snapshot(companies)
    for program in PROGRAMS:
        snapshot.add_program(folder, program)
    return snapshot


def _create_next_tables(conn):
    for name, columns in TABLES.items():
        conn.execute(f"DROP TABLE IF EXISTS {name}_next")
        conn.execute(f"CREATE TABLE {name}_next({columns})")


def _unlinked_names(unlinked):
    """Project key -> published names of its unlinked organisations (first-seen order, no repeats)."""
    names = {}
    for key, _identifier, _role, name in unlinked:
        if name:
            names.setdefault(key, {})[name] = None
    return names


def _copy_projects(conn, projects, related, unlinked_names):
    with conn.cursor().copy("COPY funding_projects_next FROM STDIN") as cp:
        for key, p in projects.items():
            if key not in related:
                continue
            recipient = (p["recipient"] or {}).get("name", "")
            names = " ".join(unlinked_names.get(key, ()))
            terms = search_text(" ".join((p["name"], p["number"], recipient, names)))
            cp.write_row((key, p["program"], terms, Jsonb(p)))


def _copy_related(conn, name, rows, related):
    """Rows of one table whose project (first column) is published."""
    with conn.cursor().copy(f"COPY {name}_next FROM STDIN") as cp:
        for row in rows:
            if row[0] in related:
                cp.write_row(row)


def _checked_project_count(conn):
    """Projects in the new table; refuses an empty table or a drop of more than 10%."""
    old = conn.execute("SELECT to_regclass('funding_projects')").fetchone()[0]
    count = conn.execute("SELECT count(*) FROM funding_projects_next").fetchone()[0]
    if not count or (
        old and count < conn.execute("SELECT count(*) FROM funding_projects").fetchone()[0] * 0.9
    ):
        raise ValueError("Unexpected project coverage drop")
    return count


def _swap_tables(conn):
    for name in TABLES:
        conn.execute(f"DROP TABLE IF EXISTS {name}")
        conn.execute(f"ALTER TABLE {name}_next RENAME TO {name}")
        conn.execute(f"ANALYZE {name}")


def import_funding(folder):
    folder = Path(folder)
    with psycopg.connect(psycopg_url()) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(621913)")
        snapshot = _read_snapshot(conn, folder)
        _create_next_tables(conn)
        # Publish projects with at least one participant identified by an exact source
        # registration number: a company in our copy or an unlinked organisation.
        unlinked = sorted(snapshot.unlinked, key=_unlinked_order)
        related = {r[0] for r in snapshot.participants} | {r[0] for r in unlinked}
        _copy_projects(conn, snapshot.projects, related, _unlinked_names(unlinked))
        for name, rows in [
            ("funding_participants", sorted(snapshot.participants)),
            ("funding_payments", snapshot.payments),
            ("funding_contracts", snapshot.contracts),
            ("funding_unlinked_participants", unlinked),
        ]:
            _copy_related(conn, name, rows, related)
        for definition in INDEXES:
            conn.execute(f"CREATE INDEX ON {definition}")
        count = _checked_project_count(conn)
        _swap_tables(conn)
    return {
        "projects": count,
        "company_roles": len(snapshot.participants),
        "unlinked_roles": len(unlinked),
        "payments": len(snapshot.payments),
        "contracts": len(snapshot.contracts),
    }


def ready(c):
    if not c.execute(text("SELECT to_regclass('funding_projects')")).scalar():
        raise HTTPException(503, "Finansējuma dati īslaicīgi nav pieejami.")


def unlinked_ready(c):
    """Unlinked source organisations exist only after an import that retains them."""
    return bool(c.execute(text("SELECT to_regclass('funding_unlinked_participants')")).scalar())


# The largest CFLA project lists 171 such organisations; the total is always returned.
UNLINKED_LIMIT = 250
ROLE_ORDER = "CASE role WHEN 'recipient' THEN 0 WHEN 'partner' THEN 1 ELSE 2 END"


def unlinked_participants(c, reference):
    """Exact identifier/name pairs as published, with their roles in this project."""
    params = {"id": reference, "limit": UNLINKED_LIMIT}
    rows = c.execute(
        text(f"""SELECT identifier, name, array_agg(role ORDER BY {ROLE_ORDER}) AS roles
            FROM funding_unlinked_participants WHERE project_id=:id
            GROUP BY identifier, name
            ORDER BY min({ROLE_ORDER}), name NULLS LAST, identifier LIMIT :limit"""),
        params,
    ).mappings()
    total = c.execute(
        text("""SELECT count(*) FROM (SELECT DISTINCT identifier, name
            FROM funding_unlinked_participants WHERE project_id=:id) u"""),
        params,
    ).scalar_one()
    return [dict(r) for r in rows], total


def matched_source_entity(c, identifier):
    names = (
        c.execute(
            text("""SELECT name FROM funding_unlinked_participants WHERE identifier=:identifier
            GROUP BY name ORDER BY count(*) DESC, name NULLS LAST LIMIT 20"""),
            {"identifier": identifier},
        )
        .scalars()
        .all()
    )
    if not names:
        return None
    published = [n for n in names if n]
    return {
        "identifier": identifier,
        "name": published[0] if published else None,
        "names": published,
    }


def search(q="", program="", company="", role="", limit=20, offset=0):
    if not company and re.fullmatch(r"[0-9]{11}", q.strip()):
        company = q.strip()
        q = ""
    clauses = []
    params = {"limit": limit, "offset": offset}
    if q.strip():
        # Uncorrelated IN (not EXISTS under OR): matching companies are found once
        # through their trigram index instead of once per project row.
        clauses.append("""(p.search_text LIKE :q ESCAPE '\\' OR p.id IN (
            SELECT fp.project_id FROM funding_participants fp
            JOIN companies c ON c.registration_number=fp.company_number
            WHERE c.search_name LIKE :q ESCAPE '\\' OR c.registration_number=:reg))""")
        params.update(q=contains_pattern(q.strip()), reg=q.strip())
    if program:
        clauses.append("p.program=:program")
        params["program"] = program
    params.update(company=company, role=role)
    with engine().connect() as c:
        ready(c)
        unlinked_available = unlinked_ready(c)
        has_unlinked = bool(company) and unlinked_available
        if company:
            role_filter = " AND role=:role" if role else ""
            # The same exact identifier also finds organisations absent from our company copy.
            unlinked_filter = (
                " UNION ALL SELECT project_id FROM funding_unlinked_participants"
                f" WHERE identifier=:company{role_filter}"
                if has_unlinked
                else ""
            )
            clauses.append(
                "p.id IN (SELECT project_id FROM funding_participants"
                f" WHERE company_number=:company{role_filter}{unlinked_filter})"
            )
        where = " AND ".join(clauses) or "TRUE"
        unlinked_roles = (
            " UNION SELECT role FROM funding_unlinked_participants WHERE project_id=p.id AND identifier=:company"
            if has_unlinked
            else ""
        )
        total = c.execute(
            text(f"SELECT count(*) FROM funding_projects p WHERE {where}"), params
        ).scalar_one()
        rows = c.execute(
            text(f"""SELECT p.data, ARRAY(SELECT role FROM funding_participants
                    WHERE project_id=p.id AND company_number=:company{unlinked_roles}) AS roles
                FROM funding_projects p WHERE {where}
                ORDER BY p.data->>'updated_at' DESC NULLS LAST,p.id LIMIT :limit OFFSET :offset"""),
            params,
        ).mappings()
        items = [{**r["data"], "roles": r["roles"]} for r in rows]
        matched = None
        source_entity = None
        if company:
            matched = (
                c.execute(
                    text(
                        f"""SELECT registration_number,{public_name_sql()} AS name FROM companies
                        WHERE registration_number=:company"""
                    ),
                    {"company": company},
                )
                .mappings()
                .first()
            )
            if not matched and has_unlinked:
                source_entity = matched_source_entity(c, company)
        return {
            "items": items,
            "total": total,
            "limit": limit,
            "offset": offset,
            "matched_company": dict(matched) if matched else None,
            # The publisher's own identifier/name for an organisation absent from our company copy.
            "matched_source_entity": source_entity,
            # False: the import predates retained unlinked organisations.
            "unlinked_available": unlinked_available,
        }


def detail(reference, limit=20, offset=0):
    with engine().connect() as c:
        ready(c)
        project = c.execute(
            text("SELECT data FROM funding_projects WHERE id=:id"), {"id": reference}
        ).scalar()
        if not project:
            raise HTTPException(404, "Projekts nav atrasts.")
        params = {"id": reference, "limit": limit, "offset": offset}
        payments = c.execute(
            text("""SELECT paid_on AS date, amount FROM funding_payments WHERE project_id=:id
                ORDER BY paid_on DESC NULLS LAST,row_id LIMIT :limit OFFSET :offset"""),
            params,
        ).mappings()
        contracts = c.execute(
            text("""SELECT data FROM funding_contracts WHERE project_id=:id
                ORDER BY data->>'date' DESC NULLS LAST,source_id LIMIT :limit OFFSET :offset"""),
            params,
        ).scalars()
        participants = c.execute(
            text(f"""SELECT f.company_number AS registration_number, {public_name_sql("c")} AS name,
                    f.role
                FROM funding_participants f JOIN companies c ON c.registration_number=f.company_number
                WHERE project_id=:id AND role!='contractor' ORDER BY role,name"""),
            params,
        ).mappings()
        contract_total = c.execute(
            text("SELECT count(*) FROM funding_contracts WHERE project_id=:id"), params
        ).scalar_one()
        participants = [dict(r) for r in participants]
        # None: the import predates retained source organisations (unknown, not empty).
        unlinked, unlinked_total = (
            unlinked_participants(c, reference) if unlinked_ready(c) else (None, None)
        )
        return {
            **project,
            "participants": participants,
            "unlinked_participants": unlinked,
            "unlinked_participants_total": unlinked_total,
            "payments": {"items": [dict(r) for r in payments], "total": project["payment_count"]},
            "contracts": {"items": list(contracts), "total": contract_total},
            "limit": limit,
            "offset": offset,
        }


def trail(reference, limit=10, offset=0):
    """Exact-ID evidence links; no inferred transfers between participants."""
    with engine().connect() as c:
        c.execute(text("SET TRANSACTION READ ONLY"))
        c.execute(text("SET LOCAL statement_timeout = '8s'"))
        ready(c)
        project = c.execute(
            text("SELECT data FROM funding_projects WHERE id=:id"), {"id": reference}
        ).scalar()
        if not project:
            raise HTTPException(404, "Projekts nav atrasts.")
        params = {"id": reference, "limit": limit, "offset": offset}
        participant_total = c.execute(
            text("""SELECT count(DISTINCT f.company_number) FROM funding_participants f
                JOIN companies c ON c.registration_number=f.company_number WHERE f.project_id=:id"""),
            params,
        ).scalar_one()
        participants = (
            c.execute(
                text(f"""
            SELECT f.company_number AS registration_number, {public_name_sql("c")} AS name,
              array_agg(DISTINCT f.role ORDER BY f.role) AS roles
            FROM funding_participants f JOIN companies c ON c.registration_number=f.company_number
            WHERE f.project_id=:id GROUP BY f.company_number,c.name,c.data
            ORDER BY bool_or(f.role='recipient') DESC,bool_or(f.role='partner') DESC,name,f.company_number
            LIMIT :limit OFFSET :offset"""),
                params,
            )
            .mappings()
            .all()
        )
        contract_total = c.execute(
            text("SELECT count(*) FROM funding_contracts WHERE project_id=:id"), params
        ).scalar_one()
        payment_dates = (
            c.execute(
                text("""SELECT min(paid_on) AS first,max(paid_on) AS last,count(*) AS count
                FROM funding_payments WHERE project_id=:id"""),
                params,
            )
            .mappings()
            .one()
        )
    return {
        "project_id": reference,
        "project_number": project["number"],
        "program_label": project["program_label"],
        "fund": project.get("fund"),
        "start": project.get("start"),
        "end": project.get("end"),
        "agreement_signed_on": project.get("agreement_signed_on"),
        "budget": {
            "total_cost": project.get("total_cost"),
            "eu_funding": project.get("eu_funding"),
            "currency": "EUR",
        },
        "payments": {
            "total": payment_dates["count"],
            "amount": project.get("payments_total"),
            "first": payment_dates["first"],
            "last": payment_dates["last"],
            "payee_identified": False,
        },
        "contracts": {"total": contract_total, "amounts_are_payments": False},
        "participants": {
            "items": [dict(row) for row in participants],
            "total": participant_total,
            "limit": limit,
            "offset": offset,
        },
        "sources": {
            "project": project["source_url"],
            "participants": project["source_url"],
            "payments": evidence_source(project["program"], "payments"),
            "contracts": evidence_source(project["program"], "contracts"),
        },
        "snapshot_at": project["snapshot_at"],
        "note": "Projekta budžets, ES līdzfinansējums, līgumu summas un projekta maksājumi nav saskaitāmi. "
        "CFLA maksājumu ieraksti neidentificē katra partnera vai izpildītāja saņemto summu. "
        "Uzņēmumu lomas sasaistītas tikai pēc avota reģistrācijas numura.",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_dir")
    print(json.dumps(import_funding(parser.parse_args().source_dir), indent=2))
