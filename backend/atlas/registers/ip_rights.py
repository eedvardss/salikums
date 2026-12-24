"""Latvian trademarks and industrial designs owned by companies (Patentu valde open data).

Source: the Latvian Patent Office (LR Patentu valde) registers published as CC0
XML on data.gov.lv (package ``lrpv_dati``): ``trademark.xml`` and ``design.xml``.
The patent register in the same package names no applicants or owners, so
patents cannot be linked to companies and are not imported.

Only rights with a legal-entity applicant in Latvia are kept. Natural-person
applicants, representatives (patent attorneys) and designers are never read into
the stored records; a right owned only by natural persons is not stored at all.
The register publishes no registration numbers for applicants, so an owner is
linked to a company only by an exact name: the same normalised name core and the
same legal form (SIA, AS, ...) as exactly one company, either its current
register name or a former name from the register's name history. A name shared
by several companies stays stored as ``ambiguous`` and is linked to none.
A registration in this register is not evidence of use, quality or value.

Every right keeps its source record ID (``lrpv:trademark:<Id>``), its dates and
the first time this installation saw it; every import also appends a row to
``ip_source_snapshots`` so later diffs can become change events.
"""

import json
from datetime import UTC, datetime

from psycopg import sql
from sqlalchemy import text

from ..core.db import engine
from ..core.publication import require_publication
from .licences import (
    column_list,
    create_tables,
    excluded_assignments,
    previous_row_counts,
    publish_sources,
    refuse_large_drop,
)

LOCK = 621916

# Per kind: the resource file name, the record element and the title shown in the sources list.
FEEDS = {
    "trademark": {
        "file": "trademark.xml",
        "element": "TradeMark",
        "title": "Preču zīmju reģistra datu kopa",
    },
    "design": {
        "file": "design.xml",
        "element": "Design",
        "title": "Dizainparaugu reģistra datu kopa",
    },
}

# Published status -> (Latvian label, group). Groups: active, pending, ended. An unknown status
# stops the import so a new register state is reviewed rather than guessed.
STATUSES = {
    "Registered": ("Reģistrēta", "active"),
    "Recieved": ("Pieteikums saņemts", "pending"),
    "Accepted": ("Pieteikums pieņemts", "pending"),
    "RegistrationAllowed": ("Reģistrācija atļauta", "pending"),
    "OppositionFiled": ("Iesniegts iebildums", "pending"),
    "AppealFiledForRegistration": ("Iesniegta apelācija", "pending"),
    "RequestForRegistrationCancellation": ("Lūgts atcelt reģistrāciju", "pending"),
    "RequestForRegistrationInvalidation": ("Lūgts atzīt par spēkā neesošu", "pending"),
    "RegistrationProcessSuspended": ("Reģistrācijas process apturēts", "pending"),
    "PublicationDeferred": ("Publicēšana atlikta", "pending"),
    "RegistrationDeleted": ("Reģistrācija dzēsta", "ended"),
    "Expired": ("Termiņš beidzies", "ended"),
    "Surrendered": ("Atteikšanās no tiesībām", "ended"),
    "Invalidated": ("Atzīta par spēkā neesošu", "ended"),
    "Revoked": ("Atcelta", "ended"),
    "Withdrawn": ("Pieteikums atsaukts", "ended"),
    "Rejected": ("Pieteikums noraidīts", "ended"),
    "RegistrationRefused": ("Reģistrācija atteikta", "ended"),
    "NotFiled": ("Pieteikums nav pabeigts", "ended"),
}
MARK_TYPES = {
    "Word": "Vārdiska",
    "Figurative": "Grafiska",
    "3-D": "Telpiska",
    "Colour": "Krāsu",
    "Sound": "Skaņu",
    "Hologram": "Hologramma",
    "Motion": "Kustības",
    "Position": "Novietojuma",
    "Pattern": "Parauga",
    "Other": "Cita",
}
# Short Latvian names of the 45 Nice classes (not the official headings).
NICE_CLASSES = {
    1: 'Ķīmiskās vielas', 2: 'Krāsas un laki', 3: 'Kosmētika un tīrīšanas līdzekļi',
    4: 'Eļļas, degviela, sveces', 5: 'Farmaceitiskie preparāti', 6: 'Parastie metāli un izstrādājumi',
    7: 'Mašīnas un darbmašīnas', 8: 'Rokas instrumenti', 9: 'Elektriskie aparāti, programmatūra',
    10: 'Medicīnas aparāti', 11: 'Apgaismes, apkures un ūdens iekārtas', 12: 'Transportlīdzekļi',
    13: 'Šaujamieroči, pirotehnika', 14: 'Dārgmetāli, rotaslietas, pulksteņi', 15: 'Mūzikas instrumenti',
    16: 'Papīrs, kancelejas preces, poligrāfija', 17: 'Gumija, plastmasa, izolācija',
    18: 'Ādas izstrādājumi, somas', 19: 'Būvmateriāli (nemetāla)', 20: 'Mēbeles',
    21: 'Sadzīves un virtuves trauki', 22: 'Virves, tīkli, teltis, maisi', 23: 'Dzija un diegi',
    24: 'Tekstilmateriāli', 25: 'Apģērbs, apavi, galvassegas', 26: 'Mežģīnes, izšuvumi, pogas',
    27: 'Grīdsegas un tapetes', 28: 'Spēles, rotaļlietas, sporta preces',
    29: 'Gaļa, zivis, piena produkti, konservi', 30: 'Kafija, tēja, maize, konditorejas izstrādājumi',
    31: 'Svaigi augļi un dārzeņi, sēklas', 32: 'Alus un bezalkoholiskie dzērieni',
    33: 'Alkoholiskie dzērieni (bez alus)', 34: 'Tabaka, smēķētāju piederumi',
    35: 'Reklāma un uzņēmējdarbība', 36: 'Apdrošināšana un finanses', 37: 'Būvniecība un remonts',
    38: 'Telekomunikācijas', 39: 'Transports un uzglabāšana', 40: 'Materiālu apstrāde',
    41: 'Izglītība, izklaide, sports', 42: 'Zinātniski un tehnoloģiski pakalpojumi',
    43: 'Ēdināšana un izmitināšana', 44: 'Medicīnas un skaistumkopšanas pakalpojumi',
    45: 'Juridiskie un drošības pakalpojumi',
}  # fmt: skip
MATCH_LABELS = {"name": "precīzs nosaukums", "former_name": "agrākais nosaukums"}

