"""Environmental permits (VVD) and emission installations (EU ETS, E-PRTR): storage and reads.

A sibling of ``atlas.registers.licences`` with the same provenance pattern. The shared licence table
has no coordinates, site, issuer or child activities, so permits and emission data keep
their own tables:

* ``env_permits`` parent permits/registrations/licences (one row per permit; never counted
  per activity) with ``env_permit_items`` for child activities, plants, waste classes, sites;
* ``env_installations`` EU ETS installations/aircraft/maritime operators and E-PRTR
  facilities with ``env_emissions`` yearly values (verified emissions, allocations,
  pollutant releases, waste transfers);
* ``env_sources`` the current resource per source (publisher, licence, URL, checksum, dates)
  and the append-only ``env_source_snapshots`` log of every publication, so later runs can
  be diffed into change events.

Each group (``vvd``, ``emissions``) is replaced atomically in one transaction after the
whole snapshot has been validated; a failed or much smaller snapshot keeps the previous
one. Companies are linked only by an exact registration number, a permit number or an
exact unique company name (``atlas.registers.environment_match``); the method is stored per link.
Presence in these registers is not evidence of misconduct.
"""

import hashlib
import json
from datetime import UTC, datetime
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from psycopg import sql
from psycopg.types.json import Jsonb
from sqlalchemy import text

from ..core.crawler import USER_AGENT
from ..core.db import engine
from ..core.publication import require_publication
from .licences import SOURCE_COLUMNS, SOURCE_DEFINITION

LOCK = 621931
MAX_DROP = 0.5  # Refuse a refresh that loses over half of a source's rows.

PERMIT_COLUMNS = (
    'id', 'source_key', 'family', 'kind', 'record_number', 'category', 'status', 'status_label', 'issued_on',
    'valid_from', 'valid_until', 'term_label', 'suspended_on', 'cancelled_on', 'operator_name',
    'operator_identifier', 'installation_name', 'site_address', 'activity', 'issuer', 'office_code',
    'register_url', 'lks_x', 'lks_y', 'latitude', 'longitude', 'source_row', 'details',
)  # fmt: skip
ITEM_COLUMNS = (
    "permit_id",
    "item_key",
    "source_key",
    "kind",
    "code",
    "label",
    "category",
    "details",
)
INSTALLATION_COLUMNS = (
    'id', 'source_key', 'kind', 'source_ref', 'name', 'holder_name', 'holder_identifier', 'sector',
    'activity_code', 'site', 'latitude', 'longitude', 'permit_number', 'permit_status', 'permit_ended_on',
    'first_year', 'last_year', 'company_number', 'match_method', 'match_evidence', 'details',
)  # fmt: skip
EMISSION_COLUMNS = (
    'installation_id', 'source_key', 'year', 'medium', 'metric', 'substance', 'qualifier', 'value', 'unit',
)  # fmt: skip
JSON_COLUMNS = {"details"}

GROUPS = {
    'vvd': ('env_permits', PERMIT_COLUMNS, 'env_permit_items', ITEM_COLUMNS, 'permits', 'items'),
    'emissions': ('env_installations', INSTALLATION_COLUMNS, 'env_emissions', EMISSION_COLUMNS, 'installations', 'emissions'),
}  # fmt: skip
GROUP_SOURCES = {
    'vvd': (
        'vvd:ab', 'vvd:c', 'vvd:waste', 'vvd:waste_trade', 'vvd:subsoil', 'vvd:minerals', 'vvd:water',
        'vvd:nature', 'vvd:refrigerants', 'vvd:ghg',
    ),
    'emissions': ('ets:verified_emissions', 'ets:operators', 'eprtr:air', 'eprtr:water', 'eprtr:waste'),
}  # fmt: skip
STATUSES = (
    "active",
    "partly_suspended",
    "suspended",
    "cancelled",
    "expired",
    "registered",
    "unspecified",
)
CURRENT = ("active", "partly_suspended", "registered")

