"""Sanctions-list storage, atomic per-list publication and screening.

Entries from ``atlas.sanctions_lists`` are stored per list with their match keys:

* ``r:<LV number>`` — a Latvian registration number published by the list
  ("atbilst identifikators");
* ``u:<LV number>`` — the UR sanctions-risk dataset's own link between a
  sanctioned subject and the company in which it holds a role;
* ``e:<name>`` / ``p:<name>`` — a normalized entity / person name or alias.

Names are folded (diacritics, case, punctuation), common Latvian/Russian
transliteration variants are unified (š/sh, ž/zh, h/kh, j/y, ks/x, -ejs/-ey,
Latvian nominative -s) and the tokens sorted, so "Testovs Sergejs" and
"Sergey TESTOV" share a key. A person key needs at least two name tokens; a
list name that also carries a patronymic gets a second, weaker key without
it. Low-quality/weak aliases are never matched. Short entity names
(``MIN_ENTITY_LETTERS``) are not matched at all.

A name match is a candidate for review, never a finding, and is shown only
with corroboration (``assess``): an organisation entry with a Latvian
connection and no conflicting Latvian registration number, or a person whose
date of birth (month/year) agrees with the date part of the masked personal
code held in the private identity evidence. The code itself is never output.
Uncorroborated candidates are only counted.
"""

import json
import re
import unicodedata
from collections import defaultdict
from datetime import UTC, datetime

from psycopg import sql
from psycopg.types.json import Jsonb
from sqlalchemy import text

from .db import engine
from .domain import search_text
from .publication import person_publication_enabled, require_publication
from .registration_numbers import legal_entity_number_from
from .sanctions_lists import SOURCES, lv_numbers

LOCK = 621931
MAX_DROP = 0.5
MIN_ENTITY_LETTERS = 5
LATIN = re.compile(r"[a-z0-9 ]*")
EXTRA_LETTERS = str.maketrans(
    {
        "ø": "o",
        "æ": "ae",
        "œ": "oe",
        "ß": "ss",
        "ł": "l",
        "đ": "d",
        "ð": "d",
        "ı": "i",
        "þ": "th",
    }
)
TRANSLITERATION = (
    ('shch', 'sc'), ('sch', 's'), ('tch', 'c'), ('kh', 'h'), ('zh', 'z'), ('sh', 's'), ('ch', 'c'),
    ('ts', 'c'), ('tz', 'c'), ('ph', 'f'), ('x', 'ks'), ('w', 'v'), ('q', 'k'),
    ('yu', 'ju'), ('ya', 'ja'), ('yo', 'jo'), ('ye', 'je'), ('y', 'j'),
)  # fmt: skip
PATRONYMIC = re.compile(r"(?:ov|ev|av|iv)(?:ic|na)$")
# Legal-form words (folded) dropped from organisation names before comparison.
LEGAL_FORM_WORDS = frozenset(
    [
        "sia",
        "as",
        "ik",
        "zs",
        "ks",
        "ps",
        "kb",
        "vsia",
        "vas",
        "psia",
        "sabiedriba",
        "ar",
        "ierobezotu",
        "atbildibu",
        "akciju",
        "individualais",
        "komersants",
        "uznemums",
        "zemnieku",
        "saimnieciba",
        "komanditsabiedriba",
        "pilnsabiedriba",
        "kooperativa",
        "biedriba",
        "nodibinajums",
        "fonds",
        "arvalsts",
        "komersanta",
        "filiale",
        "parstavnieciba",
        "ltd",
        "limited",
        "llc",
        "llp",
        "lp",
        "inc",
        "incorporated",
        "corp",
        "corporation",
        "co",
        "company",
        "plc",
        "gmbh",
        "ag",
        "sa",
        "sarl",
        "sas",
        "srl",
        "spa",
        "bv",
        "nv",
        "oy",
        "oyj",
        "ab",
        "aps",
        "uab",
        "ou",
        "tov",
        "pp",
        "ooo",
        "oao",
        "zao",
        "pao",
        "ao",
        "jsc",
        "ojsc",
        "cjsc",
        "pjsc",
        "fze",
        "fzco",
        "fzc",
        "fz",
        "dmcc",
        "sro",
        "doo",
        "ead",
        "eood",
        "kft",
        "zrt",
        "sp",
        "zoo",
        "the",
        "joint",
        "stock",
        "open",
        "closed",
        "public",
        "private",
        "obshchestvo",
        "ogranichennoi",
        "ogranichennoy",
        "otvetstvennostyu",
        "aktsionernoe",
        "publichnoe",
        "zakrytoe",
        "otkrytoe",
        "tovarystvo",
        "z",
        "obmezhenoyu",
        "vidpovidalnistyu",
    ]
)
STRENGTH_ORDER = {
    "identifier": 0,
    "register_link": 1,
    "full_name": 2,
    "partial_name": 3,
}
ROLE_LABELS = {
    "company": "Uzņēmums",
    "former_name": "Iepriekšējais nosaukums",
    "officers": "Amatpersona",
    "members": "Dalībnieks",
    "stockholders": "Akcionārs",
    "beneficial_owners": "Patiesais labuma guvējs",
}

