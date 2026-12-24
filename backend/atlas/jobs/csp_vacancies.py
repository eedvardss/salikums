"""CSP "Human Capital" vacancy statistics (Centrālā statistikas pārvalde, CC BY 4.0): queries, storage and runs.

The Central Statistical Bureau publishes a read-only SQL database of job ads that it collects every day
from nva.gov.lv, cv.lv, visidarbi.lv and ss.lv (collection began in August 2025). It is served as an MCP
server (https://mcp-hc.stat.gov.lv/mcp, Streamable HTTP, no key, 100 requests per 15 minutes per IP) and the
site states "Data is provided under CC BY 4.0 license". The ads' text belongs to the portals; this module
selects only structured fields by name and never reads the ad body, contact persons, e-mails or phones.

Employer link: ``vacancies_breg`` stores the registration number (``nmk``) of every link together with the
method CSP used. Method 1 is an exact registration-number match, method 2 an exact match of the registered
name. Both are kept, the method is stored, and a vacancy whose best method points at two different
numbers is dropped. A ss.lv ad that states a different registration number than the link, or that is posted
by a natural person, is dropped too. Only Latvian legal-entity numbers are kept.

Storage is additive (``CREATE ... IF NOT EXISTS``): ``csp_vacancies`` (stable ID ``csp:vacancies:<CSP id>``,
first/last seen, ``in_latest``), ``csp_vacancy_portals`` (newest observation day per portal),
``csp_vacancy_state`` (resume cursor), ``csp_vacancy_sources`` (provenance), the append-only
``csp_vacancy_snapshots`` and ``csp_vacancy_company_counts`` (one row per completed run).
"""

from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from psycopg import sql
from psycopg.types.json import Jsonb

from .csp_client import ENDPOINT, CspError
from .csp_vacancy_parsing import PORTALS, SOURCE_KEY, day, normalise

PUBLISHER = "Centrālā statistikas pārvalde"
TITLE = "Vakances (CSP Human Capital)"
DATASET_URL = "https://mcp-hc.stat.gov.lv/?lang=lv"
LICENCE_ID = "CC-BY-4.0"
LICENCE_URL = "https://creativecommons.org/licenses/by/4.0/"
ATTRIBUTION = "Centrālā statistikas pārvalde, CC BY 4.0"
RIGA = ZoneInfo("Europe/Riga")
LOCK = 621931
LINK_METHODS = (1, 2)
# Links made here, not by CSP (atlas.jobs.csp_employer_links): 3 = alias or brand name, 4 = ad text confirmed by a model.
# ``via_agency``/``via_label``: the staffing agency that posted an ad now counted for its client; ``intermediated``:
# an agency ad whose client is unknown, kept on the agency's page and left out of every hiring count.
ADDED_COLUMNS = {
    "link_confidence": "real",
    "via_agency": "text",
    "via_label": "text",
    "intermediated": "boolean NOT NULL DEFAULT false",
}

PAGE_SIZE = 1000
OVERLAP_DAYS = 1
EARLIEST = date(2000, 1, 1)