SOURCE_COLUMNS = (
    'source_key', 'kind', 'title', 'publisher', 'dataset_url', 'resource_url', 'licence_id',
    'source_modified_at', 'metadata_modified_at', 'acquired_at', 'published_at', 'sha256', 'byte_size',
    'source_row_count', 'row_count',
)  # fmt: skip
RIGHT_COLUMNS = (
    'id', 'source_key', 'kind', 'source_record_id', 'application_number', 'registration_number', 'title',
    'mark_type', 'status', 'status_label', 'status_group', 'applied_on', 'registered_on', 'published_on',
    'expires_on', 'ended_on', 'classes',
)  # fmt: skip
OWNER_COLUMNS = (
    'right_id', 'position', 'owner_name', 'owner_country', 'company_number', 'match_method', 'match_status',
)  # fmt: skip
_SOURCE_DEFINITION = """kind text NOT NULL, title text NOT NULL, publisher text NOT NULL,
    dataset_url text NOT NULL, resource_url text NOT NULL, licence_id text NOT NULL,
    source_modified_at timestamptz, metadata_modified_at timestamptz, acquired_at timestamptz NOT NULL,
    published_at timestamptz NOT NULL, sha256 text NOT NULL, byte_size bigint NOT NULL,
    source_row_count integer NOT NULL, row_count integer NOT NULL"""
