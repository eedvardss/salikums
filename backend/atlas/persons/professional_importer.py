"""Import seven official BIS professional registers as one atomic public snapshot.

Run: python -m atlas.persons.professional_importer
Only allowlisted public professional fields are stored. No UR-person merging,
private contact details, personal codes or disciplinary reasons are imported.
"""

import base64
import csv
import hashlib
import io
import json
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

import psycopg
from psycopg import sql

from ..core.crawler import USER_AGENT
from ..core.db import psycopg_url
from ..core.domain import search_text
from ..core.registration_numbers import legal_entity_number
from .presentation import name_key
from .suppress import apply_professionals

# Resource IDs pin the active publication, excluding archived snapshots.
FEEDS = {
    "specialists": ("bis_tbsinntysqd_qjz6vpe_tw", "443d4936-2b81-40a0-9f95-932f5b480c3f"),
    "specialist_employment": ("bis_b4y1xcb7pljzaqoucnivfa", "65dddd9f-17fa-4545-b6f8-d15b9b0a3e33"),
    "specialist_history": ("bis_ia06wgu0pnu6yh_cxynlug", "217325f7-1640-4d03-9496-13caedb3201f"),
    "inspectors": ("bis_dk_sh42rndoldt-fn0reoq", "19f7197d-6812-49e2-901f-9d8d65d9431e"),
    "inspector_employment": ("bis_jbczodoulcpe87u25_tadg", "68dfe4ce-fc43-496f-aded-77a44b23e526"),
    "energy_experts": ("bis_kztiqf7nhpsnv5fquq2qpq", "a8d90166-3938-4126-ab02-fe4381bd2288"),
    "energy_history": ("bis_bzhhgiyj2xj_grt6i5fygg", "5e079453-db99-4520-8b18-f892c159eaaf"),
}
_FIELD_NAMES = {
    "specialists": (
        "Vards Uzvards Sertifikata_numurs Sertifikata_pieskirsanas_datums Sertifikata_aktualais_statuss "
        "Darbibas_sferas_numurs Darbibas_sferas_jomas_nosaukums "
        "Aktualas_atbildigas_sertificesanas_institucijas_nosaukums "
        "Aktualas_atbildigas_sertificesanas_institucijas_registracijas_numurs "
        "Darbibas_sferas_pieskirsanas_datums Sferas_aktualais_statuss"
    ),
    "specialist_employment": (
        "Buvkomersanta_nosaukums Buvkomersanta_mitnes_valsts Buvkomersanta_registracijas_numurs_mitnes_valsti "
        "Buvspecialista_vards Buvspecialista_uzvards Buvspecialista_sertifikata_numurs "
        "Buvspecialista_darbibas_sferas_numurs Buvspecialista_darbibas_sferas_jomas_nosaukums "
        "Datums_no_kura_ir_nodarbinats Datums_lidz_kuram_ir_nodarbinats"
    ),
    "specialist_history": (
        "Buvspecialista_vards Buvspecialista_uzvards Sertifikata_numurs Veids Darbibas_sferas_numurs "
        "Darbibas_sfera_jomas_nosaukums Statuss Statusa_uzstadisanas_datums Lemuma_datums"
    ),
    "inspectors": "Registracijas_numurs Vards Uzvards Statuss Registrets Izslegts",
    "inspector_employment": (
        "Registracijas_numurs Vards Uzvards Iestades_registracijas_numurs Iestades_nosaukums Datums_no Datums_lidz"
    ),
    "energy_experts": (
        "Vards Uzvards Sertifikata_numurs Sertifikata_pieskirsanas_datums Sertifikata_aktualais_statuss "
        "Aktualas_atbildigas_sertificesanas_institucijas_nosaukums "
        "Aktualas_atbildigas_sertificesanas_institucijas_registracijas_numurs Kompetences_jomas"
    ),
    "energy_history": (
        "Buvspecialista_vards Buvspecialista_uzvards Sertifikata_numurs Statuss "
        "Statusa_uzstadisanas_datums Lemuma_datums"
    ),
}
# Allowlisted source columns; everything else in a BIS row is discarded.
FIELDS = {key: names.split() for key, names in _FIELD_NAMES.items()}
KINDS = {
    "specialist": "construction_specialist",
    "inspector": "construction_inspector",
    "energy": "energy_expert",
}
PRIMARY_FEEDS = ("specialists", "inspectors", "energy_experts")
PROVENANCE = ("source_url", "source_updated_at", "acquired_at")
COLUMNS = {
    'professional_profiles': (
        'reference', 'kind', 'source_id', 'given_name', 'surname', 'name', 'name_keys', 'search_key',
        'status', 'issued_on', 'ended_on', *PROVENANCE,
    ),
    'professional_credentials': (
        'id', 'profile_reference', 'scope_number', 'scope', 'status', 'issued_on', 'issuer_name',
        'issuer_registration_number', 'certificate_status', 'certificate_issued_on', 'valid_until', *PROVENANCE,
    ),
    'professional_affiliations': (
        'id', 'profile_reference', 'employer_name', 'employer_country', 'employer_registration_number',
        'company_registration_number', 'scope_number', 'scope', 'started_on', 'ended_on', *PROVENANCE,
    ),
    'professional_status_history': (
        'id', 'profile_reference', 'kind', 'scope_number', 'scope', 'status', 'changed_on', 'decision_on',
        *PROVENANCE,
    ),
    'professional_sources': (
        'source_slug', 'resource_id', 'title', 'source_url', 'source_updated_at', 'acquired_at', 'row_count',
        'license',
    ),
}  # fmt: skip
CHILD_TABLES = (
    "professional_status_history",
    "professional_affiliations",
    "professional_credentials",
)