TABLE_DEFINITIONS = {
    "csp_vacancy_sources": """source_key text PRIMARY KEY, title text NOT NULL, publisher text NOT NULL,
        dataset_url text NOT NULL, endpoint_url text NOT NULL, licence_id text NOT NULL, licence_url text NOT NULL,
        attribution text NOT NULL, acquired_at timestamptz NOT NULL, as_of date NOT NULL,
        row_count integer NOT NULL, labels jsonb NOT NULL""",
    # Newest observation day per portal: a vacancy is open when it was seen on that day.
    "csp_vacancy_portals": "portal text PRIMARY KEY, as_of date NOT NULL, updated_at timestamptz NOT NULL",
    "csp_vacancy_state": "key text PRIMARY KEY, value jsonb NOT NULL, updated_at timestamptz NOT NULL",
    # Append-only: one row per completed run.
    "csp_vacancy_snapshots": """id bigserial PRIMARY KEY, source_key text NOT NULL, snapshot_on date NOT NULL,
        acquired_at timestamptz NOT NULL, as_of date NOT NULL, mode text NOT NULL, requests integer NOT NULL,
        pulled_rows integer NOT NULL, stored_rows integer NOT NULL, open_count integer NOT NULL,
        employer_count integer NOT NULL, diagnostics jsonb NOT NULL""",
    "csp_vacancies": """id text PRIMARY KEY, source_key text NOT NULL, record_number text NOT NULL,
        portal text NOT NULL, portal_ad_id text, nva_number text, company_number text NOT NULL,
        link_method smallint NOT NULL, title text NOT NULL, isco_code text,
        salary_from numeric, salary_to numeric, salary_unit text CHECK (salary_unit IN ('month', 'hour')),
        salary_basis text CHECK (salary_basis IN ('gross', 'net')), workload text, schedule text, remote text,
        location text, posted_on date, valid_until date, url text, first_seen_on date NOT NULL,
        last_seen_on date NOT NULL, in_latest boolean NOT NULL, fetched_at timestamptz NOT NULL,
        link_confidence real, via_agency text, via_label text, intermediated boolean NOT NULL DEFAULT false,
        UNIQUE (source_key, record_number)""",
    "csp_vacancy_company_counts": """snapshot_id bigint NOT NULL REFERENCES csp_vacancy_snapshots (id),
        company_number text NOT NULL, open_count integer NOT NULL, PRIMARY KEY (snapshot_id, company_number)""",
}
INDEXES = (
    ("csp_vacancies_open_idx", "csp_vacancies", "(company_number) WHERE in_latest"),
    ("csp_vacancies_company_idx", "csp_vacancies", "(company_number, first_seen_on)"),
    (
        "csp_vacancies_nva_idx",
        "csp_vacancies",
        "(nva_number) WHERE nva_number IS NOT NULL",
    ),
    ("csp_vacancies_seen_idx", "csp_vacancies", "(portal, last_seen_on)"),
    ("csp_vacancies_intermediated_idx", "csp_vacancies", "(company_number) WHERE intermediated"),
)
VACANCY_COLUMNS = (
    'id', 'source_key', 'record_number', 'portal', 'portal_ad_id', 'nva_number', 'company_number', 'link_method',
    'title', 'isco_code', 'salary_from', 'salary_to', 'salary_unit', 'salary_basis', 'workload',
    'schedule', 'remote', 'location', 'posted_on', 'valid_until', 'url', 'first_seen_on', 'last_seen_on',
    'in_latest',
)  # fmt: skip


def ensure_schema(conn, schema="public"):
    for table, definition in TABLE_DEFINITIONS.items():
        definition = definition.replace(
            "REFERENCES csp_vacancy_snapshots",
            f"REFERENCES {schema}.csp_vacancy_snapshots",
        )
        conn.execute(
            sql.SQL("CREATE TABLE IF NOT EXISTS {} ({})").format(
                sql.Identifier(schema, table), sql.SQL(definition)
            )
        )
    for column, definition in ADDED_COLUMNS.items():  # tables created before these columns existed
        conn.execute(
            sql.SQL("ALTER TABLE {} ADD COLUMN IF NOT EXISTS {} {}").format(
                sql.Identifier(schema, "csp_vacancies"), sql.Identifier(column), sql.SQL(definition)
            )
        )
    for name, table, expression in INDEXES:
        conn.execute(
            sql.SQL("CREATE INDEX IF NOT EXISTS {} ON {} {}").format(
                sql.Identifier(name), sql.Identifier(schema, table), sql.SQL(expression)
            )
        )


# --- Queries ---------------------------------------------------------------------