TABLE_DEFINITIONS = {
    "ip_sources": f"source_key text PRIMARY KEY, {_SOURCE_DEFINITION}",
    # Append-only publication log: the provenance of every snapshot ever published.
    "ip_source_snapshots": f"id bigserial PRIMARY KEY, source_key text NOT NULL, {_SOURCE_DEFINITION}",
    "ip_rights": """id text PRIMARY KEY, source_key text NOT NULL REFERENCES ip_sources (source_key),
        kind text NOT NULL CHECK (kind IN ('trademark', 'design')), source_record_id integer NOT NULL,
        application_number text NOT NULL, registration_number text, title text, mark_type text,
        status text NOT NULL, status_label text NOT NULL,
        status_group text NOT NULL CHECK (status_group IN ('active', 'pending', 'ended')),
        applied_on date, registered_on date, published_on date, expires_on date, ended_on date,
        classes jsonb NOT NULL, first_seen_at timestamptz NOT NULL DEFAULT now()""",
    # Legal-entity owners only; natural persons are never stored.
    "ip_owners": """right_id text NOT NULL REFERENCES ip_rights (id) ON DELETE CASCADE,
        position integer NOT NULL, owner_name text NOT NULL, owner_country text NOT NULL, company_number text,
        match_method text, match_status text NOT NULL CHECK (match_status IN ('matched', 'ambiguous', 'unmatched')),
        PRIMARY KEY (right_id, position)""",
}
INDEXES = (
    ("ip_owners_company_idx", "ip_owners", "(company_number) WHERE company_number IS NOT NULL"),
    ("ip_rights_source_idx", "ip_rights", "(source_key)"),
    ("ip_source_snapshots_source_idx", "ip_source_snapshots", "(source_key, published_at)"),
)


class IpSnapshotError(ValueError):
    """A snapshot that must not replace the published one."""


# --- Publication ------------------------------------------------------------------


def ensure_schema(conn, schema="public"):
    # Foreign keys follow the schema, so a test schema never depends on public tables.
    prefix = sql.Identifier(schema).as_string(conn) + "."
    definitions = {
        table: definition.replace("REFERENCES ", "REFERENCES " + prefix)
        for table, definition in TABLE_DEFINITIONS.items()
    }
    create_tables(conn, schema, definitions, INDEXES)


def validate_snapshot(snapshot):
    sources, rights = snapshot["sources"], snapshot["rights"]
    if sorted(s["source_key"] for s in sources) != sorted(f"lrpv:{kind}" for kind in FEEDS):
        raise IpSnapshotError("Snapshot must contain every Patent Office register")
    counts = dict.fromkeys((s["source_key"] for s in sources), 0)
    ids = set()
    for right in rights:
        if right["source_key"] not in counts or right["id"] in ids:
            raise IpSnapshotError("Duplicate or misplaced right")
        if not right["owners"]:
            raise IpSnapshotError("Right without a legal-entity owner")
        ids.add(right["id"])
        counts[right["source_key"]] += 1
    for source in sources:
        if not counts[source["source_key"]] or source["row_count"] != counts[source["source_key"]]:
            raise IpSnapshotError("Empty source or row count mismatch")
    return counts


def _stage_rights(conn, rights_table, owners_table, rights, counts):
    """Copy rights and owners into transaction-local tables and check that every right arrived."""
    create_staging = "CREATE TEMP TABLE {} (LIKE {} EXCLUDING ALL) ON COMMIT DROP"
    conn.execute(sql.SQL(create_staging).format(sql.Identifier("ip_rights_staging"), rights_table))
    conn.execute("ALTER TABLE ip_rights_staging DROP COLUMN first_seen_at")
    conn.execute(sql.SQL(create_staging).format(sql.Identifier("ip_owners_staging"), owners_table))
    with conn.cursor() as cursor:
        with cursor.copy(
            sql.SQL("COPY ip_rights_staging ({}) FROM STDIN").format(column_list(RIGHT_COLUMNS))
        ) as copy:
            for right in rights:
                copy.write_row(
                    tuple(
                        json.dumps(right[c], ensure_ascii=False) if c == "classes" else right[c]
                        for c in RIGHT_COLUMNS
                    )
                )
        with cursor.copy(
            sql.SQL("COPY ip_owners_staging ({}) FROM STDIN").format(column_list(OWNER_COLUMNS))
        ) as copy:
            for right in rights:
                for owner in right["owners"]:
                    copy.write_row(
                        tuple(right["id"] if c == "right_id" else owner[c] for c in OWNER_COLUMNS)
                    )
    staged = dict(
        conn.execute("SELECT source_key, count(*) FROM ip_rights_staging GROUP BY 1").fetchall()
    )
    if staged != counts:
        raise IpSnapshotError("Staged rows differ from the validated snapshot")