SOURCE_COLUMNS = (
    'source_key', 'title', 'short_title', 'publisher', 'list_url', 'licence', 'licence_url', 'version',
    'source_published_at', 'acquired_at', 'published_at', 'sha256', 'byte_size', 'entry_count', 'files',
)  # fmt: skip
ENTRY_COLUMNS = (
    'id', 'source_key', 'entry_id', 'subject_type', 'name', 'aliases', 'weak_aliases', 'identifiers',
    'birth_dates', 'nationalities', 'regimes', 'legal_reference', 'listed_on', 'url', 'details',
)  # fmt: skip
JSON_COLUMNS = {
    "aliases",
    "weak_aliases",
    "identifiers",
    "birth_dates",
    "nationalities",
    "regimes",
    "details",
    "files",
}
KEY_COLUMNS = ("entry", "source_key", "kind", "key", "name")
_SOURCE_DEFINITION = """title text NOT NULL, short_title text NOT NULL, publisher text NOT NULL,
    list_url text NOT NULL, licence text NOT NULL, licence_url text NOT NULL, version text,
    source_published_at timestamptz, acquired_at timestamptz NOT NULL, published_at timestamptz NOT NULL,
    sha256 text NOT NULL, byte_size bigint NOT NULL, entry_count integer NOT NULL, files jsonb NOT NULL"""
TABLE_DEFINITIONS = {
    "sanctions_sources": f"source_key text PRIMARY KEY, {_SOURCE_DEFINITION}",
    # Append-only: the provenance of every list version ever published.
    "sanctions_source_snapshots": f"id bigserial PRIMARY KEY, source_key text NOT NULL, {_SOURCE_DEFINITION}",
    "sanctions_entries": """id text PRIMARY KEY, source_key text NOT NULL REFERENCES {sources} (source_key),
        entry_id text NOT NULL, subject_type text NOT NULL, name text NOT NULL, aliases jsonb NOT NULL,
        weak_aliases jsonb NOT NULL, identifiers jsonb NOT NULL, birth_dates jsonb NOT NULL,
        nationalities jsonb NOT NULL, regimes jsonb NOT NULL, legal_reference text, listed_on date, url text,
        details jsonb NOT NULL""",
    "sanctions_keys": """entry text NOT NULL, source_key text NOT NULL, kind text NOT NULL, key text NOT NULL,
        name text""",
}
INDEXES = (
    ("sanctions_keys_key_idx", "sanctions_keys", "(key)"),
    ("sanctions_keys_source_idx", "sanctions_keys", "(source_key)"),
    ("sanctions_entries_source_idx", "sanctions_entries", "(source_key)"),
)


class SanctionsSnapshotError(ValueError):
    """A list version that must not replace the published one."""


# --- Normalisation --------------------------------------------------------------


def fold_tokens(value):
    """Lower-case Latin tokens with diacritics removed; [] for non-Latin script."""
    folded = search_text(value).translate(EXTRA_LETTERS)
    folded = re.sub(r"['’`´]", "", folded)
    # Punctuation, symbols and separators of any script („ ” « » – ®) split words like ASCII ones do;
    # only letters of another script make a name non-Latin.
    folded = "".join(" " if unicodedata.category(c)[0] in "PSZC" else c for c in folded)
    folded = re.sub(r"[^0-9a-z\u0080-￿]+", " ", folded).strip()
    if not LATIN.fullmatch(folded):
        return []
    return folded.split()