# Structured fields only, selected by name. Never the ad body (darba_apraksts, description,
# positionContent, papildus_prasibas, offer) and never the contact person, e-mail or phone.
PAGE_FIELDS = (
    "a.src, a.ad->>'id' AS nva_id, a.ad->>'vakances_nr' AS nva_nr, a.ad->>'profesija' AS nva_title, "
    "a.ad->>'alga_no_lidz' AS nva_salary, a.ad->>'algas_izm_veids' AS nva_pay_kind, a.ad->>'slodze' AS nva_load, "
    "a.ad->>'darba_rezims' AS nva_schedule, a.ad->>'adrese' AS nva_address, "
    "a.ad->>'publicesanas_datums' AS nva_posted, a.ad->>'aktuala_lidz' AS nva_until, "
    "a.ad->>'ir_attalinati_veicams_darbs' AS nva_remote, a.ad->>'ir_daleji_attalinati_veicams_darbs' AS nva_hybrid, "
    "a.ad->>'positionTitle' AS cv_title, a.ad->>'salaryFrom' AS cv_from, a.ad->>'salaryTo' AS cv_to, "
    "a.ad->>'hourlySalary' AS cv_hourly, a.ad->>'townId' AS cv_town, a.ad->>'countryId' AS cv_country, "
    "a.ad->>'workTimes' AS cv_times, a.ad->>'remoteWorkType' AS cv_remote, a.ad->>'publishDate' AS cv_posted, "
    "a.ad->>'expirationDate' AS cv_until, "
    "a.ad->>'title' AS vd_title, a.ad->>'salary' AS vd_salary, a.ad->>'time' AS vd_time, "
    "a.ad->>'location' AS vd_location, a.ad->>'link' AS vd_link, a.ad->>'duedate' AS vd_until, "
    "a.ad->'details'->>'profession' AS ss_title, a.ad->'details'->>'location' AS ss_location, "
    "a.ad->'details'->>'work_days' AS ss_days, a.ad->>'url' AS ss_url, a.ad->>'date' AS ss_posted, "
    "a.ad->'details'->>'employer_status' AS ss_status, a.ad->'details'->>'registration_number' AS ss_reg, "
    "l.isco_code, "
    "l.llm_output::jsonb->>'address_city_municipality_region' AS llm_city, "
    "l.llm_output::jsonb->>'contract_salary_from' AS llm_from, l.llm_output::jsonb->>'contract_salary_to' AS llm_to, "
    "l.llm_output::jsonb->>'contract_salary_currency' AS llm_currency, "
    "l.llm_output::jsonb->>'contract_salary_per_hour' AS llm_hourly"
)  # fmt: skip
PORTAL_QUERY = (
    "SELECT a.src, max(vru.last_seen)::text AS as_of FROM hc.vacancies_raw_unique vru "
    "JOIN hc.vacancies_raw_all a ON a.id = vru.raw_id "
    "WHERE vru.last_seen >= CURRENT_DATE - INTERVAL '30 days' GROUP BY a.src ORDER BY a.src"
)


def page_query(cursor, since, size=PAGE_SIZE):
    """One keyset page of vacancies by CSP id; unlinked ones come back as bare ids so the page can end."""
    cursor, size = int(cursor), int(size)
    methods = ", ".join(str(m) for m in LINK_METHODS)
    return (
        "SELECT vru.id, vru.ad_id, vru.first_seen::text AS first_seen, vru.last_seen::text AS last_seen, "
        f"lk.method AS link_method, lk.nmk, lk.k AS link_count, {PAGE_FIELDS} "
        "FROM (SELECT id, raw_id, ad_id, first_seen, last_seen FROM hc.vacancies_raw_unique "
        f"WHERE id > {cursor} AND last_seen >= DATE '{since.isoformat()}' ORDER BY id LIMIT {size}) vru "
        "LEFT JOIN LATERAL (SELECT b.linking_method AS method, min(b.nmk)::text AS nmk, count(DISTINCT b.nmk) AS k "
        f"FROM hc.vacancies_breg b WHERE b.id = vru.id AND b.linking_method IN ({methods}) AND b.nmk IS NOT NULL "
        "GROUP BY b.linking_method ORDER BY b.linking_method LIMIT 1) lk ON true "
        "LEFT JOIN hc.vacancies_raw_all a ON a.id = vru.raw_id AND lk.nmk IS NOT NULL "
        "LEFT JOIN hc.vacancies_llm_res l ON l.id = vru.id AND l.llm_id = 5 AND lk.nmk IS NOT NULL "
        "ORDER BY vru.id"
    )


# --- State and storage -------------------------------------------------------------


def get_state(conn, key, default):
    row = conn.execute("SELECT value FROM csp_vacancy_state WHERE key=%s", (key,)).fetchone()
    return row[0] if row else default


def set_state(conn, key, value):
    conn.execute(
        """INSERT INTO csp_vacancy_state (key, value, updated_at) VALUES (%s, %s, now())
        ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value, updated_at=EXCLUDED.updated_at""",
        (key, Jsonb(value)),
    )


def upsert(conn, records, fetched_at):
    names = sql.SQL(",").join(map(sql.Identifier, VACANCY_COLUMNS))
    # An ad whose employer was found from its text keeps that attribution; CSP's own link stands for every other ad.
    attributed = "csp_vacancies.via_agency IS NOT NULL OR csp_vacancies.intermediated"

    def assignment(column):
        value = sql.SQL("EXCLUDED.{0}").format(sql.Identifier(column))
        if column in ("company_number", "link_method"):
            value = sql.SQL("CASE WHEN {a} THEN csp_vacancies.{c} ELSE {v} END").format(
                a=sql.SQL(attributed), c=sql.Identifier(column), v=value
            )
        return sql.SQL("{}={}").format(sql.Identifier(column), value)

    changes = sql.SQL(",").join(assignment(c) for c in VACANCY_COLUMNS[1:])
    with conn.cursor() as cursor:
        cursor.executemany(
            sql.SQL(
                "INSERT INTO csp_vacancies ({n}, fetched_at) VALUES ({p}, %s) ON CONFLICT (id) DO UPDATE SET {c}, "
                "fetched_at=EXCLUDED.fetched_at"
            ).format(
                n=names,
                p=sql.SQL(",").join(sql.Placeholder() * len(VACANCY_COLUMNS)),
                c=changes,
            ),
            [(*(r[c] for c in VACANCY_COLUMNS), fetched_at) for r in records],
        )


