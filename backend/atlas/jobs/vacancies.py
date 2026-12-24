"""Vacancy storage, snapshot log and company reads (sources: ``atlas.jobs.nva_vacancies``, ``atlas.jobs.csp_vacancies``).

Each import replaces nothing: a vacancy is upserted under its stable source ID
(``nva:vacancies:<vacancy number>``) with ``first_seen_on`` / ``last_seen_on``;
vacancies absent from the newest file keep their row with ``in_latest = false``
and ``closed_on`` (the first import that no longer listed them, which can mean
filled, withdrawn or expired). Every import also appends to ``vacancy_snapshots``
and stores the open count per employer in ``vacancy_company_counts``, so the
monthly open-vacancy history and later change events can be derived without
re-reading old files.

Rows hold employer registration numbers only, never people. The company read side merges these NVA open data
rows with the CSP rows (``csp_vacancies``, CC BY 4.0), showing an NVA vacancy once when both list it.
"""

from collections import Counter
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from psycopg import sql
from psycopg.types.json import Jsonb
from sqlalchemy import text

from ..companies.register_facts import source_view
from ..core.db import engine
from ..core.publication import require_publication
from ..registers.licences import (
    MAX_DROP,
    SOURCE_COLUMNS,
    SOURCE_DEFINITION,
    LicenceSnapshotError,
    create_tables,
)
from . import csp_vacancies
from .nva_vacancies import SOURCE_KEY

LOCK = 621917
MAX_ITEMS = 200
RIGA = ZoneInfo("Europe/Riga")

VACANCY_COLUMNS = (
    'id', 'source_key', 'record_number', 'company_number', 'title', 'category', 'salary_from', 'salary_to',
    'salary_unit', 'workload', 'schedule', 'hours_per_week', 'location', 'posted_on', 'updated_on',
    'valid_until', 'url',
)  # fmt: skip
TABLE_DEFINITIONS = {
    "vacancy_sources": f"source_key text PRIMARY KEY, {SOURCE_DEFINITION}",
    # Append-only: one row per import with the file's provenance and totals.
    "vacancy_snapshots": f"""id bigserial PRIMARY KEY, source_key text NOT NULL, {SOURCE_DEFINITION},
        snapshot_on date NOT NULL, open_count integer NOT NULL, employer_count integer NOT NULL""",
    "vacancies": """id text PRIMARY KEY,
        source_key text NOT NULL REFERENCES vacancy_sources (source_key),
        record_number text NOT NULL, company_number text NOT NULL, title text NOT NULL, category text,
        salary_from numeric, salary_to numeric, salary_unit text CHECK (salary_unit IN ('month', 'hour')),
        workload text, schedule text, hours_per_week numeric, location text,
        posted_on date, updated_on date, valid_until date, url text,
        first_seen_on date NOT NULL, last_seen_on date NOT NULL, closed_on date, in_latest boolean NOT NULL,
        UNIQUE (source_key, record_number)""",
    "vacancy_company_counts": """snapshot_id bigint NOT NULL REFERENCES vacancy_snapshots (id),
        company_number text NOT NULL, open_count integer NOT NULL, PRIMARY KEY (snapshot_id, company_number)""",
}
INDEXES = (
    ("vacancies_company_idx", "vacancies", "(company_number) WHERE in_latest"),
    ("vacancies_company_all_idx", "vacancies", "(company_number, first_seen_on)"),
    ("vacancy_snapshots_source_idx", "vacancy_snapshots", "(source_key, snapshot_on)"),
)

NOTES = [
    (
        "Dati: NVA atvērto datu kopa «Vakances» (CC0), ko NVA atjauno katru dienu. Tajā ir tikai tās vakances, "
        "kas publicētas NVA portālā; tā nav visu Latvijas darba piedāvājumu apkopojums."
    ),
    (
        "Alga ir norādīta tā, kā to publicējusi NVA; datu kopā nav norādīts, vai tā ir bruto. Summas līdz 100 € "
        "uzskatītas par stundas likmi."
    ),
    (
        "Izsludināšanas datums noteikts pēc vakances numura; vakances skaits pa mēnešiem sākas ar mūsu pirmo "
        "datu kopijas iegūšanas dienu."
    ),
]


class VacancySnapshotError(LicenceSnapshotError):
    """A snapshot that must not replace the published one."""


def ensure_schema(conn, schema="public"):
    create_tables(conn, schema, TABLE_DEFINITIONS, INDEXES)
    csp_vacancies.ensure_schema(
        conn, schema
    )  # empty until atlas.jobs.import_csp_vacancies runs; keeps joins valid