TABLE_DEFINITIONS = {
    "env_sources": f"source_key text PRIMARY KEY, {SOURCE_DEFINITION}",
    # Append-only publication log: the provenance of every snapshot ever published.
    "env_source_snapshots": f"id bigserial PRIMARY KEY, source_key text NOT NULL, {SOURCE_DEFINITION}",
    "env_permits": """id text PRIMARY KEY, source_key text NOT NULL REFERENCES {schema}.env_sources (source_key),
        family text NOT NULL, kind text NOT NULL, record_number text NOT NULL, category text,
        status text NOT NULL, status_label text, issued_on date, valid_from date, valid_until date,
        term_label text, suspended_on date, cancelled_on date, operator_name text,
        operator_identifier text NOT NULL, installation_name text, site_address text, activity text,
        issuer text, office_code text, register_url text, lks_x double precision, lks_y double precision,
        latitude double precision, longitude double precision, source_row integer NOT NULL,
        details jsonb NOT NULL""",
    "env_permit_items": """permit_id text NOT NULL REFERENCES {schema}.env_permits (id) ON DELETE CASCADE,
        item_key text NOT NULL, source_key text NOT NULL, kind text NOT NULL, code text, label text,
        category text, details jsonb NOT NULL, PRIMARY KEY (permit_id, item_key)""",
    "env_installations": """id text PRIMARY KEY, source_key text NOT NULL REFERENCES {schema}.env_sources (source_key),
        kind text NOT NULL, source_ref text NOT NULL, name text, holder_name text, holder_identifier text,
        sector text, activity_code text, site text, latitude double precision, longitude double precision,
        permit_number text, permit_status text, permit_ended_on date, first_year integer, last_year integer,
        company_number text, match_method text, match_evidence text, details jsonb NOT NULL""",
    "env_emissions": """installation_id text NOT NULL REFERENCES {schema}.env_installations (id) ON DELETE CASCADE,
        source_key text NOT NULL, year integer NOT NULL, medium text NOT NULL, metric text NOT NULL,
        substance text NOT NULL DEFAULT '', qualifier text NOT NULL DEFAULT '', value double precision NOT NULL,
        unit text NOT NULL, PRIMARY KEY (installation_id, year, medium, metric, substance, qualifier)""",
}
INDEXES = (
    # Company profile reads: exact operator number / linked company.
    ("env_permits_operator_idx", "env_permits", "(operator_identifier)"),
    ("env_permits_number_idx", "env_permits", "(record_number)"),
    ("env_installations_company_idx", "env_installations", "(company_number)"),
    ("env_source_snapshots_source_idx", "env_source_snapshots", "(source_key, published_at)"),
)


class EnvironmentSnapshotError(ValueError):
    """A snapshot that must not replace the published one."""


def ensure_schema(conn, schema="public"):
    for table, definition in TABLE_DEFINITIONS.items():
        # Foreign keys must point into the same schema, not whatever the search path finds first.
        definition = definition.replace("{schema}", sql.Identifier(schema).as_string(conn))
        conn.execute(
            sql.SQL("CREATE TABLE IF NOT EXISTS {} ({})").format(
                sql.Identifier(schema, table), sql.SQL(definition)
            )
        )
    for name, table, expression in INDEXES:
        conn.execute(
            sql.SQL("CREATE INDEX IF NOT EXISTS {} ON {} {}").format(
                sql.Identifier(name), sql.Identifier(schema, table), sql.SQL(expression)
            )
        )


def _check_sources(group, sources, keys):
    # A group publishes all of its sources together; a partial payload must never erase one.
    if sorted(keys) != sorted(GROUP_SOURCES[group]):
        raise EnvironmentSnapshotError("Snapshot must contain every source of its group")
    for source in sources:
        if source["register"] != group_register(source["source_key"]) or source["row_count"] <= 0:
            raise EnvironmentSnapshotError("Empty or misplaced source")


def _check_parents(group, records, keys):
    """Parent IDs (permits or installations), each unique and inside its source namespace."""
    ids = set()
    for record in records:
        # Permit IDs carry their source key; installations are identified by register (ets:7, eprtr:LV...).
        prefix = record["source_key"] if group == "vvd" else group_register(record["source_key"])
        if record["source_key"] not in keys or not record["id"].startswith(prefix + ":"):
            raise EnvironmentSnapshotError("Record outside its source namespace")
        if record["id"] in ids:
            raise EnvironmentSnapshotError("Duplicate record ID")
        if group == "vvd" and record["status"] not in STATUSES:
            raise EnvironmentSnapshotError("Unexpected permit status")
        ids.add(record["id"])
    return ids


def _child_identity(child):
    parent = child.get("permit_id") or child.get("installation_id")
    return (
        parent,
        child.get("item_key"),
        child.get("year"),
        child.get("medium"),
        child.get("metric"),
        child.get("substance"),
        child.get("qualifier"),
    )


def _check_children(rows, ids, keys):
    """Every child row belongs to a known parent and source, and appears once."""
    children = set()
    for child in rows:
        identity = _child_identity(child)
        if identity[0] not in ids or child["source_key"] not in keys or identity in children:
            raise EnvironmentSnapshotError("Orphan or duplicate child row")
        children.add(identity)


