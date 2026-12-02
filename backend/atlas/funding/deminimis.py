"""De minimis (state aid) register per legal-person recipient (CC0-1.0, publisher: Finanšu ministrija).

Source: the Finance Ministry's de minimis accounting system export, listed on data.gov.lv as
``pieskirtais-de-minimis-atbalsts-latvija``. The register holds aid granted by every provider
(ALTUM, LIAA, LAD, NVA, municipalities, banks, associations ...) in the current and the two preceding
fiscal years and is keyed by the recipient's registration number.

Natural persons never reach the database: the register publishes their personal codes in the same column,
so a row is kept only when that value is shaped like a legal-entity registration number *and* belongs to a
company in the register. Recipient names are not stored; the page shows the register's own name.
Sole traders (IK, IND) carry a person's income, so they are flagged and withheld in company-only mode.
"""

import csv
import hashlib
import io
import re
from collections import Counter
from datetime import date
from decimal import Decimal, InvalidOperation

from sqlalchemy import text

from ..core.db import engine
from ..core.publication import person_publication_enabled, require_publication

HEADER = (
    "assign_date", "person_reg_nr", "person_title", "project_title", "assigner_title", "program_title",
    "assigned_amount", "regul_title", "instrument_title",
)  # fmt: skip
SOURCE_KEY = "fm:deminimis"
LEGAL_ENTITY = re.compile(r"\d{11}")
# Personal codes start with a day (01-31) or the new-format prefix 32; legal-entity numbers start with 0, 4, 5 or 9.
LEGAL_PREFIXES = ("00", "40", "41", "42", "43", "44", "45", "46", "47", "48", "49", "50", "51", "52", "53", "54",
                  "55", "56", "57", "58", "59", "90", "91", "92", "93", "94", "95", "96", "97", "98", "99")  # fmt: skip
SOLE_TRADER_TYPES = ("IK", "IND")
MAX_ITEMS = 300
CHRONOLOGY_ITEMS = 500
# Short names the register's providers are known by (matched on the published name).
SHORT_NAMES = {
    'AS "Attīstības finanšu institūcija Altum"': "ALTUM",
    "Latvijas Investīciju un attīstības aģentūra": "LIAA",
    "Lauku atbalsta dienests": "LAD",
    "Nodarbinātības valsts aģentūra": "NVA",
    "Centrālā finanšu un līgumu aģentūra": "CFLA",
    "Valsts Augu aizsardzības dienests": "VAAD",
}
NOTES = [
    (
        "De minimis atbalsts ir neliels atbalsts uzņēmumam, ko piešķir pēc ES de minimis regulām. "
        "Tas nav pārkāpums, un summa nav uzņēmuma ieņēmumi."
    ),
    (
        "Reģistrs rāda tikai pēdējo gadu atbalstu; vecāki ieraksti avotā nav. Avots nepublicē, līdz kuram "
        "datumam ieraksts tiks rādīts, tāpēc tas šeit nav norādīts."
    ),
    "Aizdevumiem un galvojumiem summa ir atbalsta apmērs (dotācijas ekvivalents), nevis aizdevuma vai galvojuma kopsumma.",
    (
        "Piešķīrēja un programmas nosaukumi ir tādi, kā tos ievadījis atbalsta sniedzējs. "
        "Šie dati neietver atbalstu, kas nav reģistrēts de minimis sistēmā."
    ),
]


def clean_text(value):
    value = re.sub(r"\s+", " ", value or "").strip()
    return value or None


def legal_entity_number(value):
    """The number when it has a legal-entity shape; personal codes (with a dash, or day-prefixed) never do."""
    value = (value or "").strip()
    return (
        value
        if LEGAL_ENTITY.fullmatch(value) and value.startswith(LEGAL_PREFIXES)
        else None
    )


def instrument_label(value):
    """'01 Tiešais maksājums (grants)' -> 'Tiešais maksājums (dotācija)': no list code, Latvian wording."""
    label = re.sub(r"^\d+\s+", "", clean_text(value) or "")
    return label.replace("(grants)", "(dotācija)") or None


def regulation(value):
    """(code, name) of '2023/2831 Vispārējā tautsaimniecība (2023/2831)'; the raw text when it has another shape."""
    value = clean_text(value) or ""
    match = re.fullmatch(r"(\d+/\d{4})\s+(.*?)\s*\(\1\)", value)
    return (match[1], match[2]) if match else (None, value or None)


def listed_until(assigned_on):
    """The importer's original model (grant year plus two), kept only for the stored schema.

    It is not published: the exports of October and December 2026 both still list 2023 grants.
    """
    return date(assigned_on.year + 2, 12, 31)