def validate_snapshot(snapshot):
    """Structural checks before any database work; raises VacancySnapshotError."""
    sources, records = snapshot["sources"], snapshot["vacancies"]
    if [source["source_key"] for source in sources] != [SOURCE_KEY]:
        raise VacancySnapshotError("Snapshot must contain exactly the NVA vacancies source")
    if not records:
        raise VacancySnapshotError("Empty vacancies publication")
    ids = set()
    for record in records:
        if (
            record["source_key"] != SOURCE_KEY
            or record["id"] != f"{SOURCE_KEY}:{record['record_number']}"
        ):
            raise VacancySnapshotError("Misplaced vacancy ID")
        if record["id"] in ids:
            raise VacancySnapshotError("Duplicate vacancy ID")
        ids.add(record["id"])
    if sources[0]["row_count"] != len(records):
        raise VacancySnapshotError("Source row count does not match its records")
    return len(records)


def publish(conn, snapshot, *, allow_drop=False, schema="public"):
    """Record one import: upsert vacancies, close the missing ones, append the snapshot log."""
    count = validate_snapshot(snapshot)
    source = snapshot["sources"][0]
    published_at = datetime.now(UTC)
    snapshot_on = published_at.astimezone(RIGA).date()
    per_company = Counter(record["company_number"] for record in snapshot["vacancies"])
    vacancies = sql.Identifier(schema, "vacancies")
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
        ensure_schema(conn, schema)
        sources_table = sql.Identifier(schema, "vacancy_sources")
        previous = conn.execute(
            sql.SQL("SELECT row_count FROM {} WHERE source_key=%s").format(sources_table),
            (SOURCE_KEY,),
        ).fetchone()
        if previous and not allow_drop and count < previous[0] * MAX_DROP:
            raise VacancySnapshotError(
                f"{count} vacancies against {previous[0]} previously published"
            )
        columns = sql.SQL(",").join(map(sql.Identifier, SOURCE_COLUMNS))
        placeholders = sql.SQL(",").join(sql.Placeholder() * len(SOURCE_COLUMNS))
        updates = sql.SQL(",").join(
            sql.SQL("{0}=EXCLUDED.{0}").format(sql.Identifier(c)) for c in SOURCE_COLUMNS[1:]
        )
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
            ).format(sources_table, columns, placeholders, updates),
            values,
        )
        snapshot_id = conn.execute(
            sql.SQL(
                "INSERT INTO {} ({},snapshot_on,open_count,employer_count) VALUES ({},%s,%s,%s) RETURNING id"
            ).format(sql.Identifier(schema, "vacancy_snapshots"), columns, placeholders),
            (*values, snapshot_on, count, len(per_company)),
        ).fetchone()[0]
        names = sql.SQL(",").join(map(sql.Identifier, VACANCY_COLUMNS))
        changes = sql.SQL(",").join(
            sql.SQL("{0}=EXCLUDED.{0}").format(sql.Identifier(c)) for c in VACANCY_COLUMNS[1:]
        )
        with conn.cursor() as cursor:
            cursor.executemany(
                sql.SQL(
                    """INSERT INTO {t} ({n},first_seen_on,last_seen_on,closed_on,in_latest)
                    VALUES ({p},%s,%s,NULL,true) ON CONFLICT (id) DO UPDATE SET {c},
                    last_seen_on=EXCLUDED.last_seen_on,closed_on=NULL,in_latest=true"""
                ).format(
                    t=vacancies,
                    n=names,
                    p=sql.SQL(",").join(sql.Placeholder() * len(VACANCY_COLUMNS)),
                    c=changes,
                ),
                [
                    (*(r[c] for c in VACANCY_COLUMNS), snapshot_on, snapshot_on)
                    for r in snapshot["vacancies"]
                ],
            )
        closed = conn.execute(
            sql.SQL(
                "UPDATE {} SET in_latest=false,closed_on=%s WHERE source_key=%s AND in_latest AND id<>ALL(%s)"
            ).format(vacancies),
            (snapshot_on, SOURCE_KEY, [r["id"] for r in snapshot["vacancies"]]),
        ).rowcount
        conn.cursor().executemany(
            sql.SQL(
                "INSERT INTO {} (snapshot_id,company_number,open_count) VALUES (%s,%s,%s)"
            ).format(sql.Identifier(schema, "vacancy_company_counts")),
            [(snapshot_id, company, n) for company, n in per_company.items()],
        )
        conn.execute(sql.SQL("ANALYZE {}").format(vacancies))
    return {
        "published_at": published_at.isoformat(),
        "snapshot_id": snapshot_id,
        "snapshot_on": snapshot_on.isoformat(),
        "open_vacancies": count,
        "employers": len(per_company),
        "closed_since_previous": closed,
        "previous_rows": previous[0] if previous else None,
    }