def validate_snapshot(group, snapshot):
    """Structural checks before any database work; raises EnvironmentSnapshotError."""
    _, _, _, _, parents_key, children_key = GROUPS[group]
    keys = [source["source_key"] for source in snapshot["sources"]]
    _check_sources(group, snapshot["sources"], keys)
    ids = _check_parents(group, snapshot[parents_key], keys)
    _check_children(snapshot[children_key], ids, keys)
    counts = dict.fromkeys(keys, 0)
    for record in snapshot[parents_key]:
        counts[record["source_key"]] += 1
    # Permit sources count their parent rows; emission sources count the rows read from each file.
    if group == "vvd" and any(
        s["row_count"] != counts[s["source_key"]] for s in snapshot["sources"]
    ):
        raise EnvironmentSnapshotError("Source row count does not match its records")
    return counts


def group_register(source_key):
    return source_key.partition(":")[0]


def publish_group(conn, group, snapshot, *, allow_drop=False, schema="public"):
    """Replace one group's published rows atomically; return counts."""
    parent_table, parent_columns, child_table, child_columns, parents_key, children_key = GROUPS[
        group
    ]
    counts = validate_snapshot(group, snapshot)
    published_at = datetime.now(UTC)
    keys = list(counts)
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
        ensure_schema(conn, schema)
        sources_table = sql.Identifier(schema, "env_sources")
        previous = dict(
            conn.execute(
                sql.SQL("SELECT source_key,row_count FROM {} WHERE source_key=ANY(%s)").format(
                    sources_table
                ),
                (keys,),
            ).fetchall()
        )
        if not allow_drop:
            for source in snapshot["sources"]:
                key, count = source["source_key"], source["row_count"]
                if key in previous and count < previous[key] * MAX_DROP:
                    raise EnvironmentSnapshotError(
                        f"{key}: {count} rows against {previous[key]} previously published"
                    )
        source_columns = sql.SQL(",").join(map(sql.Identifier, SOURCE_COLUMNS))
        placeholders = sql.SQL(",").join(sql.Placeholder() * len(SOURCE_COLUMNS))
        updates = sql.SQL(",").join(
            sql.SQL("{0}=EXCLUDED.{0}").format(sql.Identifier(c)) for c in SOURCE_COLUMNS[1:]
        )
        for source in snapshot["sources"]:
            values = tuple(
                published_at
                if c == "published_at"
                else Jsonb(source[c])
                if c == "labels"
                else source[c]
                for c in SOURCE_COLUMNS
            )
            conn.execute(
                sql.SQL(
                    "INSERT INTO {} ({}) VALUES ({}) ON CONFLICT (source_key) DO UPDATE SET {}"
                ).format(sources_table, source_columns, placeholders, updates),
                values,
            )
            conn.execute(
                sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                    sql.Identifier(schema, "env_source_snapshots"), source_columns, placeholders
                ),
                values,
            )
        # Children cascade from their parents.
        conn.execute(
            sql.SQL("DELETE FROM {} WHERE source_key=ANY(%s)").format(
                sql.Identifier(schema, parent_table)
            ),
            (keys,),
        )
        for table, columns, rows in (
            (parent_table, parent_columns, snapshot[parents_key]),
            (child_table, child_columns, snapshot[children_key]),
        ):
            names = sql.SQL(",").join(map(sql.Identifier, columns))
            with conn.cursor().copy(
                sql.SQL("COPY {} ({}) FROM STDIN").format(sql.Identifier(schema, table), names)
            ) as copy:
                for row in rows:
                    copy.write_row(
                        tuple(
                            json.dumps(row[c], ensure_ascii=False)
                            if c in JSON_COLUMNS
                            else row.get(c)
                            for c in columns
                        )
                    )
            conn.execute(sql.SQL("ANALYZE {}").format(sql.Identifier(schema, table)))
    return {
        "group": group,
        "published_at": published_at.isoformat(),
        "rows": {s["source_key"]: s["row_count"] for s in snapshot["sources"]},
        "previous_rows": previous,
        "child_rows": len(snapshot[children_key]),
    }


def relink(conn, installations, schema="public"):
    """Store freshly computed company links for already published installations."""
    for item in installations:
        conn.execute(
            sql.SQL(
                "UPDATE {} SET company_number=%s, match_method=%s, match_evidence=%s WHERE id=%s"
            ).format(sql.Identifier(schema, "env_installations")),
            (item["company_number"], item["match_method"], item["match_evidence"], item["id"]),
        )