def parse(body):
    """(records, counters) of the export; every row keeps only fields about the aid itself.

    Raises ValueError for an unexpected header or when more than 1 % of the rows are unreadable.
    """
    reader = csv.reader(io.StringIO(body.decode("utf-8-sig"), newline=""))
    if tuple(next(reader, ())) != HEADER:
        raise ValueError("Unexpected de minimis export header")
    records, counters, seen = [], Counter(), Counter()
    for row in reader:
        if len(row) != len(HEADER):
            counters["unreadable"] += 1
            continue
        raw = dict(zip(HEADER, row, strict=True))
        counters["rows"] += 1
        number = legal_entity_number(raw["person_reg_nr"])
        if number is None:
            counters["dropped_natural_or_unknown_identifier"] += 1
            continue
        try:
            assigned = date.fromisoformat(raw["assign_date"])
            amount = Decimal(raw["assigned_amount"]).quantize(Decimal("0.01"))
        except (ValueError, InvalidOperation):
            counters["unreadable"] += 1
            continue
        institution = clean_text(raw["assigner_title"])
        if not institution:
            counters["unreadable"] += 1
            continue
        code, name = regulation(raw["regul_title"])
        key = "\x1f".join([assigned.isoformat(), number, institution, clean_text(raw["program_title"]) or "",
                           clean_text(raw["project_title"]) or "", clean_text(raw["instrument_title"]) or "",
                           clean_text(raw["regul_title"]) or "", str(amount)])  # fmt: skip
        # Identical lines get a counter suffix: the export gives no record IDs of its own.
        seen[key] += 1
        digest = hashlib.sha256(key.encode()).hexdigest()[:16]
        records.append({
            "id": f"{SOURCE_KEY}:{digest}" + (f"-{seen[key]}" if seen[key] > 1 else ""),
            "source_key": SOURCE_KEY, "company_number": number, "assigned_on": assigned,
            "listed_until": listed_until(assigned), "institution": institution,
            "programme": clean_text(raw["program_title"]), "project": clean_text(raw["project_title"]),
            "amount": amount, "instrument": instrument_label(raw["instrument_title"]),
            "regulation_code": code, "regulation": name,
        })  # fmt: skip
    if counters["unreadable"] > max(5, counters["rows"] * 0.01):
        raise ValueError("Too many unreadable de minimis rows")
    return records, counters


def link(records, companies):
    """Keep the records of registered companies, flagged when the company is a sole trader.

    ``companies`` maps registration number to register type. Returns (kept records, counters).
    """
    kept, counters = [], Counter()
    for record in records:
        kind = companies.get(record["company_number"])
        if kind is None:
            counters["dropped_not_in_register"] += 1
            continue
        kept.append({**record, "sole_trader": kind in SOLE_TRADER_TYPES})
    counters["kept"] = len(kept)
    return kept, counters


# --- Read side ---------------------------------------------------------------------


def tables_available(conn):
    return bool(
        conn.execute(
            text(
                "SELECT to_regclass('deminimis_awards') IS NOT NULL AND to_regclass('deminimis_sources') IS NOT NULL"
            )
        ).scalar()
    )


def _visible(persons=None):
    """Row filter: sole traders are withheld in company-only mode."""
    persons = person_publication_enabled() if persons is None else persons
    return "" if persons else " AND NOT sole_trader"


def aid_count(conn, registration_number):
    """Aid records under this exact number; None when nothing is imported."""
    if not tables_available(conn):
        return None
    return conn.execute(
        text(
            f"SELECT count(*) FROM deminimis_awards WHERE company_number=:reg{_visible()}"
        ),
        {"reg": registration_number},
    ).scalar_one()


def _iso(value):
    return value.isoformat() if value else None


def short_name(institution):
    return SHORT_NAMES.get(institution)


def _item(row):
    return {
        "id": row["id"], "assigned_on": _iso(row["assigned_on"]), "listed_until": None,  # not published by the source
        "institution": row["institution"], "institution_short": short_name(row["institution"]),
        "programme": row["programme"], "project": row["project"], "amount": float(row["amount"]),
        "currency": "EUR", "instrument": row["instrument"], "regulation_code": row["regulation_code"],
        "regulation": row["regulation"],
    }  # fmt: skip