# --- Read side -----------------------------------------------------------------

_OPEN = "v.in_latest AND (v.valid_until IS NULL OR v.valid_until >= (now() AT TIME ZONE 'Europe/Riga')::date)"
# One NVA vacancy listed by both sources is shown once, from the official open data file.
_CSP_OPEN = f"""{_OPEN}
    AND NOT (v.portal = 'nva.gov.lv' AND v.nva_number IS NOT NULL AND EXISTS (
        SELECT 1 FROM vacancies n WHERE n.source_key = '{SOURCE_KEY}' AND n.record_number = v.nva_number))"""
_ITEM_COLUMNS = (
    'id, record_number, title, category, salary_from, salary_to, salary_unit, salary_basis, workload, schedule, '
    'remote, hours_per_week, location, posted_on, updated_on, valid_until, url, first_seen_on, source, portal, '
    'link_method, via_agency, via_label'
)  # fmt: skip
_NVA_SELECT = (
    'SELECT v.id, v.record_number, v.title, v.category, v.salary_from, v.salary_to, v.salary_unit, '
    'NULL::text AS salary_basis, v.workload, v.schedule, NULL::text AS remote, v.hours_per_week, v.location, '
    'v.posted_on, v.updated_on, v.valid_until, v.url, v.first_seen_on, v.source_key AS source, '
    "'nva.gov.lv' AS portal, NULL::smallint AS link_method, NULL::text AS via_agency, NULL::text AS via_label "
    'FROM vacancies v WHERE v.company_number = :reg AND ' + _OPEN
)  # fmt: skip
_CSP_SELECT = (
    'SELECT v.id, v.record_number, v.title, NULL::text AS category, v.salary_from, v.salary_to, v.salary_unit, '
    'v.salary_basis, v.workload, v.schedule, v.remote, NULL::numeric AS hours_per_week, v.location, v.posted_on, '
    'NULL::date AS updated_on, v.valid_until, v.url, v.first_seen_on, v.source_key AS source, v.portal, '
    'v.link_method, v.via_agency, v.via_label FROM csp_vacancies v WHERE v.company_number = :reg AND '
)  # fmt: skip
HISTORY_START = "2025-08-01"  # CSP began collecting on 6 August 2025


def tables_available(conn):
    """(NVA open data tables, CSP tables) that exist."""
    nva, csp = conn.execute(
        text(
            "SELECT to_regclass('vacancies') IS NOT NULL AND to_regclass('vacancy_company_counts') IS NOT NULL, "
            "to_regclass('csp_vacancies') IS NOT NULL"
        )
    ).one()
    return bool(nva), bool(csp)


def _open_union(nva, csp, intermediated=False):
    """Open ads of one employer. Agency ads without a known client (``intermediated``) are never counted with them."""
    parts = []
    if nva and not intermediated:
        parts.append(_NVA_SELECT)
    if csp:
        flag = "" if intermediated else "NOT "
        parts.append(_CSP_SELECT + f"{flag}v.intermediated AND " + (_CSP_OPEN if nva else _OPEN))
    return " UNION ALL ".join(parts)


def item_view(row):
    item = dict(row)
    for key in ("posted_on", "updated_on", "valid_until", "first_seen_on"):
        item[key] = item[key].isoformat() if item[key] else None
    for key in ("salary_from", "salary_to", "hours_per_week"):
        item[key] = float(item[key]) if item[key] is not None else None
    return item


def open_count(conn, registration_number):
    """Currently open vacancies under this exact number; None when nothing is imported."""
    nva, csp = tables_available(conn)
    if not (nva or csp):
        return None
    return conn.execute(
        text(f"SELECT count(*) FROM ({_open_union(nva, csp)}) u"), {"reg": registration_number}
    ).scalar_one()


def ever_listed(conn, registration_number):
    """True when this employer has ever had a vacancy in an imported source (open or closed)."""
    nva, csp = tables_available(conn)
    checks = []
    if nva:
        checks.append("EXISTS (SELECT 1 FROM vacancies WHERE company_number = :reg)")
    if csp:
        checks.append("EXISTS (SELECT 1 FROM csp_vacancies WHERE company_number = :reg)")
    if not checks:
        return False
    return bool(
        conn.execute(text("SELECT " + " OR ".join(checks)), {"reg": registration_number}).scalar()
    )