def store_portals(conn, as_of):
    for portal, newest in as_of.items():
        conn.execute(
            """INSERT INTO csp_vacancy_portals (portal, as_of, updated_at) VALUES (%s, %s, now())
            ON CONFLICT (portal) DO UPDATE SET as_of=EXCLUDED.as_of, updated_at=EXCLUDED.updated_at""",
            (portal, newest),
        )
    return conn.execute(
        """UPDATE csp_vacancies v SET in_latest = (v.last_seen_on >= p.as_of) FROM csp_vacancy_portals p
        WHERE v.portal = p.portal AND v.in_latest IS DISTINCT FROM (v.last_seen_on >= p.as_of)"""
    ).rowcount


def parse_portals(rows):
    as_of = {}
    for row in rows:
        portal, newest = PORTALS.get(int(row["src"])), day(row["as_of"])
        if portal and newest:
            as_of[portal] = newest
    if not as_of:
        raise CspError("CSP reports no recent observation day for any portal")
    return as_of


@dataclass(frozen=True)
class RunTotals:
    """What one completed run did, for the snapshot log."""

    mode: str
    requests: int
    pulled: int
    stored: int
    diagnostics: dict


def log_completed_run(conn, run_totals, as_of, acquired_at):
    """Source row, snapshot log row and per-employer open counts of a completed run."""
    snapshot_on = acquired_at.astimezone(RIGA).date()
    newest = max(as_of.values())
    vacancy_count, open_count, employer_count = conn.execute(
        "SELECT count(*), count(*) FILTER (WHERE in_latest AND NOT intermediated), "
        "count(DISTINCT company_number) FILTER (WHERE in_latest AND NOT intermediated) FROM csp_vacancies"
    ).fetchone()
    labels = {
        "family": "Vakances",
        "portals": sorted(PORTALS.values()),
        "portal_as_of": {portal: value.isoformat() for portal, value in as_of.items()},
        "link": "Reģistrācijas numurs vai precīzs reģistrētais nosaukums (CSP piesaiste)",
    }
    conn.execute(
        '''INSERT INTO csp_vacancy_sources (source_key, title, publisher, dataset_url, endpoint_url, licence_id,
            licence_url, attribution, acquired_at, as_of, row_count, labels)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (source_key) DO UPDATE SET
            title=EXCLUDED.title, publisher=EXCLUDED.publisher, dataset_url=EXCLUDED.dataset_url,
            endpoint_url=EXCLUDED.endpoint_url, licence_id=EXCLUDED.licence_id, licence_url=EXCLUDED.licence_url,
            attribution=EXCLUDED.attribution, acquired_at=EXCLUDED.acquired_at, as_of=EXCLUDED.as_of,
            row_count=EXCLUDED.row_count, labels=EXCLUDED.labels''',
        (SOURCE_KEY, TITLE, PUBLISHER, DATASET_URL, ENDPOINT, LICENCE_ID, LICENCE_URL, ATTRIBUTION, acquired_at,
         newest, vacancy_count, Jsonb(labels)),
    )  # fmt: skip
    snapshot_id = conn.execute(
        '''INSERT INTO csp_vacancy_snapshots (source_key, snapshot_on, acquired_at, as_of, mode, requests, pulled_rows,
            stored_rows, open_count, employer_count, diagnostics) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id''',
        (SOURCE_KEY, snapshot_on, acquired_at, newest, run_totals.mode, run_totals.requests, run_totals.pulled,
         run_totals.stored, open_count, employer_count, Jsonb(run_totals.diagnostics)),
    ).fetchone()[0]  # fmt: skip
    conn.execute(
        """INSERT INTO csp_vacancy_company_counts (snapshot_id, company_number, open_count)
        SELECT %s, company_number, count(*) FROM csp_vacancies WHERE in_latest AND NOT intermediated
        GROUP BY company_number""",
        (snapshot_id,),
    )
    return {
        "snapshot_id": snapshot_id,
        "snapshot_on": snapshot_on.isoformat(),
        "stored": vacancy_count,
        "open": open_count,
        "employers": employer_count,
    }


# --- Run ---------------------------------------------------------------------------