# --- Downloads -----------------------------------------------------------------


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def open_url(url, hosts, headers=None, timeout=120):
    parsed = urlparse(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname not in hosts
        or parsed.port not in (None, 443)
        or parsed.username
        or parsed.password
    ):
        raise ValueError("Unexpected source host")
    return build_opener(NoRedirect).open(
        Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})}), timeout=timeout
    )


def read_url(url, hosts, maximum, headers=None):
    with open_url(url, hosts, headers) as response:
        body = response.read(maximum + 1)
    if len(body) > maximum:
        raise ValueError("Source exceeds size limit")
    return body


def download_file(url, hosts, path, maximum, headers=None):
    """Stream a large file to ``path``; return (sha256, byte size)."""
    digest, size = hashlib.sha256(), 0
    with open_url(url, hosts, headers, timeout=300) as response, open(path, "wb") as out:
        while chunk := response.read(1 << 20):
            size += len(chunk)
            if size > maximum:
                raise ValueError("Source exceeds size limit")
            digest.update(chunk)
            out.write(chunk)
    return digest.hexdigest(), size


# --- Read side -----------------------------------------------------------------

NOTES = [
    (
        "Atļauja, reģistrācija vai izmešu ieraksts apliecina tikai ierakstu iestādes datos. "
        "Tas neapliecina pārkāpumus un nav vērtējums par uzņēmuma darbību."
    ),
    (
        "Atļaujas sasaistītas ar uzņēmumu tikai pēc iestādes norādītā reģistrācijas numura. Izmešu objektus "
        "saista pēc avota norādītā numura, atļaujas numura vai precīza viennozīmīga uzņēmuma nosaukuma; "
        "sasaistes veids norādīts pie katra objekta."
    ),
    "Eksporti rāda pašreizējo reģistra stāvokli, nevis pilnu atļauju izmaiņu vēsturi.",
    (
        "ES ETS dati aptver tikai tirdzniecības sistēmas darbības jomu (aviācijā — lidojumus Eiropas "
        "Ekonomikas zonā), E-PRTR — vielas virs ziņošanas sliekšņa; tie nav uzņēmuma kopējie izmeši."
    ),
]
MAX_PERMITS = 200
_CURRENT = "(status = ANY(:current) AND (valid_until IS NULL OR valid_until >= CURRENT_DATE) AND (cancelled_on IS NULL OR cancelled_on > CURRENT_DATE))"
_PERMIT_FIELDS = (
    'id', 'source_key', 'family', 'kind', 'record_number', 'category', 'status', 'status_label', 'issued_on',
    'valid_from', 'valid_until', 'term_label', 'suspended_on', 'cancelled_on', 'operator_name',
    'installation_name', 'site_address', 'activity', 'issuer', 'register_url', 'latitude', 'longitude', 'details',
)  # fmt: skip
_DATES = ("issued_on", "valid_from", "valid_until", "suspended_on", "cancelled_on")


def tables_available(conn):
    return bool(
        conn.execute(
            text(
                "SELECT to_regclass('env_sources') IS NOT NULL AND to_regclass('env_permits') IS NOT NULL"
            )
        ).scalar()
    )


def environment_count(conn, registration_number):
    """Permits plus linked installations under this exact number; None when nothing is imported."""
    if not tables_available(conn):
        return None
    params = {"reg": registration_number}
    count = conn.execute(
        text("SELECT count(*) FROM env_permits WHERE operator_identifier=:reg"), params
    ).scalar_one()
    if conn.execute(text("SELECT to_regclass('env_installations') IS NOT NULL")).scalar():
        count += conn.execute(
            text("SELECT count(*) FROM env_installations WHERE company_number=:reg"), params
        ).scalar_one()
    return count


def _source_view(row):
    return {
        "key": row["source_key"],
        "family": row["family"],
        "kind": row["kind"],
        "title": row["title"],
        "publisher": row["publisher"],
        "dataset_url": row["dataset_url"],
        "resource_url": row["resource_url"],
        "licence_id": row["licence_id"],
        "source_modified_at": row["source_modified_at"].isoformat()
        if row["source_modified_at"]
        else None,
        "acquired_at": row["acquired_at"].isoformat(),
        "published_at": row["published_at"].isoformat(),
        "row_count": row["row_count"],
        "labels": row["labels"],
    }


def _iso(value):
    return value.isoformat() if value else None