def snapshot_history(conn, registration_number):
    """Open NVA vacancies at the last import of each month (our own copies of the open data file)."""
    rows = conn.execute(
        text(
            """WITH last AS (SELECT DISTINCT ON (date_trunc('month', snapshot_on)) id, snapshot_on
                FROM vacancy_snapshots WHERE source_key=:source
                ORDER BY date_trunc('month', snapshot_on), id DESC)
            SELECT to_char(l.snapshot_on,'YYYY-MM') AS month, l.snapshot_on, coalesce(c.open_count,0) AS open_vacancies
            FROM last l LEFT JOIN vacancy_company_counts c
                ON c.snapshot_id=l.id AND c.company_number=:reg ORDER BY l.snapshot_on"""
        ),
        {"source": SOURCE_KEY, "reg": registration_number},
    ).mappings()
    return [{**row, "snapshot_on": row["snapshot_on"].isoformat()} for row in rows]


def csp_history(conn, registration_number):
    """Ads of this employer that were visible on each month's last observation day, since August 2025."""
    rows = conn.execute(
        text(
            """WITH s AS (SELECT as_of FROM csp_vacancy_sources WHERE source_key=:source),
            m AS (SELECT d::date AS start, least((d + interval '1 month' - interval '1 day')::date,
                    (SELECT as_of FROM s)) AS at
                FROM generate_series(CAST(:start AS date), (SELECT as_of FROM s), interval '1 month') d)
            SELECT to_char(m.start, 'YYYY-MM') AS month, m.at AS snapshot_on, count(v.id) AS open_vacancies
            FROM m LEFT JOIN csp_vacancies v ON v.company_number=:reg AND NOT v.intermediated
                AND v.first_seen_on <= m.at AND v.last_seen_on >= m.at
            GROUP BY m.start, m.at ORDER BY m.start"""
        ),
        {"source": csp_vacancies.SOURCE_KEY, "start": HISTORY_START, "reg": registration_number},
    ).mappings()
    return [{**row, "snapshot_on": row["snapshot_on"].isoformat()} for row in rows]


def monthly_history(conn, registration_number):
    """Open vacancies per month: CSP's observations when it has any for the employer, else our NVA copies.

    Empty unless the employer ever had a vacancy.
    """
    nva, csp = tables_available(conn)
    history = csp_history(conn, registration_number) if csp else []
    if not any(point["open_vacancies"] for point in history) and nva:
        history = snapshot_history(conn, registration_number)
    return history if any(point["open_vacancies"] for point in history) else []


def catalogue(conn):
    """The vacancy sources in the snapshot source shape, for the sources page."""
    out = []
    if conn.execute(text("SELECT to_regclass('vacancy_sources')")).scalar():
        out += [
            {
                "name": row["source_key"],
                "url": row["dataset_url"],
                "observed_at": (row["source_modified_at"] or row["acquired_at"]).isoformat(),
                "description": f"{row['publisher']} · {row['licence_id']} · kopija iegūta "
                f"{row['acquired_at'].date().isoformat()}",
            }
            for row in conn.execute(
                text("SELECT * FROM vacancy_sources ORDER BY source_key")
            ).mappings()
        ]
    if conn.execute(text("SELECT to_regclass('csp_vacancy_sources')")).scalar():
        out += [
            {
                "name": row["source_key"],
                "url": row["dataset_url"],
                "observed_at": row["acquired_at"].isoformat(),
                "description": f"{row['publisher']} · {row['licence_id']} · dati uz {row['as_of'].isoformat()}",
            }
            for row in conn.execute(text("SELECT * FROM csp_vacancy_sources")).mappings()
        ]
    return out


def csp_source_view(row):
    return {
        "key": row["source_key"],
        "title": row["title"],
        "publisher": row["publisher"],
        "dataset_url": row["dataset_url"],
        "licence_id": row["licence_id"],
        "licence_url": row["licence_url"],
        "attribution": row["attribution"],
        "source_modified_at": row["as_of"].isoformat(),
        "acquired_at": row["acquired_at"].isoformat(),
        "row_count": row["row_count"],
    }