def canonical(token):
    """One spelling for common Latvian/English transliterations of the same name."""
    for source, target in TRANSLITERATION:
        token = token.replace(source, target)
    token = re.sub(r"(.)\1+", r"\1", token)
    if len(token) > 3 and token.endswith("s"):
        token = token[:-1]  # Latvian nominative: Testovs / Testov, Sergejs / Sergej
    token = re.sub(r"ij$", "i", token)  # Dmitrijs / Dmitriy / Dmitri
    return re.sub(r"([aeou])i$", r"\1j", token)  # Sergei / Sergey / Sergejs


def person_keys(name):
    """[(kind, key)]: the full name, and a weaker key without patronymics if present."""
    tokens = [canonical(t) for t in fold_tokens(name)]
    tokens = [t for t in tokens if t]
    if len(tokens) < 2:
        return []
    keys = [("name_full", "p:" + " ".join(sorted(tokens)))]
    core = [t for t in tokens if not PATRONYMIC.search(t)]
    if len(tokens) > 2 and len(core) >= 2 and len(core) != len(tokens):
        keys.append(("name_core", "p:" + " ".join(sorted(core))))
    return keys


def entity_key(name):
    """Organisation name without legal-form words; None when too short to match safely."""
    tokens = [canonical(t) for t in fold_tokens(name) if t not in LEGAL_FORM_WORDS]
    tokens = [t for t in tokens if t]
    if sum(len(t) for t in tokens if not t.isdigit()) < MIN_ENTITY_LETTERS:
        return None
    return "e:" + " ".join(sorted(tokens))


def entry_keys(entry):
    """Match keys of one list entry as (kind, key, matched name)."""
    keys = set()
    for identifier in entry["identifiers"]:
        country = (identifier.get("country") or "").casefold()
        number = identifier.get("number") or ""
        if country in ("lv", "latvia", "latvija") or "latvia" in number.casefold():
            keys.update(("identifier", f"r:{n}", None) for n in lv_numbers(number))
    related = entry["details"].get("related_registration_number")
    if entry["source_key"] == "lv_ur" and related:
        keys.add(("register_link", f"u:{related}", None))
    # UR risk rows are about a role in one linked company: matched by that link only.
    names = () if entry["source_key"] == "lv_ur" else (entry["name"], *entry["aliases"])
    for name in names:
        if entry["subject_type"] == "person":
            keys.update((kind, key, name) for kind, key in person_keys(name))
        elif entry["subject_type"] == "entity" and (key := entity_key(name)):
            keys.add(("name_full", key, name))
    # A key reached by both the full and the patronymic-free form keeps the full kind.
    best = {}
    for kind, key, name in sorted(
        keys, key=lambda k: (k[1], k[0] != "name_full", k[2] or "")
    ):
        best.setdefault(
            (kind if kind in ("identifier", "register_link") else "name", key),
            (kind, key, name),
        )
    return sorted(best.values(), key=lambda k: (k[1], k[0]))


# --- Publication ----------------------------------------------------------------


def ensure_schema(conn, schema="public"):
    for table, definition in TABLE_DEFINITIONS.items():
        conn.execute(
            sql.SQL("CREATE TABLE IF NOT EXISTS {} ({})").format(
                sql.Identifier(schema, table),
                sql.SQL(definition).format(
                    sources=sql.Identifier(schema, "sanctions_sources")
                ),
            )
        )
    for name, table, expression in INDEXES:
        conn.execute(
            sql.SQL("CREATE INDEX IF NOT EXISTS {} ON {} {}").format(
                sql.Identifier(name), sql.Identifier(schema, table), sql.SQL(expression)
            )
        )


def validate(snapshot):
    source, entries = snapshot["source"], snapshot["entries"]
    key = source["source_key"]
    if key not in SOURCES:
        raise SanctionsSnapshotError("Unknown sanctions list")
    ids = set()
    for item in entries:
        if item["source_key"] != key or not item["id"].startswith(key + ":"):
            raise SanctionsSnapshotError("Entry outside its list namespace")
        if item["id"] in ids:
            raise SanctionsSnapshotError(f"Duplicate entry ID {item['id']}")
        if not item["name"]:
            raise SanctionsSnapshotError("Entry without a name")
        ids.add(item["id"])
    if not entries or source["entry_count"] != len(entries):
        raise SanctionsSnapshotError("Entry count does not match the list")
    return len(entries)


