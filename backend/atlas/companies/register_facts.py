"""Official register facts about companies: supervisory decisions, lists and statuses.

Facts are stored by ``atlas.companies.publish_register_facts``, keyed on an exact
Latvian legal-entity registration number; natural persons are never stored.
``in_latest`` marks the rows of the newest publication of an accumulating list.

A listed fact states only that an authority published it on that date. It is
not a verdict about the company.
"""

from sqlalchemy import text

from ..core.db import engine
from ..core.publication import require_publication

FACT_COLUMNS = (
    'id', 'source_key', 'register', 'family', 'record_number', 'company_number', 'subject_name', 'role',
    'event_on', 'start_on', 'end_on', 'status', 'status_label', 'title', 'amount', 'currency', 'url',
    'details', 'in_latest',
)  # fmt: skip
NOTES = [
    (
        "Ieraksts nozīmē tikai to, ka iestāde to publicējusi savā atvērto datu kopā norādītajā datumā. "
        "Tas nav Salikuma vērtējums par uzņēmumu."
    ),
    (
        "Ieraksti sasaistīti ar uzņēmumu tikai pēc precīza reģistrācijas numura (IUB sūdzībās — pēc "
        "precīza, viennozīmīga nosaukuma). Fiziskas personas netiek rādītas."
    ),
    (
        "Ieraksta neesamība nenozīmē, ka lēmumu, sūdzību vai statusa izmaiņu nav bijis: datu kopās ir tikai "
        "iestāžu publicētie ieraksti un periodi."
    ),
]
# Families shown on the overview (highlights, wage card, statuses): small by nature.
OVERVIEW_FAMILIES = (
    "min_wage",
    "blacklist",
    "decisions",
    "commitments",
    "public_benefit",
    "interest_representatives",
)
MAX_ITEMS = 200
_DATE_FIELDS = ("event_on", "start_on", "end_on")
_ITEM_COLUMNS = ", ".join(c for c in FACT_COLUMNS if c not in ("register", "company_number"))
_ORDER = "in_latest DESC, coalesce(event_on, start_on) DESC NULLS LAST, id"


def tables_available(conn):
    return bool(
        conn.execute(
            text(
                "SELECT to_regclass('register_facts') IS NOT NULL AND to_regclass('register_fact_sources') IS NOT NULL"
            )
        ).scalar()
    )


def source_view(row):
    return {
        "key": row["source_key"],
        "register": row["register"],
        "family": row["family"],
        "title": row["title"],
        "publisher": row["publisher"],
        "dataset_url": row["dataset_url"],
        "licence_id": row["licence_id"],
        "source_modified_at": row["source_modified_at"].isoformat()
        if row["source_modified_at"]
        else None,
        "acquired_at": row["acquired_at"].isoformat(),
        "published_at": row["published_at"].isoformat(),
        "row_count": row["row_count"],
        "labels": row["labels"],
    }


def item_view(row):
    item = dict(row)
    for key in _DATE_FIELDS:
        item[key] = item[key].isoformat() if item[key] else None
    if item["amount"] is not None:
        item["amount"] = float(item["amount"])
    item["source"] = item.pop("source_key")
    return item


def sources(conn):
    return [
        source_view(row)
        for row in conn.execute(
            text("SELECT * FROM register_fact_sources ORDER BY register, source_key")
        ).mappings()
    ]


def company_facts(conn, registration_number, families=None):
    """Item views for one company, newest first, at most MAX_ITEMS per family."""
    rows = conn.execute(
        text(
            f"""SELECT {_ITEM_COLUMNS} FROM (
                SELECT *, row_number() OVER (PARTITION BY family ORDER BY {_ORDER}) AS position
                FROM register_facts WHERE company_number=:reg
                    AND (CAST(:families AS text[]) IS NULL OR family=ANY(CAST(:families AS text[])))) ranked
            WHERE position<=:limit ORDER BY {_ORDER}"""
        ),
        {
            "reg": registration_number,
            "families": list(families) if families else None,
            "limit": MAX_ITEMS,
        },
    ).mappings()
    return [item_view(row) for row in rows]


def family_counts(conn, registration_number):
    return dict(
        conn.execute(
            text(
                "SELECT family,count(*) FROM register_facts WHERE company_number=:reg GROUP BY family"
            ),
            {"reg": registration_number},
        ).all()
    )


def overview(conn, registration_number):
    """Small overview payload: counts per family and the overview families' items."""
    if not tables_available(conn):
        return {"available": False, "counts": {}, "items": [], "sources": []}
    counts = family_counts(conn, registration_number)
    items = company_facts(conn, registration_number, OVERVIEW_FAMILIES) if counts else []
    used = {item["source"] for item in items}
    return {
        "available": True,
        "counts": counts,
        "items": items,
        "sources": [source for source in sources(conn) if source["key"] in used],
    }


def company_records(registration_number):
    require_publication()
    empty = {
        "available": False,
        "registration_number": registration_number,
        "counts": {},
        "items": [],
        "sources": [],
        "notes": NOTES,
    }
    with engine().connect() as conn:
        if not tables_available(conn):
            return empty
        counts = family_counts(conn, registration_number)
        items = company_facts(conn, registration_number) if counts else []
        return {
            **empty,
            "available": True,
            "counts": counts,
            "items": items,
            "sources": sources(conn),
        }


def catalogue(conn):
    """Register-fact and licence sources in the snapshot source shape, for the sources page."""
    entries = []
    for table in ("register_fact_sources", "licence_sources"):
        if not conn.execute(text("SELECT to_regclass(:t)"), {"t": table}).scalar():
            continue
        entries += [
            {
                "name": row["source_key"],
                "url": row["dataset_url"],
                "observed_at": (row["source_modified_at"] or row["acquired_at"]).isoformat(),
                "description": f"{row['publisher']} · {row['licence_id']} · kopija iegūta "
                f"{row['acquired_at'].date().isoformat()}",
            }
            for row in conn.execute(text(f"SELECT * FROM {table} ORDER BY source_key")).mappings()
        ]
    return entries