def source_view(conn):
    row = (
        conn.execute(
            text("SELECT * FROM deminimis_sources WHERE source_key=:key"),
            {"key": SOURCE_KEY},
        )
        .mappings()
        .first()
    )
    if row is None:
        return None
    return {
        "key": row["source_key"], "title": row["title"], "publisher": row["publisher"],
        "dataset_url": row["dataset_url"], "resource_url": row["resource_url"], "licence_id": row["licence_id"],
        "source_modified_at": _iso(row["source_modified_at"]), "acquired_at": _iso(row["acquired_at"]),
        "published_at": _iso(row["published_at"]), "row_count": row["row_count"],
        "window_start": _iso(row["window_start"]), "latest_assigned_on": _iso(row["latest_assigned_on"]),
    }  # fmt: skip


def company_rows(conn, registration_number, limit, persons=None):
    """Newest aid records of one company as clean dicts; empty when nothing is imported."""
    if not tables_available(conn):
        return []
    rows = conn.execute(
        text(f"""SELECT * FROM deminimis_awards WHERE company_number=:reg{_visible(persons)}
            ORDER BY assigned_on DESC, amount DESC, id LIMIT :limit"""),
        {"reg": registration_number, "limit": limit},
    ).mappings()
    return [_item(r) for r in rows]


def company_aid(registration_number):
    """De minimis aid under one exact registration number, as clean JSON with provenance."""
    require_publication()
    empty = {
        "available": False, "registration_number": registration_number, "total": 0, "amount": 0,
        "first_assigned_on": None, "latest_assigned_on": None, "years": [], "institutions": [], "items": [],
        "source": None, "notes": NOTES,
    }  # fmt: skip
    visible, params = _visible(), {"reg": registration_number}
    with engine().connect() as conn:
        if not tables_available(conn):
            return empty
        source = source_view(conn)
        years = conn.execute(
            text(f"""SELECT extract(year FROM assigned_on)::int AS year, count(*) AS records, sum(amount) AS amount
                FROM deminimis_awards WHERE company_number=:reg{visible} GROUP BY 1 ORDER BY 1"""),
            params,
        ).mappings().all()  # fmt: skip
        grouped = conn.execute(
            text(f"""SELECT institution, programme, count(*) AS records, sum(amount) AS amount, min(assigned_on) AS first,
                max(assigned_on) AS latest
                FROM deminimis_awards WHERE company_number=:reg{visible} GROUP BY 1, 2
                ORDER BY sum(amount) DESC, 1, 2"""),
            params,
        ).mappings().all()  # fmt: skip
        items = company_rows(conn, registration_number, MAX_ITEMS)
    institutions = {}
    for row in grouped:
        entry = institutions.setdefault(
            row["institution"],
            {"institution": row["institution"], "institution_short": short_name(row["institution"]),
             "records": 0, "amount": 0.0, "latest_assigned_on": None, "programmes": []},
        )  # fmt: skip
        entry["records"] += row["records"]
        entry["amount"] += float(row["amount"])
        entry["latest_assigned_on"] = max(
            filter(None, (entry["latest_assigned_on"], _iso(row["latest"])))
        )
        entry["programmes"].append(
            {
                "programme": row["programme"],
                "records": row["records"],
                "amount": float(row["amount"]),
            }
        )
    ordered = sorted(
        institutions.values(), key=lambda e: (-e["amount"], e["institution"])
    )
    total = sum(y["records"] for y in years)
    return {
        "available": True, "registration_number": registration_number, "total": total,
        "amount": sum(float(y["amount"]) for y in years),
        "first_assigned_on": _iso(min((r["first"] for r in grouped), default=None)),
        "latest_assigned_on": _iso(max((r["latest"] for r in grouped), default=None)),
        "years": [{"year": y["year"], "records": y["records"], "amount": float(y["amount"])} for y in years],
        "institutions": ordered, "items": items, "source": source, "notes": NOTES,
    }  # fmt: skip


def batch_summary(conn, numbers):
    """({number: aid summary}, source view) for screening; the source is None when nothing is imported."""
    if not numbers or not tables_available(conn):
        return {}, None
    rows = conn.execute(
        text(f"""SELECT company_number, count(*) AS records, sum(amount) AS amount, max(assigned_on) AS latest,
            array_agg(DISTINCT institution ORDER BY institution) AS institutions
            FROM deminimis_awards WHERE company_number=ANY(CAST(:numbers AS text[])){_visible()}
            GROUP BY 1"""),
        {"numbers": list(numbers)},
    ).mappings()
    summaries = {
        r["company_number"]: {
            "records": r["records"], "amount_eur": float(r["amount"]), "latest_on": _iso(r["latest"]),
            "institutions": [short_name(i) or i for i in r["institutions"]],
        }
        for r in rows
    }  # fmt: skip
    return summaries, source_view(conn)