def clean(value):
    return " ".join(unicodedata.normalize("NFC", value or "").split()) or None


def source_date(value):
    value = clean(value)
    if value is None:
        return None
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("Invalid professional source date")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:  # 2028-02-30, month 13: the same source error as a malformed value
        raise ValueError("Invalid professional source date") from exc


def timestamp(value):
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    # CKAN's naive ISO resource metadata timestamps are UTC.
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed


def read_url(url, maximum=64 * 1024 * 1024):
    parsed = urlparse(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname != "data.gov.lv"
        or parsed.username
        or parsed.password
        or parsed.port not in (None, 443)
    ):
        raise ValueError("Unexpected BIS resource host")
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=90) as response:
        final = urlparse(response.geturl())
        if final.scheme != "https" or final.hostname != "data.gov.lv":
            raise ValueError("Unexpected BIS resource redirect")
        body = response.read(maximum + 1)
    if len(body) > maximum:
        raise ValueError("BIS source exceeds import size limit")
    return body


def parse_csv(key, body):
    reader = csv.DictReader(io.StringIO(body.decode("utf-8-sig")))
    if not reader.fieldnames or not set(FIELDS[key]).issubset(reader.fieldnames):
        raise ValueError(f"BIS schema changed: {key}")
    rows = []
    for row in reader:
        if None in row or any(row.get(field) is None for field in FIELDS[key]):
            raise ValueError(f"Malformed BIS row: {key}")
        # Do not retain unknown columns, reason/decision prose, BIS company codes,
        # private identifiers, personal contact details or the raw source record.
        rows.append({field: clean(row[field]) for field in FIELDS[key]})
    if not rows:
        raise ValueError(f"Unexpected empty BIS publication: {key}")
    return rows