def publish_source(conn, snapshot, *, allow_drop=False, schema="public"):
    """Replace one list's entries and keys in one transaction; other lists are untouched.

    Any failure rolls back, so readers keep the last good version of this list.
    """
    count = validate(snapshot)
    source = snapshot["source"]
    key = source["source_key"]
    published_at = datetime.now(UTC)
    table = lambda name: sql.Identifier(schema, name)
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
        ensure_schema(conn, schema)
        previous = conn.execute(
            sql.SQL("SELECT entry_count FROM {} WHERE source_key=%s").format(
                table("sanctions_sources")
            ),
            (key,),
        ).fetchone()
        if previous and not allow_drop and count < previous[0] * MAX_DROP:
            raise SanctionsSnapshotError(
                f"{key}: {count} entries against {previous[0]} previously published"
            )
        source_columns = sql.SQL(",").join(map(sql.Identifier, SOURCE_COLUMNS))
        placeholders = sql.SQL(",").join(sql.Placeholder() * len(SOURCE_COLUMNS))
        values = tuple(
            published_at
            if column == "published_at"
            else Jsonb(source[column])
            if column in JSON_COLUMNS
            else source[column]
            for column in SOURCE_COLUMNS
        )
        updates = sql.SQL(",").join(
            sql.SQL("{0}=EXCLUDED.{0}").format(sql.Identifier(c))
            for c in SOURCE_COLUMNS[1:]
        )
        conn.execute(
            sql.SQL(
                "INSERT INTO {} ({}) VALUES ({}) ON CONFLICT (source_key) DO UPDATE SET {}"
            ).format(table("sanctions_sources"), source_columns, placeholders, updates),
            values,
        )
        conn.execute(
            sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                table("sanctions_source_snapshots"), source_columns, placeholders
            ),
            values,
        )
        for name in ("sanctions_keys", "sanctions_entries"):
            conn.execute(
                sql.SQL("DELETE FROM {} WHERE source_key=%s").format(table(name)),
                (key,),
            )
        columns = sql.SQL(",").join(map(sql.Identifier, ENTRY_COLUMNS))
        keys = 0
        with conn.cursor().copy(
            sql.SQL("COPY {} ({}) FROM STDIN").format(
                table("sanctions_entries"), columns
            )
        ) as copy:
            for item in snapshot["entries"]:
                copy.write_row(
                    tuple(
                        json.dumps(item[c], ensure_ascii=False)
                        if c in JSON_COLUMNS
                        else item[c]
                        for c in ENTRY_COLUMNS
                    )
                )
        key_columns = sql.SQL(",").join(map(sql.Identifier, KEY_COLUMNS))
        with conn.cursor().copy(
            sql.SQL("COPY {} ({}) FROM STDIN").format(
                table("sanctions_keys"), key_columns
            )
        ) as copy:
            for item in snapshot["entries"]:
                for kind, match_key, name in entry_keys(item):
                    copy.write_row((item["id"], key, kind, match_key, name))
                    keys += 1
        stored = conn.execute(
            sql.SQL("SELECT count(*) FROM {} WHERE source_key=%s").format(
                table("sanctions_entries")
            ),
            (key,),
        ).fetchone()[0]
        if stored != count:
            raise SanctionsSnapshotError(
                "Stored entries differ from the validated list"
            )
        for name in ("sanctions_entries", "sanctions_keys"):
            conn.execute(sql.SQL("ANALYZE {}").format(table(name)))
    return {
        "source": key,
        "published_at": published_at.isoformat(),
        "entries": count,
        "keys": keys,
        "previous_entries": previous[0] if previous else None,
    }


# --- Screening --------------------------------------------------------------------

NOTES = [
    (
        "Vārda sakritība nav identitātes apstiprinājums. Salīdzini sankciju ieraksta datus "
        "oficiālajā avotā."
    ),
    (
        "Atbilstību neesamība neapliecina, ka uzņēmums vai tā personas nav sankciju subjekti "
        "vai to kontrolē. Netiek pārbaudītas netiešas īpašumtiesību ķēdes."
    ),
]
WITHHELD_NOTE = (
    "Sarakstos ir {count} ieraksts(-i) par fiziskām personām, kas saistītas ar šo uzņēmumu. "
    "Personu dati šajā versijā netiek publicēti; pārbaudi oficiālajā avotā."
)
PERSON_TABLES = ("officers", "members", "stockholders", "beneficial_owners")