def company_environment(registration_number):
    require_publication()
    empty = {
        "available": False,
        "registration_number": registration_number,
        "permits": {"total": 0, "current": 0, "items": []},
        "installations": [],
        "sources": [],
        "notes": NOTES,
    }
    with engine().connect() as conn:
        if not tables_available(conn):
            return empty
        params = {"reg": registration_number, "current": list(CURRENT)}
        rows = conn.execute(
            text(
                f"""SELECT {', '.join(_PERMIT_FIELDS)}, {_CURRENT} AS is_current, count(*) OVER () AS total
                FROM env_permits WHERE operator_identifier=:reg
                ORDER BY is_current DESC, COALESCE(issued_on, valid_from) DESC NULLS LAST, id LIMIT {MAX_PERMITS}"""
            ),
            params,
        ).mappings().all()  # fmt: skip
        permits = [dict(row) for row in rows]
        children = {}
        if permits:
            for item in conn.execute(
                text(
                    """SELECT permit_id, item_key, kind, code, label, category, details FROM env_permit_items
                    WHERE permit_id = ANY(:ids) ORDER BY permit_id, kind, code NULLS LAST, label"""
                ),
                {"ids": [p["id"] for p in permits]},
            ).mappings():
                children.setdefault(item["permit_id"], []).append(
                    {k: item[k] for k in ("kind", "code", "label", "category", "details")}
                )
        for permit in permits:
            for key in _DATES:
                permit[key] = _iso(permit[key])
            permit["items"] = children.get(permit["id"], [])
            permit["source"] = permit.pop("source_key")
        installations = _installations(conn, registration_number)
        keys = {p["source"] for p in permits} | {i["source"] for i in installations}
        keys |= {s for i in installations for s in i["sources"]}
        sources = [
            _source_view(row)
            for row in conn.execute(
                text("SELECT * FROM env_sources WHERE source_key = ANY(:keys) ORDER BY source_key"),
                {"keys": sorted(keys)},
            ).mappings()
        ]
    total = permits[0].pop("total") if permits else 0
    for permit in permits[1:]:
        permit.pop("total")
    current = sum(1 for p in permits if p.pop("is_current"))
    return {
        **empty,
        "available": True,
        "permits": {"total": total, "current": current, "items": permits},
        "installations": installations,
        "sources": sources,
    }


def _installations(conn, registration_number):
    if not conn.execute(text("SELECT to_regclass('env_installations') IS NOT NULL")).scalar():
        return []
    rows = conn.execute(
        text(
            """SELECT id, source_key, kind, source_ref, name, holder_name, sector, activity_code, site, latitude,
            longitude, permit_number, permit_status, permit_ended_on, first_year, last_year, match_method,
            match_evidence, details FROM env_installations WHERE company_number=:reg
            ORDER BY last_year DESC NULLS LAST, name NULLS LAST, id"""
        ),
        {'reg': registration_number},
    ).mappings().all()  # fmt: skip
    if not rows:
        return []
    series = {}
    for e in conn.execute(
        text(
            """SELECT installation_id, source_key, year, medium, metric, substance, qualifier, value, unit
            FROM env_emissions WHERE installation_id = ANY(:ids) ORDER BY year"""
        ),
        {"ids": [r["id"] for r in rows]},
    ).mappings():
        series.setdefault(e["installation_id"], []).append(dict(e))
    items = []
    for row in rows:
        item = dict(row)
        item["permit_ended_on"] = _iso(item["permit_ended_on"])
        item["source"] = item.pop("source_key")
        emissions = series.get(item["id"], [])
        item["sources"] = sorted({e["source_key"] for e in emissions} | {item["source"]})
        item["emissions"] = _summarise(emissions)
        items.append(item)
    return items


def _summarise(emissions):
    """Compact view: yearly series for ETS values and CO2; each pollutant's latest release;
    the latest year's waste transfers."""
    out = {"series": [], "releases": [], "transfers": []}
    latest = {}
    for e in emissions:
        key = (e["medium"], e["substance"]) if e["medium"] != "waste" else ("waste",)
        latest[key] = max(latest.get(key, 0), e["year"])
    for e in emissions:
        point = {
            k: e[k] for k in ("year", "medium", "metric", "substance", "qualifier", "value", "unit")
        }
        if e["medium"] == "ets" or (
            e["medium"] == "air" and e["substance"].startswith("Carbon dioxide (CO2)")
        ):
            out["series"].append(point)
        elif e["medium"] == "waste":
            if e["year"] == latest[("waste",)]:
                out["transfers"].append(point)
        elif e["year"] == latest[(e["medium"], e["substance"])]:
            out["releases"].append(point)
    out["releases"].sort(key=lambda p: (p["medium"], -p["value"]))
    out["transfers"].sort(key=lambda p: -p["value"])
    return out