def fetch_feeds(fetch=read_url):
    feeds = {}
    for key, (slug, resource_id) in FEEDS.items():
        envelope = json.loads(
            fetch("https://data.gov.lv/dati/api/3/action/package_show?" + urlencode({"id": slug}))
        )
        if not envelope.get("success"):
            raise ValueError(f"BIS metadata unavailable: {key}")
        package = envelope["result"]
        if package.get("organization", {}).get("name") != "buvniecibas-valsts-kontroles-birojs":
            raise ValueError(f"Unexpected BIS publisher: {key}")
        if package.get("license_id") != "CC0-1.0":
            raise ValueError(f"BIS license requires review: {key}")
        resource = next((r for r in package["resources"] if r["id"] == resource_id), None)
        if not resource or resource.get("format", "").upper() != "CSV":
            raise ValueError(f"Expected current BIS CSV resource missing: {key}")
        source_url = resource["url"]
        rows = parse_csv(key, fetch(source_url))
        feeds[key] = {
            "rows": rows,
            "source_slug": slug,
            "resource_id": resource_id,
            "title": package["title"],
            "source_url": source_url,
            "source_updated_at": timestamp(resource.get("last_modified")),
            "acquired_at": datetime.now(UTC),
            "row_count": len(rows),
            "license": package["license_id"],
        }
    return feeds


def row_identity(key, row):
    family = (
        "specialist"
        if key.startswith("specialist")
        else "inspector"
        if key.startswith("inspector")
        else "energy"
    )
    number = clean(
        row.get("Registracijas_numurs")
        if family == "inspector"
        else row.get("Sertifikata_numurs") or row.get("Buvspecialista_sertifikata_numurs")
    )
    if not number:
        # Real current energy feed includes unpublished draft rows, not certified experts.
        if key == "energy_experts" and row.get("Sertifikata_aktualais_statuss") == "Sagatave":
            return None
        raise ValueError(f"Missing professional source identifier: {key}")
    if len(number) > 80 or re.search(r"[\x00-\x1f\x7f]", number):
        raise ValueError(f"Unexpected professional identifier format: {key}")
    first = clean(row.get("Vards") or row.get("Buvspecialista_vards"))
    last = clean(row.get("Uzvards") or row.get("Buvspecialista_uzvards"))
    if not first or not last:
        raise ValueError(f"Missing structured professional name: {key}")
    return family, number, first, last


def stable_id(prefix, record):
    public_values = {k: v for k, v in record.items() if k not in PROVENANCE and k != "id"}
    digest = hashlib.sha256(
        json.dumps(public_values, sort_keys=True, ensure_ascii=False, default=str).encode()
    ).hexdigest()
    return prefix + ":" + digest


def public_employer_number(country, value):
    """Do not publish personal-code-shaped or ambiguous LV low-prefix IDs.

    Latvian corporate/institution identifiers in these feeds use 4/5/9 prefixes.
    A source field labelled institution/company number is not by itself proof
    that an 11-digit value cannot be a personal identifier.
    """
    value = clean(value)
    if value and (
        re.fullmatch(r"[0-9]{6}-[0-9]{5}", value)
        or (country == "LV" and re.fullmatch(r"[0-3][0-9]{10}", value))
    ):
        return None
    return value


def structured_name_keys(given_name, surname):
    """Accent-preserving keys for both published name orders."""
    return sorted({name_key(f"{given_name} {surname}"), name_key(f"{surname} {given_name}")})


@dataclass(frozen=True)
class PublishedName:
    """A name as its register publishes it; the parts stay empty when the source gives none."""

    full: str
    keys: list
    given_name: str = ""
    surname: str = ""

    @classmethod
    def structured(cls, given_name, surname):
        keys = structured_name_keys(given_name, surname)
        return cls(f"{given_name} {surname}", keys, given_name, surname)


def profile_record(reference, kind, source_id, name, provenance, status=None):
    """One public profile row for a ``PublishedName``."""
    return {
        'reference': reference, 'kind': kind, 'source_id': source_id, 'given_name': name.given_name,
        'surname': name.surname, 'name': name.full, 'name_keys': name.keys,
        'search_key': search_text(name.full), 'status': status, 'issued_on': None, 'ended_on': None,
        **provenance,
    }  # fmt: skip