def tables_available(conn):
    return bool(
        conn.execute(
            text(
                "SELECT to_regclass('sanctions_keys') IS NOT NULL "
                "AND to_regclass('sanctions_sources') IS NOT NULL"
            )
        ).scalar()
    )


def _iso(value):
    return value.isoformat() if value else None


def checked_sources(conn):
    rows = conn.execute(
        text("""SELECT source_key, title, short_title, publisher, list_url, licence, licence_url, version,
            source_published_at, acquired_at, entry_count FROM sanctions_sources""")
    ).mappings()
    order = list(SOURCES)
    return sorted(
        (
            {
                "key": row["source_key"],
                "title": row["title"],
                "short_title": row["short_title"],
                "publisher": row["publisher"],
                "url": row["list_url"],
                "licence": row["licence"],
                "licence_url": row["licence_url"],
                "version": row["version"],
                "published_at": _iso(row["source_published_at"]),
                "acquired_at": _iso(row["acquired_at"]),
                "entries": row["entry_count"],
            }
            for row in rows
        ),
        key=lambda s: order.index(s["key"]) if s["key"] in order else len(order),
    )


def birth_code(masked_code):
    """DDMMYY from a masked Latvian personal code ('120461-*****'); None if not a date."""
    match = re.fullmatch(r"(\d{2})(\d{2})(\d{2})-?\*+", masked_code or "")
    if not match or not (1 <= int(match[1]) <= 31 and 1 <= int(match[2]) <= 12):
        return None
    return "".join(match.groups())


def listed_births(dates):
    """Comparable parts of a list entry's birth dates: {DDMMYY}, {MMYY}, {YY}."""
    full, months, years = set(), set(), set()
    for value in dates:
        value = value or ""
        day = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", value)
        month = re.fullmatch(r"(?:dd|\d{2})/(\d{2})/(\d{4})|(\d{4})-(\d{2})", value)
        if day:
            full.add(day[3] + day[2] + day[1][2:])
        elif month:
            year, number = (month[2], month[1]) if month[2] else (month[3], month[4])
            months.add(number + year[2:])
        else:
            years.update(y[2:] for y in re.findall(r"\b(1[89]\d\d|20\d\d)\b", value))
    return full, months, years


def latvian(entry):
    """The entry itself records a Latvian connection (UR record, identifier, address or nationality)."""
    places = [*entry["nationalities"], *entry["details"].get("countries", [])]
    return (
        entry["source"] == "lv_ur"
        or any(str(p).casefold().startswith(("latv", "lv")) for p in places)
        or any(
            str(i.get("country") or "").casefold() in ("lv", "latvia", "latvija")
            for i in entry.get("identifiers", [])
        )
    )


def subject_keys(subject):
    """Query keys for one screened subject (company, organisation or person)."""
    keys = {f"r:{n}" for n in subject.get("registration_numbers", ())}
    keys |= {f"u:{n}" for n in subject.get("linked_numbers", ())}
    for name in subject.get("names", ()):
        if subject["type"] == "person":
            keys.update(key for kind, key in person_keys(name) if kind == "name_full")
        elif key := entity_key(name):
            keys.add(key)
    return keys


def company_subjects(
    registration_number, names, former_names, records, masked_codes=None, persons=True
):
    """The company itself and every person/organisation in its UR role tables.

    ``masked_codes`` maps (table, source id) to the masked personal code from the
    private identity evidence; only the birth date part is used, to rule out
    namesakes. It is never returned. ``persons=False`` (company-only mode)
    screens the company and its organisation role holders only.
    """
    masked_codes = masked_codes or {}
    subjects = [
        {
            "role": "company",
            "type": "entity",
            "name": names[0],
            "names": names,
            "registration_numbers": [registration_number],
            "linked_numbers": [registration_number],
            "own_numbers": [registration_number],
        }
    ]
    for name in former_names:
        subjects.append({
            'role': 'former_name',
            'type': 'entity',
            'name': name,
            'names': [name],
            'own_numbers': [registration_number],
        })  # fmt: skip
    for table in PERSON_TABLES:
        for row in records.get(table, []):
            if table == "beneficial_owners":
                name = " ".join(filter(None, (row.get("forename"), row.get("surname"))))
                person = True
            else:
                name = row.get("name") or ""
                person = row.get("entity_type") == "NATURAL_PERSON"
            if not name.strip() or (person and not persons):
                continue
            number = legal_entity_number_from(row.get("legal_entity_registration_number"))
            subjects.append({
                'role': table,
                'type': 'person' if person else 'entity',
                'name': ' '.join(name.split()),
                'names': [name],
                'registration_numbers': [number] if not person and number else [],
                'own_numbers': [number] if not person and number else [],
                'foreign': row.get('entity_type') == 'FOREIGN_ENTITY',
                'nationality': row.get('nationality'),
                'birth': birth_code(masked_codes.get((table, str(row.get('id'))))) if person else None,
            })  # fmt: skip
    return subjects