def _replace_rights(conn, rights_table, keys):
    """Upsert keeps first_seen_at; rights gone from the register are removed (owners cascade)."""
    conn.execute(
        sql.SQL(
            "INSERT INTO {t} ({c}) SELECT {c} FROM ip_rights_staging ON CONFLICT (id) DO UPDATE SET {u}"
        ).format(
            t=rights_table,
            c=column_list(RIGHT_COLUMNS),
            u=excluded_assignments(RIGHT_COLUMNS[1:]),
        )
    )
    conn.execute(
        sql.SQL(
            "DELETE FROM {} WHERE source_key=ANY(%s) AND id NOT IN (SELECT id FROM ip_rights_staging)"
        ).format(rights_table),
        (keys,),
    )


def _replace_owners(conn, owners_table):
    conn.execute(
        sql.SQL("DELETE FROM {} WHERE right_id IN (SELECT id FROM ip_rights_staging)").format(
            owners_table
        )
    )
    conn.execute(
        sql.SQL("INSERT INTO {t} ({c}) SELECT {c} FROM ip_owners_staging").format(
            t=owners_table, c=column_list(OWNER_COLUMNS)
        )
    )


def publish(conn, snapshot, *, allow_drop=False, schema="public"):
    """Replace the rights of both registers atomically; returns counts."""
    counts = validate_snapshot(snapshot)
    published_at = datetime.now(UTC)
    keys = list(counts)
    sources_table = sql.Identifier(schema, "ip_sources")
    rights_table = sql.Identifier(schema, "ip_rights")
    owners_table = sql.Identifier(schema, "ip_owners")
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
        ensure_schema(conn, schema)
        previous = previous_row_counts(conn, sources_table, keys)
        if not allow_drop:
            refuse_large_drop(counts, previous, IpSnapshotError)
        publish_sources(
            conn,
            sources_table,
            sql.Identifier(schema, "ip_source_snapshots"),
            snapshot["sources"],
            published_at,
            SOURCE_COLUMNS,
        )
        _stage_rights(conn, rights_table, owners_table, snapshot["rights"], counts)
        _replace_rights(conn, rights_table, keys)
        _replace_owners(conn, owners_table)
        conn.execute("DROP TABLE ip_rights_staging")
        conn.execute("DROP TABLE ip_owners_staging")
        conn.execute(sql.SQL("ANALYZE {}").format(rights_table))
        conn.execute(sql.SQL("ANALYZE {}").format(owners_table))
    return {"published_at": published_at.isoformat(), "rows": counts, "previous_rows": previous}


# --- Read side ---------------------------------------------------------------------

NOTES = [
    "Preču zīme vai dizainparaugs reģistrā neapliecina tās izmantošanu, kvalitāti vai vērtību.",
    (
        "Patentu valdes atvērtajos datos īpašnieka reģistrācijas numura nav, tāpēc ieraksti sasaistīti ar "
        "uzņēmumu tikai pēc precīza nosaukuma (arī agrākā) un juridiskās formas, ja tā atbilst vienam "
        "uzņēmumam. Nosaukumi, kas atbilst vairākiem uzņēmumiem, netiek sasaistīti."
    ),
    (
        "Fizisku personu īpašnieki netiek glabāti. Patentu reģistrā īpašnieku nav, tāpēc patentus "
        "nevar sasaistīt ar uzņēmumiem."
    ),
]
GROUP_ORDER = "CASE r.status_group WHEN 'active' THEN 0 WHEN 'pending' THEN 1 ELSE 2 END"
MAX_LIMIT = 100
GROUPS = ("active", "pending", "ended")


def tables_available(conn):
    return bool(
        conn.execute(
            text(
                "SELECT to_regclass('ip_rights') IS NOT NULL AND to_regclass('ip_owners') IS NOT NULL"
            )
        ).scalar()
    )


def rights_count(conn, registration_number):
    """Rights linked to this company; None when the registers are not imported."""
    if not tables_available(conn):
        return None
    return conn.execute(
        text("SELECT count(DISTINCT right_id) FROM ip_owners WHERE company_number=:reg"),
        {"reg": registration_number},
    ).scalar_one()


def _iso(value):
    return value.isoformat() if value else None


def _classes(kind, values):
    if kind == "trademark":
        return [{"number": n, "label": NICE_CLASSES.get(n)} for n in values]
    return [{"number": v, "label": None} for v in values]