def _bis_reference(family, number, canonical, names):
    safe_number = (
        number
        if re.fullmatch(r"[A-Za-z0-9._-]+", number)
        else "encoded:" + base64.urlsafe_b64encode(number.encode()).decode().rstrip("=")
    )
    reference = f"bis:{family}:{safe_number}"
    # Nine real specialist numbers belong to different published names.
    # Keep source/name occurrences separate; never union them by number.
    if len(names[(family, number)]) > 1:
        reference += ":" + hashlib.sha256(canonical.encode()).hexdigest()[:12]
    return reference


def _credentials(row, family, reference, provenance):
    specialist = family == "specialist"
    if specialist:
        scopes = [row.get("Darbibas_sferas_jomas_nosaukums")]
    else:
        scopes = [clean(scope) for scope in (row.get("Kompetences_jomas") or "").split(";")]
    for scope in scopes:
        record = {
            "profile_reference": reference,
            "scope_number": row.get("Darbibas_sferas_numurs"),
            "scope": scope,
            "status": row.get(
                "Sferas_aktualais_statuss" if specialist else "Sertifikata_aktualais_statuss"
            ),
            "issued_on": source_date(
                row.get(
                    "Darbibas_sferas_pieskirsanas_datums"
                    if specialist
                    else "Sertifikata_pieskirsanas_datums"
                )
            ),
            "issuer_name": row.get("Aktualas_atbildigas_sertificesanas_institucijas_nosaukums"),
            "issuer_registration_number": row.get(
                "Aktualas_atbildigas_sertificesanas_institucijas_registracijas_numurs"
            ),
            "certificate_status": row.get("Sertifikata_aktualais_statuss"),
            "certificate_issued_on": source_date(row.get("Sertifikata_pieskirsanas_datums")),
            "valid_until": None,
            **provenance,
        }
        record["id"] = stable_id("credential", record)
        yield record


def _affiliation(row, family, reference, provenance):
    inspector = family == "inspector"
    country = "LV" if inspector else (row.get("Buvkomersanta_mitnes_valsts") or "").upper() or None
    reg = public_employer_number(
        country,
        row.get(
            "Iestades_registracijas_numurs"
            if inspector
            else "Buvkomersanta_registracijas_numurs_mitnes_valsti"
        ),
    )
    company = legal_entity_number(reg) if country == "LV" else None
    record = {
        "profile_reference": reference,
        "employer_name": row.get("Iestades_nosaukums" if inspector else "Buvkomersanta_nosaukums"),
        "employer_country": country,
        "employer_registration_number": reg,
        "company_registration_number": company,
        "scope_number": row.get("Buvspecialista_darbibas_sferas_numurs"),
        "scope": row.get("Buvspecialista_darbibas_sferas_jomas_nosaukums"),
        "started_on": source_date(
            row.get("Datums_no" if inspector else "Datums_no_kura_ir_nodarbinats")
        ),
        "ended_on": source_date(
            row.get("Datums_lidz" if inspector else "Datums_lidz_kuram_ir_nodarbinats")
        ),
        **provenance,
    }
    record["id"] = stable_id("affiliation", record)
    return record


def _status_change(row, reference, provenance):
    record = {
        "profile_reference": reference,
        "kind": row.get("Veids") or "Sertifikāts",
        "scope_number": row.get("Darbibas_sferas_numurs"),
        "scope": row.get("Darbibas_sfera_jomas_nosaukums"),
        "status": row.get("Statuss"),
        "changed_on": source_date(row.get("Statusa_uzstadisanas_datums")),
        "decision_on": source_date(row.get("Lemuma_datums")),
        **provenance,
    }
    record["id"] = stable_id("status", record)
    return record


def single(values):
    """The one published value, or None when sources disagree or are silent."""
    return next(iter(values)) if len(values) == 1 else None


def _names_by_number(feeds):
    """(family, certificate number) -> name keys published under it; every feed must have rows."""
    names = defaultdict(set)
    for key, feed in feeds.items():
        if not feed["rows"]:
            raise ValueError("Empty professional source")
        for row in feed["rows"]:
            identity = row_identity(key, row)
            if identity:
                family, number, first, last = identity
                names[(family, number)].add(name_key(first + " " + last))
    return names