def _entry_view(row):
    person = row["subject_type"] == "person"
    return {
        "id": row["id"],
        "source": row["source_key"],
        "entry_id": row["entry_id"],
        "subject_type": row["subject_type"],
        "name": row["name"],
        "aliases": row["aliases"][:6],
        "alias_count": len(row["aliases"]),
        "regimes": row["regimes"],
        "legal_reference": row["legal_reference"],
        "listed_on": _iso(row["listed_on"]),
        "url": row["url"],
        # Published dates of birth let a reader tell namesakes apart.
        "birth_dates": row["birth_dates"] if person else [],
        "nationalities": row["nationalities"],
        "identifiers": row["identifiers"],
        "details": row["details"],
    }


def evidence(subject, entry):
    """What, besides the name, agrees or conflicts for a name match."""
    if subject["type"] != "person":
        listed = {n for i in entry["identifiers"] for n in lv_numbers(i.get("number"))}
        own = set(subject.get("own_numbers") or ())
        if listed and own and not listed & own:
            return "identifier_differs"  # a different Latvian company of the same name
        return "latvian_entry" if latvian(entry) else None
    own = subject.get("birth")
    full, months, years = listed_births(entry["birth_dates"])
    if own and (full or months or years):
        # The most precise published form decides; any listed alternative may match.
        if own in full:
            return "birth_date_matches"
        if not full and own[2:] in months:
            return "birth_month_matches"
        if not full and not months and own[4:] in years:
            return "birth_year_matches"
        return "birth_date_differs"
    listed = [str(n).casefold() for n in entry["nationalities"]]
    if (subject.get("nationality") or "").upper() == "LV" and listed:
        latvian_citizen = any(n.startswith(("latv", "lv")) for n in listed)
        return "nationality_matches" if latvian_citizen else "nationality_differs"
    return None


def _identical_with_form(name, matched):
    """The same name including a written legal form (e.g. both '... GROUP LIMITED')."""
    tokens = fold_tokens(name)
    return any(t in LEGAL_FORM_WORDS for t in tokens) and sorted(
        map(canonical, tokens)
    ) == sorted(map(canonical, fold_tokens(matched)))


def assess(match, subject):
    """(shown, level). A name match is shown only with corroborating evidence.

    Organisations: list entries with a Latvian connection, or — for foreign role
    holders — an identical name including the legal form. People: the full name
    plus a matching date of birth, birth month or year (compared with the date
    part of the masked personal code from the private identity evidence). A
    person's name alone is never shown: namesakes are common and the published
    register has no other identifier.
    """
    strength, proof = match["strength"], match["evidence"]
    if strength in ("identifier", "register_link"):
        return True, "confirmed"
    if subject["type"] != "person":
        if proof == "latvian_entry":
            return True, "medium"
        if subject.get("foreign") and _identical_with_form(
            subject["name"], match["matched_name"] or ""
        ):
            return True, "weak"
        return False, None
    if proof == "birth_date_matches":
        return True, "strong" if strength == "full_name" else "medium"
    if (
        proof in ("birth_month_matches", "birth_year_matches")
        and strength == "full_name"
    ):
        return True, "medium" if proof == "birth_month_matches" else "weak"
    return False, None