def notes(nva, csp):
    out = []
    if csp:
        out.append(
            "Dati: Centrālās statistikas pārvaldes (CSP) vakanču datubāze (CC BY 4.0), kurā CSP katru dienu apkopo "
            "sludinājumus no nva.gov.lv, cv.lv, visidarbi.lv un ss.lv (kopš 2025. gada augusta), un NVA atvērto datu "
            "kopa «Vakances» (CC0, valsts sektors). NVA vakanci, kas ir abos avotos, rādām vienu reizi."
        )
        out.append(
            "Uzņēmums piesaistīts pēc CSP piesaistes (reģistrācijas numurs vai precīzs reģistrētais nosaukums), pēc "
            "sludinājumā norādītā nosaukuma, ko vienoti salīdzinām ar reģistra, bijušajiem, mājaslapu un zīmolu "
            "nosaukumiem, vai, ja sludinājumu ievietojis personāla atlases starpnieks, pēc sludinājuma teksta, kurā "
            "nosaukts klients (to apstiprina lokāls lēmumu modelis; sludinājuma tekstu neglabājam un nerādām). "
            "Šādus sludinājumus atzīmējam «caur …». Starpnieku sludinājumi, kuros klients nav nosaukts, ir "
            "atsevišķā grupā un uzņēmuma vakanču skaitā nav ieskaitīti. No CSP datiem izvēlēti un normalizēti tikai "
            "strukturētie lauki; kontaktpersonu datus neuzglabājam un nerādām."
        )
        out.append(
            "Skaitīti sludinājumi: viena vakance var būt izlikta vairākos portālos, un tad tā ir ieskaitīta katrā. "
            "Alga ir tāda, kā to norādījis portāls (vai CSP iegūta no sludinājuma); summas līdz 100 € uzskatītas par "
            "stundas likmi, ja nav norādīts citādi."
        )
        out.append(
            "Vakanču skaits pa mēnešiem: sludinājumi, kas bija redzami portālā mēneša pēdējā CSP novērošanas dienā "
            "(CSP vāc datus kopš 2025. gada augusta)."
        )
    else:
        out += NOTES
    return out


def brokered_ads(conn, nva, csp, params):
    """Open ads this agency posted for clients it could not name: shown apart, not part of its hiring."""
    if not csp:
        return {"count": 0, "items": []}
    union = _open_union(nva, csp, intermediated=True)
    count = conn.execute(text(f"SELECT count(*) FROM ({union}) u"), params).scalar_one()
    rows = conn.execute(
        text(
            f"""SELECT {_ITEM_COLUMNS} FROM ({union}) u
            ORDER BY coalesce(u.posted_on, u.first_seen_on) DESC, u.record_number LIMIT :limit"""
        ),
        {**params, "limit": MAX_ITEMS},
    ).mappings()
    return {"count": count, "items": [item_view(row) for row in rows]}


def build_company_vacancies(conn, registration_number):
    nva, csp = tables_available(conn)
    result = {
        "available": False,
        "registration_number": registration_number,
        "open_count": 0,
        "items": [],
        "intermediated": {"count": 0, "items": []},
        "history": [],
        "sources": [],
        "notes": notes(nva, csp),
    }
    if not (nva or csp):
        return result
    union = _open_union(nva, csp)
    params = {"reg": registration_number}
    total = conn.execute(text(f"SELECT count(*) FROM ({union}) u"), params).scalar_one()
    rows = conn.execute(
        text(
            f"""SELECT {_ITEM_COLUMNS} FROM ({union}) u
            ORDER BY coalesce(u.posted_on, u.first_seen_on) DESC, u.record_number LIMIT :limit"""
        ),
        {**params, "limit": MAX_ITEMS},
    ).mappings()
    items = [item_view(row) for row in rows]
    brokered = brokered_ads(conn, nva, csp, params)
    sources, dates = [], []
    if nva:
        sources += [
            source_view(row)
            for row in conn.execute(
                text("SELECT * FROM vacancy_sources ORDER BY source_key")
            ).mappings()
        ]
        dates.append(
            conn.execute(
                text("SELECT max(snapshot_on) FROM vacancy_snapshots WHERE source_key=:s"),
                {"s": SOURCE_KEY},
            ).scalar()
        )
    if csp:
        sources += [
            csp_source_view(row)
            for row in conn.execute(text("SELECT * FROM csp_vacancy_sources")).mappings()
        ]
        dates.append(conn.execute(text("SELECT max(as_of) FROM csp_vacancy_sources")).scalar())
    as_of = max((d for d in dates if d), default=None)
    return {
        **result,
        "available": True,
        "open_count": total,
        "items": items,
        "intermediated": brokered,
        "history": monthly_history(conn, registration_number),
        "as_of": as_of.isoformat() if as_of else None,
        "sources": sources,
    }


def company_vacancies(registration_number):
    require_publication()
    with engine().connect() as conn:
        return build_company_vacancies(conn, registration_number)