class _BisSnapshot:
    """Profiles and their credentials, employers and status history collected from the BIS feeds."""

    def __init__(self, names):
        self.names = names
        self.profiles, self.credentials, self.affiliations, self.history = {}, {}, {}, {}
        self.states, self.issued = defaultdict(set), defaultdict(set)
        self.excluded_drafts = 0

    def add(self, key, row, provenance):
        identity = row_identity(key, row)
        if identity is None:
            self.excluded_drafts += 1
            return
        family, number, first, last = identity
        name = PublishedName.structured(first, last)
        reference = _bis_reference(family, number, name_key(name.full), self.names)
        profile = self.profiles.setdefault(
            reference,
            profile_record(reference, KINDS[family], number, name, provenance),
        )
        if key in PRIMARY_FEEDS:
            self._add_register_status(row, family, reference, profile)
        self._add_child(key, row, family, reference, provenance)

    def _add_register_status(self, row, family, reference, profile):
        """A primary register row: its current status, grant date and any exclusion date."""
        inspector = family == "inspector"
        self.states[reference].add(
            row.get("Statuss" if inspector else "Sertifikata_aktualais_statuss")
        )
        self.issued[reference].add(
            source_date(row.get("Registrets" if inspector else "Sertifikata_pieskirsanas_datums"))
        )
        profile["ended_on"] = source_date(row.get("Izslegts"))

    def _add_child(self, key, row, family, reference, provenance):
        if key in ("specialists", "energy_experts"):
            self.credentials.update(
                (record["id"], record)
                for record in _credentials(row, family, reference, provenance)
            )
        elif key.endswith("_employment"):
            record = _affiliation(row, family, reference, provenance)
            self.affiliations[record["id"]] = record
        elif key.endswith("_history"):
            record = _status_change(row, reference, provenance)
            self.history[record["id"]] = record

    def result(self, feeds):
        for reference, profile in self.profiles.items():
            profile["status"] = single(self.states[reference])
            profile["issued_on"] = single(self.issued[reference])
        return {
            "professional_profiles": list(self.profiles.values()),
            "professional_credentials": list(self.credentials.values()),
            "professional_affiliations": list(self.affiliations.values()),
            "professional_status_history": list(self.history.values()),
            "professional_sources": [
                {k: feed[k] for k in COLUMNS["professional_sources"]} for feed in feeds.values()
            ],
            "diagnostics": {
                "excluded_draft_rows": self.excluded_drafts,
                "ambiguous_certificate_numbers": sum(len(v) > 1 for v in self.names.values()),
                "conflicting_current_statuses": sum(len(v) > 1 for v in self.states.values()),
            },
        }


def normalize_feeds(feeds):
    if set(feeds) != set(FEEDS):
        raise ValueError("All seven BIS feeds are required before publication")
    snapshot = _BisSnapshot(_names_by_number(feeds))
    for key in FEEDS:  # Primary registers precede employment/history.
        feed = feeds[key]
        provenance = {k: feed[k] for k in PROVENANCE}
        for row in feed["rows"]:
            snapshot.add(key, row, provenance)
    return snapshot.result(feeds)