def screen(conn, subjects):
    """Visible matches for every subject, strongest first, and the hidden-candidate count."""
    wanted = defaultdict(list)
    for index, subject in enumerate(subjects):
        for key in subject_keys(subject):
            wanted[key].append(index)
    if not wanted:
        return [], 0
    rows = conn.execute(
        text("""SELECT k.key, k.kind, k.name AS matched_name, e.* FROM sanctions_keys k
            JOIN sanctions_entries e ON e.id = k.entry WHERE k.key = ANY(:keys)"""),
        {"keys": list(wanted)},
    ).mappings()
    best = {}
    for row in rows:
        strength = {
            "identifier": "identifier",
            "register_link": "register_link",
            "name_core": "partial_name",
        }.get(row["kind"], "full_name")
        for index in wanted[row["key"]]:
            current = best.get((index, row["id"]))
            if (
                current
                and STRENGTH_ORDER[current[1]["strength"]] <= STRENGTH_ORDER[strength]
            ):
                continue
            subject, entry = subjects[index], _entry_view(row)
            match = {
                "subject": {
                    "role": subject["role"],
                    "role_label": ROLE_LABELS[subject["role"]],
                    "type": subject["type"],
                    "name": subject["name"],
                    "registration_number": (
                        subject.get("registration_numbers") or [None]
                    )[0],
                },
                "strength": strength,
                "matched_name": row["matched_name"],
                "evidence": None
                if strength in ("identifier", "register_link")
                else evidence(subject, entry),
                "entry": entry,
            }
            best[(index, row["id"])] = (subject, match)
    shown, hidden = [], 0
    # An entry already matched by an identifier or UR link is not repeated as a name match.
    confirmed = {
        m["entry"]["id"] for _, m in best.values() if STRENGTH_ORDER[m["strength"]] < 2
    }
    for subject, match in best.values():
        visible, level = assess(match, subject)
        if (
            visible
            and STRENGTH_ORDER[match["strength"]] >= 2
            and match["entry"]["id"] in confirmed
        ):
            continue
        if visible:
            shown.append({**match, "level": level})
        else:
            hidden += 1
    order = {"confirmed": 0, "strong": 1, "medium": 2, "weak": 3}
    shown.sort(
        key=lambda m: (
            STRENGTH_ORDER[m["strength"]] > 1,
            order[m["level"]],
            m["subject"]["role"] != "company",
            m["subject"]["name"],
            m["entry"]["source"],
            m["entry"]["id"],
        )
    )
    return shown, hidden


def summary(matches, hidden=0, withheld=0):
    return {
        "identifier": sum(1 for m in matches if m["strength"] == "identifier"),
        "register_link": sum(1 for m in matches if m["strength"] == "register_link"),
        "name": sum(
            1 for m in matches if m["strength"] in ("full_name", "partial_name")
        ),
        "hidden": hidden,
        # Company-only mode: list entries about natural persons, counted but not published.
        "withheld": withheld,
    }


def load_inputs(conn, numbers):
    """{registration number: (names, former names, role records, masked codes)}."""
    inputs = {}
    for row in conn.execute(
        text("""SELECT registration_number, name, data->>'name_in_quotes' AS quoted FROM companies
            WHERE registration_number = ANY(:numbers)"""),
        {"numbers": numbers},
    ).mappings():
        names = list(dict.fromkeys(filter(None, (row["name"], row["quoted"]))))
        inputs[row["registration_number"]] = (names, [], defaultdict(list), {})
    for record in conn.execute(
        text("""SELECT company_number, table_name, data FROM source_records
            WHERE company_number = ANY(:numbers) AND table_name = ANY(:tables)
            ORDER BY company_number, table_name, source_id"""),
        {"numbers": list(inputs), "tables": [*PERSON_TABLES, "register_name_history"]},
    ).mappings():
        names, former, records, _ = inputs[record["company_number"]]
        if record["table_name"] == "register_name_history":
            if record["data"].get("name") and record["data"]["name"] not in former:
                former.append(record["data"]["name"])
        else:
            records[record["table_name"]].append(record["data"])
    if (
        inputs
        and conn.execute(
            text("SELECT to_regclass('atlas_private.person_evidence')")
        ).scalar()
    ):
        for row in conn.execute(
            text("""SELECT company_number, table_name, source_id, masked_code
                FROM atlas_private.person_evidence
                WHERE company_number = ANY(:numbers) AND masked_code IS NOT NULL"""),
            {"numbers": list(inputs)},
        ).mappings():
            inputs[row["company_number"]][3][(row["table_name"], row["source_id"])] = (
                row["masked_code"]
            )
    return inputs