def _item(row):
    return {
        "id": row["id"],
        "kind": row["kind"],
        "source": row["source_key"],
        "source_record_id": row["source_record_id"],
        "application_number": row["application_number"],
        "registration_number": row["registration_number"],
        "title": row["title"],
        "mark_type": row["mark_type"],
        "mark_type_label": MARK_TYPES.get(row["mark_type"]),
        "status": row["status"],
        "status_label": row["status_label"],
        "status_group": row["status_group"],
        "applied_on": _iso(row["applied_on"]),
        "registered_on": _iso(row["registered_on"]),
        "published_on": _iso(row["published_on"]),
        "expires_on": _iso(row["expires_on"]),
        "ended_on": _iso(row["ended_on"]),
        "classes": _classes(row["kind"], row["classes"]),
        "owner": {
            "name": row["owner_name"],
            "match_method": row["match_method"],
            "match_label": MATCH_LABELS.get(row["match_method"]),
        },
    }


def _source_view(row):
    return {
        "key": row["source_key"],
        "kind": row["kind"],
        "title": row["title"],
        "publisher": row["publisher"],
        "dataset_url": row["dataset_url"],
        "resource_url": row["resource_url"],
        "licence_id": row["licence_id"],
        "source_modified_at": _iso(row["source_modified_at"]),
        "acquired_at": _iso(row["acquired_at"]),
        "published_at": _iso(row["published_at"]),
        "row_count": row["row_count"],
    }


def _counts_by_kind(conn, registration_number):
    """{kind: {"active", "pending", "ended", "total"}} over every right linked to the company."""
    counts = {kind: {"active": 0, "pending": 0, "ended": 0, "total": 0} for kind in FEEDS}
    for row in conn.execute(
        text(
            """SELECT r.kind, r.status_group, count(DISTINCT r.id) n FROM ip_owners o
            JOIN ip_rights r ON r.id=o.right_id WHERE o.company_number=:reg GROUP BY 1, 2"""
        ),
        {"reg": registration_number},
    ):
        counts[row.kind][row.status_group] = row.n
        counts[row.kind]["total"] += row.n
    return counts


def _rights_page(conn, registration_number, kind, status_group, limit, offset):
    """One page of the company's rights; ``kind`` and ``status_group`` filter when given."""
    filters = ""
    params = {"reg": registration_number, "limit": limit, "offset": offset}
    if kind:
        filters += " AND r.kind=:kind"
        params["kind"] = kind
    if status_group:
        filters += " AND r.status_group=:status_group"
        params["status_group"] = status_group
    rows = conn.execute(
        text(
            # Start from the company's owner rows (indexed), not from every right.
            f"""SELECT r.*, o.owner_name, o.match_method
            FROM (SELECT DISTINCT ON (right_id) right_id, owner_name, match_method FROM ip_owners
                WHERE company_number=:reg ORDER BY right_id, position) o
            JOIN ip_rights r ON r.id=o.right_id
            WHERE true{filters}
            ORDER BY {GROUP_ORDER}, r.registered_on DESC NULLS LAST, r.applied_on DESC NULLS LAST, r.id
            LIMIT :limit OFFSET :offset"""
        ),
        params,
    ).mappings()
    return [_item(row) for row in rows]


def company_rights(registration_number, kind=None, status_group=None, limit=30, offset=0):
    """Trademarks and designs linked to this exact company, active first, with per-kind counts."""
    require_publication()
    limit = max(1, min(limit, MAX_LIMIT))
    # Unknown filter values are ignored rather than refused.
    kind = kind if kind in FEEDS else None
    status_group = status_group if status_group in GROUPS else None
    result = {
        "available": False,
        "registration_number": registration_number,
        "counts": {},
        "total": 0,
        "limit": limit,
        "offset": offset,
        "items": [],
        "sources": [],
        "notes": NOTES,
    }
    with engine().connect() as conn:
        if not tables_available(conn):
            return result
        counts = _counts_by_kind(conn, registration_number)
        items = _rights_page(conn, registration_number, kind, status_group, limit, offset)
        sources = [
            _source_view(row)
            for row in conn.execute(text("SELECT * FROM ip_sources ORDER BY source_key")).mappings()
        ]
    return {
        **result,
        "available": True,
        "counts": counts,
        "total": sum(
            by_group[status_group or "total"]
            for counted_kind, by_group in counts.items()
            if kind is None or counted_kind == kind
        ),
        "items": items,
        "sources": sources,
    }