_PROVENANCE_COLUMNS = (
    "source_url text NOT NULL, source_updated_at timestamptz, acquired_at timestamptz NOT NULL"
)
TABLE_DEFINITIONS = {
    "professional_profiles": f"""reference text PRIMARY KEY, kind text NOT NULL, source_id text NOT NULL,
        given_name text NOT NULL, surname text NOT NULL, name text NOT NULL, name_keys text[] NOT NULL,
        search_key text NOT NULL, status text, issued_on date, ended_on date, {_PROVENANCE_COLUMNS}""",
    "professional_credentials": f"""id text PRIMARY KEY, profile_reference text NOT NULL, scope_number text,
        scope text, status text, issued_on date, issuer_name text, issuer_registration_number text,
        certificate_status text, certificate_issued_on date, {_PROVENANCE_COLUMNS}""",
    "professional_affiliations": f"""id text PRIMARY KEY, profile_reference text NOT NULL, employer_name text,
        employer_country text, employer_registration_number text, company_registration_number text,
        scope_number text, scope text, started_on date, ended_on date, {_PROVENANCE_COLUMNS}""",
    "professional_status_history": f"""id text PRIMARY KEY, profile_reference text NOT NULL, kind text,
        scope_number text, scope text, status text, changed_on date, decision_on date, {_PROVENANCE_COLUMNS}""",
    "professional_sources": """source_slug text PRIMARY KEY, resource_id text NOT NULL, title text NOT NULL,
        source_url text NOT NULL, source_updated_at timestamptz, acquired_at timestamptz NOT NULL,
        row_count integer NOT NULL, license text NOT NULL""",
}
INDEXES = (
    # Same-name overlap with private person evidence (name_keys && ...).
    ("professional_profiles_names_idx", "professional_profiles", "USING gin (name_keys)"),
    # Accent-folded substring search.
    (
        "professional_profiles_search_idx",
        "professional_profiles",
        "USING gin (search_key gin_trgm_ops)",
    ),
    # Per-profile pages and foreign-key checks when a namespace is replaced.
    ("professional_affiliations_profile_idx", "professional_affiliations", "(profile_reference)"),
    ("professional_credentials_profile_idx", "professional_credentials", "(profile_reference)"),
    (
        "professional_status_history_profile_idx",
        "professional_status_history",
        "(profile_reference)",
    ),
    # Explicit employer links joined to UR person evidence by company.
    (
        "professional_affiliations_company_idx",
        "professional_affiliations",
        "(company_registration_number,profile_reference)",
    ),
)
# No query filters profiles by (kind, source_id); drop that index where it was created.
RETIRED_INDEXES = ("professional_profiles_source_idx",)


def ensure_schema(conn, schema="public"):
    profile_table = sql.Identifier(schema, "professional_profiles")
    for table, definition in TABLE_DEFINITIONS.items():
        foreign_key = sql.SQL("")
        if table in CHILD_TABLES:
            foreign_key = sql.SQL(
                ", FOREIGN KEY (profile_reference) REFERENCES {} (reference)"
            ).format(profile_table)
        conn.execute(
            sql.SQL("CREATE TABLE IF NOT EXISTS {} ({}{})").format(
                sql.Identifier(schema, table), sql.SQL(definition), foreign_key
            )
        )
    conn.execute(
        sql.SQL("ALTER TABLE {} ADD COLUMN IF NOT EXISTS valid_until date").format(
            sql.Identifier(schema, "professional_credentials")
        )
    )
    for name in RETIRED_INDEXES:
        conn.execute(sql.SQL("DROP INDEX IF EXISTS {}").format(sql.Identifier(schema, name)))
    for name, table, expression in INDEXES:
        conn.execute(
            sql.SQL("CREATE INDEX IF NOT EXISTS {} ON {} {}").format(
                sql.Identifier(name), sql.Identifier(schema, table), sql.SQL(expression)
            )
        )


def publish_snapshot(conn, snapshot, schema="public"):
    """Caller transaction commits all seven sources together, or preserves old data."""
    if {source["source_slug"] for source in snapshot["professional_sources"]} != {
        v[0] for v in FEEDS.values()
    }:
        raise ValueError("Incomplete professional snapshot")
    return publish_source_snapshot(conn, snapshot, ("bis:",), schema)


# Source-metadata slug prefix per profile namespace; a VID accountant namespace uses 'vid_<company>'.
SOURCE_PREFIXES = {
    "bis:": "bis_",
    "lmb:surveyor:": "lmb_",
    "lzra:auditor:": "lzra_",
    "lad:livestock:": "lopkopiba-",
}