def screen_companies(conn, numbers):
    """{registration number: {matches, counts}} for existing companies; None if not imported."""
    if not tables_available(conn):
        return None
    results = {}
    persons = person_publication_enabled()
    for number, (names, former, records, codes) in load_inputs(
        conn, list(numbers)
    ).items():
        matches, hidden = screen(
            conn, company_subjects(number, names, former, records, codes, persons)
        )
        withheld = 0
        if not persons:
            # The company's own UR register link can point at a natural person (e.g. a sanctioned
            # beneficial owner); without person approval that entry is counted, never shown.
            kept = [m for m in matches if m["entry"]["subject_type"] != "person"]
            withheld, matches = len(matches) - len(kept), kept
        results[number] = {
            "matches": matches,
            "counts": summary(matches, hidden, withheld),
        }
    return results


def company_sanctions(registration_number):
    """Screening of one company and its UR role holders against every imported list.

    Without person approval only the company and its organisation role holders
    are screened, so no natural person appears.
    """
    require_publication()
    result = {
        "available": False,
        "registration_number": registration_number,
        "checked": [],
        "matches": [],
        "counts": summary([]),
        "notes": NOTES,
    }
    with engine().connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM companies WHERE registration_number = :reg"),
            {"reg": registration_number},
        ).first()
        if exists is None:
            from .services import CompanyNotFound

            raise CompanyNotFound(registration_number)
        screened = screen_companies(conn, [registration_number])
        if screened is None:
            return result
        checked = checked_sources(conn)
    screening = screened[registration_number]
    withheld = screening["counts"]["withheld"]
    notes = NOTES + [WITHHELD_NOTE.format(count=withheld)] if withheld else NOTES
    return {
        **result,
        "available": True,
        "checked": checked,
        **screening,
        "notes": notes,
    }


def person_sanctions(conn, occurrences):
    """UR-recorded sanctions links for one person's register occurrences.

    Only the UR sanctions-risk dataset, which itself links a sanctioned person to
    a company role, is used, and the person's name in that company must match.
    Name-only list matches are never attached to a person page.
    """
    if not tables_available(conn):
        return None
    by_company = defaultdict(set)
    for company, name in occurrences:
        by_company[company].update(
            key for kind, key in person_keys(name) if kind == "name_full"
        )
    rows = conn.execute(
        text("""SELECT k.key, e.* FROM sanctions_keys k JOIN sanctions_entries e ON e.id = k.entry
            WHERE k.key = ANY(:keys) AND e.subject_type = 'person' AND k.source_key = 'lv_ur'
            ORDER BY e.listed_on, e.id"""),
        {"keys": [f"u:{company}" for company in by_company]},
    ).mappings()
    items = []
    for row in rows:
        keys = by_company[row["key"][2:]]
        if any(
            key in keys for kind, key in person_keys(row["name"]) if kind == "name_full"
        ):
            items.append(
                {
                    "strength": "register_link",
                    "level": "confirmed",
                    "entry": _entry_view(row),
                }
            )
    return items


PERSON_NOTES = [
    (
        "Personas lapā rādām tikai Uzņēmumu reģistra sankciju risku datu ierakstus, kuros UR "
        "pats šo personu saistījis ar uzņēmumu. Vārda sakritības ar sankciju sarakstiem šeit "
        "netiek rādītas."
    ),
]


def person_page(reference):
    """UR-recorded sanctions links for a person page (every occurrence of the resolved person)."""
    from .people import PersonNotFound, parse_reference

    require_publication(person=True)
    parse_reference(reference)
    result = {
        "available": False,
        "reference": reference,
        "items": [],
        "checked": [],
        "notes": PERSON_NOTES,
    }
    with engine().connect() as conn:
        if not conn.execute(
            text("SELECT to_regclass('atlas_private.person_evidence')")
        ).scalar():
            raise PersonNotFound(reference)
        occurrences = conn.execute(
            text("""SELECT company_number, source_name FROM atlas_private.person_evidence
                WHERE resolved_ref = (SELECT resolved_ref FROM atlas_private.person_evidence
                    WHERE reference = :reference)"""),
            {"reference": reference},
        ).all()
        if not occurrences:
            raise PersonNotFound(reference)
        if not tables_available(conn):
            return result
        items = person_sanctions(conn, [tuple(row) for row in occurrences])
        checked = checked_sources(conn)
    return {**result, "available": True, "items": items, "checked": checked}