def _load_state(conn, schema, full, newest):
    """The stored pull state (a fresh one for a full or first pull), refusing a source older than the copy."""
    from . import vacancies

    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
        vacancies.ensure_schema(conn, schema)  # creates the CSP tables too
        state = get_state(conn, "pull", {})
        if full or not state:
            state = {"complete": False, "cursor": 0, "started": newest.isoformat()}
        if state.get("as_of") and day(state["as_of"]) > newest:
            raise CspError("CSP data is older than the stored copy; nothing changed")
    return state


def _pull_start(state):
    """(backfill, since, cursor) of this run.

    A first pull can span days, so its ids are re-read from the day it started; later runs overlap by a few days.
    """
    backfill = not state.get("complete")
    since = EARLIEST if backfill else day(state["as_of"]) - timedelta(days=OVERLAP_DAYS)
    cursor = int(state.get("cursor", 0)) if backfill else 0
    return backfill, since, cursor


def _page_records(rows, as_of, reasons):
    """Storable vacancies of one page by ID; the reason for each skipped row is counted."""
    records = {}
    try:
        for row in rows:
            record, reason = normalise(row, as_of)
            if record:
                records.setdefault(record["id"], record)
            else:
                reasons[reason] += 1
    except KeyError as error:
        raise CspError(f"CSP result lacks the field {error}") from None
    return records


def _store_page(conn, records, acquired_at, backfill_state):
    """Store one page and, during a first pull, its cursor (``backfill_state``)."""
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
        if records:
            upsert(conn, list(records.values()), acquired_at)
        if backfill_state is not None:
            set_state(conn, "pull", backfill_state)


def _close_run(conn, result, as_of, state, newest, acquired_at):
    """Mark portal-closed vacancies, log the completed run and store where the next run resumes."""
    backfill = result["mode"] == "backfill"
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
        result["closed"] = store_portals(conn, as_of)
        result["snapshot"] = log_completed_run(
            conn,
            RunTotals(
                mode=result["mode"],
                requests=result["requests"],
                pulled=result["pulled"],
                stored=result["stored"],
                diagnostics=dict(result["skipped"]),
            ),
            as_of,
            acquired_at,
        )
        resume = state["started"] if backfill else newest.isoformat()
        set_state(
            conn,
            "pull",
            {
                "complete": True,
                "cursor": result["cursor"] if backfill else 0,
                "as_of": resume,
            },
        )


def run(
    client,
    conn,
    *,
    size=PAGE_SIZE,
    max_requests=None,
    full=False,
    now=None,
    progress=None,
    schema="public",
):
    """Pull the next stretch of vacancies. Resumable: a first pull walks CSP ids upwards and stores its cursor.

    After the first complete pull a run only fetches vacancies first or last seen since the previous run (one day back).
    ``max_requests`` stops cleanly after that many requests (the next run continues).
    """
    acquired_at = now or datetime.now(UTC)
    client.initialize()
    as_of = parse_portals(client.sql(PORTAL_QUERY))
    newest = max(as_of.values())
    state = _load_state(conn, schema, full, newest)
    backfill, since, cursor = _pull_start(state)
    pulled = stored = 0
    reasons = Counter()
    complete = False
    while max_requests is None or client.requests < max_requests:
        rows = client.sql(page_query(cursor, since, size))
        ids = {int(row["id"]) for row in rows}
        records = _page_records(rows, as_of, reasons)
        pulled += len(ids)
        stored += len(records)
        cursor = max(ids, default=cursor)
        _store_page(conn, records, acquired_at, {**state, "cursor": cursor} if backfill else None)
        if progress:
            progress(
                {"requests": client.requests, "cursor": cursor, "pulled": pulled, "stored": stored}
            )
        if len(ids) < size:
            complete = True
            break
    result = {
        "mode": "backfill" if backfill else "incremental",
        "status": "complete" if complete else "partial",
        "requests": client.requests,
        "pulled": pulled,
        "stored": stored,
        "cursor": cursor,
        "skipped": dict(reasons),
        "portal_as_of": {portal: value.isoformat() for portal, value in as_of.items()},
    }
    if complete:
        _close_run(conn, result, as_of, state, newest, acquired_at)
    return result


def forbidden_fields(query):
    """Names of body or contact fields a query mentions (a guard used by the tests)."""
    return sorted(
        name
        for name in (
            'darba_apraksts', 'papildus_prasibas', 'positionContent', 'description', 'kontaktpers', 'contacts',
            'epasts', 'talrunis', 'offer', 'img_txt',
        )
        if name in query
    )  # fmt: skip