def _check_namespace(prefixes):
    """Exactly one fixed namespace (or one VID company's accountants)."""
    # Each independently complete feed is published in its own transaction.
    # A partial multi-source payload must never erase an absent namespace.
    if len(prefixes) != 1 or any(
        p not in SOURCE_PREFIXES and not re.fullmatch(r"vid:accountant:[4-9][0-9]{10}:", p)
        for p in prefixes
    ):
        raise ValueError("Invalid professional namespace")


def _check_snapshot_namespace(snapshot, prefixes):
    """Profiles, their child rows and the source metadata all belong to the namespace."""
    profiles = snapshot["professional_profiles"]
    sources = snapshot["professional_sources"]
    if not profiles or not sources:
        raise ValueError("Empty professional snapshot")
    if any(not row["reference"].startswith(tuple(prefixes)) for row in profiles):
        raise ValueError("Professional record outside source namespace")
    references = {row["reference"] for row in profiles}
    for table in CHILD_TABLES:
        if any(row["profile_reference"] not in references for row in snapshot[table]):
            raise ValueError("Professional child outside snapshot")
    metadata_prefixes = tuple(
        SOURCE_PREFIXES[p] if p in SOURCE_PREFIXES else "vid_" + p.split(":")[2] for p in prefixes
    )
    if any(not row["source_slug"].startswith(metadata_prefixes) for row in sources):
        raise ValueError("Source metadata outside namespace")


def _delete_namespace(conn, schema, patterns, source_slugs):
    for table in CHILD_TABLES:
        conn.execute(
            sql.SQL("DELETE FROM {} WHERE profile_reference LIKE ANY(%s)").format(
                sql.Identifier(schema, table)
            ),
            (patterns,),
        )
    conn.execute(
        sql.SQL("DELETE FROM {} WHERE reference LIKE ANY(%s)").format(
            sql.Identifier(schema, "professional_profiles")
        ),
        (patterns,),
    )
    conn.execute(
        sql.SQL("DELETE FROM {} WHERE source_slug=ANY(%s)").format(
            sql.Identifier(schema, "professional_sources")
        ),
        (source_slugs,),
    )


def _copy_snapshot(conn, schema, snapshot):
    for table, columns in COLUMNS.items():
        with conn.cursor().copy(
            sql.SQL("COPY {} ({}) FROM STDIN").format(
                sql.Identifier(schema, table), sql.SQL(",").join(map(sql.Identifier, columns))
            )
        ) as copy:
            for record in snapshot[table]:
                copy.write_row(tuple(record.get(column) for column in columns))


def publish_source_snapshot(conn, snapshot, prefixes, schema="public"):
    """Replace only declared source namespaces, preserving other professional feeds.

    Adapters validate completeness before calling; empty source refreshes fail
    closed. The caller supplies fixed namespaces, never an end-user parameter.
    """
    _check_namespace(prefixes)
    _check_snapshot_namespace(snapshot, prefixes)
    source_slugs = [row["source_slug"] for row in snapshot["professional_sources"]]
    patterns = [prefix + "%" for prefix in prefixes]
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(621914)")
        ensure_schema(conn, schema)
        _delete_namespace(conn, schema, patterns, source_slugs)
        _copy_snapshot(conn, schema, snapshot)
        # Rights requests: a re-import must not restore a suppressed professional.
        apply_professionals(conn, schema)
        for table in COLUMNS:
            conn.execute(sql.SQL("ANALYZE {}").format(sql.Identifier(schema, table)))
    return {table: len(snapshot[table]) for table in COLUMNS}


def import_professionals(fetch=read_url):
    # Download/validate everything before opening a publication transaction.
    snapshot = normalize_feeds(fetch_feeds(fetch))
    with psycopg.connect(psycopg_url()) as conn:
        counts = publish_snapshot(conn, snapshot)
    return {**counts, **snapshot["diagnostics"]}


def main():
    print(json.dumps(import_professionals(), ensure_ascii=False))


if __name__ == "__main__":
    main()
