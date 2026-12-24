"""Batch screening: up to 50 pasted registration numbers or company names.

Every entry is resolved conservatively and explicitly: an exact registration
number, a unique exact (accent/case/punctuation-folded) name, or the user's own
choice among candidates. Ambiguous names are never auto-picked. Resolved
companies get one compact row from the same individual EUR calendar-year filing
rule as the discovery list, plus register records already in the snapshot.
A fixed number of statements is used whatever the batch size (no per-row queries).
"""

import re
import unicodedata
from collections import defaultdict

from sqlalchemy import bindparam, text

from ..companies import register_facts
from ..companies.discovery import options as discovery_options
from ..companies.discovery import ready
from ..companies.discovery_export import (
    csv_date,
    csv_number,
    csv_text,
    encode,
    financial_basis,
)
from ..core.db import engine
from ..core.domain import (
    clean,
    escape_like,
    financial_view,
    public_name_sql,
    search_text,
)
from ..funding.deminimis import batch_summary as state_aid_summary
from ..services import rating_view, snapshot, vat_view
from .service import checked_sources, screen_companies

MAX_COMPANIES = 50
# Raw entries accepted before de-duplication; the 50-company limit applies after it.
MAX_ENTRIES = 500
MAX_ENTRY_LENGTH = 200
MIN_TOKEN_LENGTH = 3
CANDIDATE_LIMIT = 5
STATEMENT_TIMEOUT = "15s"
# Typographic quotes become plain ones before the quoted register name is read.
QUOTES = "„“”«»"
QUOTE_MAP = str.maketrans(QUOTES, '"' * len(QUOTES))
# Characters separating name tokens. One literal class serves Python and PostgreSQL
# regular expressions alike: no ranges, the hyphen last, the backslash escaped.
SEPARATORS = " \t\n\r \"'`´‘’‚().,;:!?/\\|&+*_–—"
SEPARATOR_PATTERN = "[" + SEPARATORS.replace("\\", "\\\\") + "-]+"
QUOTED_PATTERN = '"(.*)"'
# ASCII digits only; full-width digits are folded to ASCII (NFKC) before these are applied.
REGISTRATION = re.compile(r"(?:LV)?([0-9]+)", re.IGNORECASE)
EMBEDDED_REGISTRATION = re.compile(
    r"(?<![0-9A-Za-z])(?:LV)?([0-9]{11}|[0-9]{9})(?![0-9])", re.IGNORECASE
)
REGISTRATION_LENGTHS = (9, 11)
# Written legal-form prefixes/suffixes (folded) and the register type codes they denote.
LEGAL_FORMS = {
    "sia": ("SIA",),
    "sabiedriba ar ierobezotu atbildibu": ("SIA",),
    "vsia": ("SIA",),
    "valsts sabiedriba ar ierobezotu atbildibu": ("SIA",),
    "psia": ("SIA",),
    "pasvaldibas sabiedriba ar ierobezotu atbildibu": ("SIA",),
    "as": ("AS",),
    "akciju sabiedriba": ("AS",),
    "vas": ("AS",),
    "valsts akciju sabiedriba": ("AS",),
    "ik": ("IK",),
    "individualais komersants": ("IK",),
    "iu": ("IND",),
    "individualais uznemums": ("IND",),
    "zs": ("ZEM",),
    "z s": ("ZEM",),
    "zemnieku saimnieciba": ("ZEM",),
    "ks": ("KS",),
    "komanditsabiedriba": ("KS",),
    "ps": ("PS",),
    "pilnsabiedriba": ("PS",),
    "kb": ("KB",),
    "kooperativa sabiedriba": ("KB",),
    "biedriba": ("BDR",),
    "nodibinajums": ("NOD",),
}
INSOLVENCY_FORMS = {
    "INSOLVENCY": "Maksātnespējas process",
    "LEGAL_PROTECTION": "Tiesiskās aizsardzības process",
    "OUT_OF_COURT_LEGAL_PROTECTION": "Ārpustiesas tiesiskās aizsardzības process",
}
VAT, RATING, SANCTIONS = "pdb_pvnmaksataji_odata", "reitings_uznemumi", "sanctions"
INSOLVENCY = "insolvency_legal_person_proceeding"
VID_SUSPENSION = "pdb_saimndarbibaaptureta_odata"
# UR records listed in a register record summary (date field; label field or fixed label).
UR_RECORDS = {
    "liquidations": ("date_from", "liquidation_type_text", "Likvidācija"),
    "suspensions_prohibitions": ("date_from", "suspension_code_text", "Darbības ierobežojums"),
    "securing_measures": ("date_from", "securing_measure_type_text", "Nodrošinājums"),
}
RECORD_TABLES = (*UR_RECORDS, INSOLVENCY, VID_SUSPENSION, VAT, RATING, SANCTIONS)
SOURCE_TABLES = (
    "register",
    "financial_statements",
    "income_statements",
    "balance_sheets",
    *RECORD_TABLES,
)
COLUMNS = (
    "line",
    "input",
    "resolution",
    "registration_number",
    "name",
    "legal_name",
    "legal_form",
    "status",
    "registered_on",
    "terminated_on",
    "legal_address",
    "vid_territory",
    "nace_code",
    "nace_vid_year",
    "reporting_year",
    "financial_basis",
    "report_id",
    "turnover_eur",
    "profit_after_tax_eur",
    "employees",
    "equity_eur",
    "latest_report_year",
    "vat_status",
    "vat_registered_on",
    "vat_excluded_on",
    "vid_rating",
    "vid_rating_date",
    "register_records",
    "official_records",
    "vid_min_wage_period",
    "state_aid",
    "state_aid_source_date",
    "ur_sanctions_records",
    "ur_sanctions_source_file_date",
    "sanctions_list_matches",
    "sanctions_lists_checked",
    "candidates",
    "same_as_line",
    "register_source_file_date",
    "financial_source_file_date",
    "snapshot_date",
    "profile_path",
)


class ScreeningError(ValueError):
    """Invalid batch input; the message is user-facing Latvian text."""


def name_key(value):
    """Folded name tokens joined by single spaces (accent, case, quotes and punctuation ignored)."""
    folded = search_text(value).translate(QUOTE_MAP)
    return re.sub(SEPARATOR_PATTERN, " ", folded).strip()


def _split_form(key):
    """(core, written legal form) when the key starts or ends with a known form; longest form first."""
    tokens = key.split()
    for size in range(len(tokens) - 1, 0, -1):
        prefix, suffix = " ".join(tokens[:size]), " ".join(tokens[-size:])
        if prefix in LEGAL_FORMS:
            return " ".join(tokens[size:]), prefix
        if suffix in LEGAL_FORMS:
            return " ".join(tokens[:-size]), suffix
    return key, ""


def _number_entry(normalized):
    """A registration-number entry when the value is (or holds exactly one) registration number, else None."""
    compact = re.fullmatch(REGISTRATION, re.sub(r"[\s.\-]", "", normalized))
    if compact is None:
        # "Paraugenergo 40003900008": a single standalone registration number decides.
        embedded = EMBEDDED_REGISTRATION.findall(normalized)
        if len(embedded) == 1:
            return {"kind": "number", "number": embedded[0], "key": ("number", embedded[0])}
        return None
    digits = compact.group(1)
    if len(digits) in REGISTRATION_LENGTHS:
        return {"kind": "number", "number": digits, "key": ("number", digits)}
    return {"kind": "invalid", "reason": "registration_number", "key": ("invalid", digits)}


def _name_entry(value):
    """A company-name entry: core name, full name and the legal-form types it was written with."""
    folded = search_text(value).translate(QUOTE_MAP)
    full = name_key(folded)
    quoted = re.search(QUOTED_PATTERN, folded)
    if quoted:
        core = name_key(quoted.group(1))
        form = name_key(folded[: quoted.start()] + " " + folded[quoted.end() :])
    else:
        core, form = _split_form(full)
    types = LEGAL_FORMS.get(form, ())
    if not core or max(len(token) for token in core.split()) < MIN_TOKEN_LENGTH:
        return {
            "kind": "invalid",
            "reason": "short_name",
            "key": ("invalid", full or value.casefold()),
        }
    return {
        "kind": "name",
        "core": core,
        "full": full,
        "types": types,
        "key": ("name", core, types),
    }


def parse_entry(raw):
    """One pasted entry -> a lookup description, or None for a blank entry."""
    value = " ".join(str(raw).split())
    if not value:
        return None
    if len(value) > MAX_ENTRY_LENGTH:
        return {"kind": "invalid", "reason": "too_long", "key": ("invalid", value.casefold())}
    return _number_entry(unicodedata.normalize("NFKC", value)) or _name_entry(value)


def prepare(entries, choices=None):
    """De-duplicated entries in the user's order, with occurrence counts and chosen numbers."""
    if len(entries) > MAX_ENTRIES:
        raise ScreeningError(f"Vienā pārbaudē var būt līdz {MAX_COMPANIES} uzņēmumiem.")
    choices = choices or {}
    prepared, seen = [], {}
    for raw in entries:
        entry = parse_entry(raw)
        if entry is None:
            continue
        value = " ".join(str(raw).split())
        chosen = clean(choices.get(value))
        if chosen and entry["kind"] != "number":
            if not (chosen.isascii() and chosen.isdigit() and len(chosen) in REGISTRATION_LENGTHS):
                raise ScreeningError("Izvēlētais reģistrācijas numurs nav derīgs.")
            entry = {**entry, "kind": "choice", "number": chosen, "key": (*entry["key"], chosen)}
        if entry["key"] in seen:
            prepared[seen[entry["key"]]]["occurrences"] += 1
            continue
        seen[entry["key"]] = len(prepared)
        prepared.append({**entry, "input": value, "occurrences": 1})
    if len(prepared) > MAX_COMPANIES:
        raise ScreeningError(
            f"Vienā pārbaudē var būt līdz {MAX_COMPANIES} uzņēmumiem; saņemti {len(prepared)}. "
            "Sadali sarakstu vairākās daļās."
        )
    return prepared


def full_name_variants(entry):
    """Unquoted register names this entry would equal: itself, or its core with a written form.

    "Testa Avio Corporation" matches the register name "Testa Avio Corporation AS".
    """
    core, types = entry["core"], entry["types"]
    forms = [form for form, codes in LEGAL_FORMS.items() if not types or codes == types]
    return [
        entry["full"],
        *(f"{core} {form}" for form in forms),
        *(f"{form} {core}" for form in forms),
    ]


def like_pattern(core):
    """Index-assisted LIKE prefilter: the core tokens in order, anything between them."""
    return "%" + "%".join(escape_like(token) for token in core.split()) + "%"


NORMALIZED = "translate(c.search_name, :quotes, :plain_quotes)"
CORE_KEY = (
    f"btrim(regexp_replace(coalesce(substring({NORMALIZED} from :quoted), {NORMALIZED}), "
    f":separators, ' ', 'g'))"
)
FULL_KEY = f"btrim(regexp_replace({NORMALIZED}, :separators, ' ', 'g'))"
CANDIDATE_COLUMNS = f"""c.registration_number, {public_name_sql("c")} AS name, c.name AS legal_name,
    c.data->>'type_text' AS legal_form, c.status, c.address, c.registered_on"""
# Exact name matches per entry, a written legal form first; the window counts see all matches.
MATCHES_SQL = f"""SELECT p.position, m.*
    FROM unnest(CAST(:patterns AS text[]), CAST(:cores AS text[]), CAST(:fulls AS text[]),
        CAST(:types AS text[]), CAST(:variants AS text[]))
        WITH ORDINALITY AS p(pattern, core, full_key, types, variants, position)
    CROSS JOIN LATERAL (
        SELECT *, count(*) OVER () AS total, count(*) FILTER (WHERE form_match) OVER () AS form_total,
            count(*) FILTER (WHERE full_match) OVER () AS full_total
        FROM (SELECT {CANDIDATE_COLUMNS},
                (p.types = '' OR c.data->>'type' = ANY(string_to_array(p.types, ','))
                    OR {CORE_KEY} = p.full_key) AS form_match,
                {FULL_KEY} = p.full_key AS full_match
            FROM companies c
            WHERE c.search_name LIKE p.pattern ESCAPE '\\'
                AND ({CORE_KEY} IN (p.core, p.full_key)
                    OR {FULL_KEY} = ANY(string_to_array(p.variants, '|')))) matched
        ORDER BY full_match DESC, form_match DESC, status = 'active' DESC, length(name), registration_number
        LIMIT {CANDIDATE_LIMIT + 1}) m"""
# Containing-name suggestions for entries without an exact match; never selected automatically.
# Names containing the entry as whole words rank before names that merely contain its letters.
SUGGESTIONS_SQL = f"""SELECT p.position, s.*
    FROM unnest(CAST(:patterns AS text[]), CAST(:words AS text[])) WITH ORDINALITY AS p(pattern, words, position)
    CROSS JOIN LATERAL (SELECT {CANDIDATE_COLUMNS} FROM companies c
        WHERE c.search_name LIKE p.pattern ESCAPE '\\'
        ORDER BY c.status = 'active' DESC,
            ' ' || {FULL_KEY} || ' ' LIKE p.words ESCAPE '\\' DESC,
            length(c.search_name), c.registration_number
        LIMIT {CANDIDATE_LIMIT}) s"""
ROWS_SQL = f"""SELECT c.registration_number, {public_name_sql("c")} AS name, c.name AS legal_name,
        c.status, c.address, c.registered_on, c.data->>'type_text' AS legal_form,
        c.data->>'terminated' AS terminated_on, d.industry, d.industry_year, d.municipality,
        f.source_id AS report_id, r.metadata, r.income, r.balance,
        (SELECT max(l.year) FROM discovery_financials l
            WHERE l.company_number = c.registration_number) AS latest_report_year
    FROM companies c
    LEFT JOIN discovery_companies d ON d.registration_number = c.registration_number
    LEFT JOIN discovery_financials f ON f.company_number = c.registration_number AND f.year = :year
    LEFT JOIN financial_reports r ON r.company_number = f.company_number AND r.year = f.year
        AND r.source_id = f.source_id
    WHERE c.registration_number = ANY(CAST(:numbers AS text[]))"""
RECORDS_SQL = """SELECT company_number, table_name, data FROM source_records
    WHERE company_number = ANY(CAST(:numbers AS text[])) AND table_name IN :tables
    ORDER BY company_number, table_name, source_id"""


def _key_params():
    return {
        "quotes": QUOTES,
        "plain_quotes": '"' * len(QUOTES),
        "quoted": QUOTED_PATTERN,
        "separators": SEPARATOR_PATTERN,
    }


def _candidate(row):
    return {
        key: row[key]
        for key in (
            "registration_number",
            "name",
            "legal_name",
            "legal_form",
            "status",
            "address",
            "registered_on",
        )
    }


def iso_date(value):
    """ISO day from 'dd.mm.yyyy' or ISO source text; anything else unchanged, blank as None."""
    value = clean(value)
    if value is None:
        return None
    day = re.fullmatch(r"(\d{2})\.(\d{2})\.(\d{4})\.?", value)
    if day:
        return f"{day.group(3)}-{day.group(2)}-{day.group(1)}"
    return value[:10] if re.match(r"\d{4}-\d{2}-\d{2}", value) else value


def _latest(rows, field):
    dated = [row for row in rows if iso_date(row.get(field))]
    return (
        max(dated, key=lambda row: iso_date(row.get(field)))
        if dated
        else (rows[-1] if rows else None)
    )


def register_records(records):
    """Compact register record summaries; ``open`` only where the source records an end."""
    summaries = []
    proceedings = defaultdict(list)
    for row in records.get(INSOLVENCY, []):
        proceedings[row.get("proceeding_form") or ""].append(row)
    for form, rows in sorted(proceedings.items()):
        latest = _latest(rows, "proceeding_started_on")
        summaries.append({
            'kind': 'insolvency',
            'label': INSOLVENCY_FORMS.get(form, 'Maksātnespējas reģistra ieraksts'),
            'count': len(rows),
            'latest_on': iso_date(latest.get('proceeding_started_on')),
            'ended_on': iso_date(latest.get('proceeding_ended_on')),
            'open': any(not clean(row.get('proceeding_ended_on')) for row in rows),
        })  # fmt: skip
    for table, (field, label_field, fallback) in UR_RECORDS.items():
        rows = records.get(table, [])
        if rows:
            latest = _latest(rows, field)
            summaries.append({
                'kind': table,
                'label': clean(latest.get(label_field)) or fallback,
                'count': len(rows),
                'latest_on': iso_date(latest.get(field)),
                'ended_on': None,
                'open': None,
            })  # fmt: skip
    suspensions = records.get(VID_SUSPENSION, [])
    if suspensions:
        latest = _latest(suspensions, "Aizliegts_veikt_darijumus_no")
        ended = iso_date(latest.get("Aizliegts_veikt_darijumus_lidz")) or iso_date(
            latest.get("Lemuma_par_atjaunosanu_datums")
        )
        summaries.append({
            'kind': 'vid_suspension',
            'label': 'VID apturēta saimnieciskā darbība',
            'count': len(suspensions),
            'latest_on': iso_date(latest.get('Aizliegts_veikt_darijumus_no')),
            'ended_on': ended,
            'open': ended is None,
        })  # fmt: skip
    return summaries


def sanctions(rows):
    """UR sanctions-table records. A subject name is kept only for a legal-entity subject."""
    return [
        {
            "list": clean(row.get("list_text")) or clean(row.get("list")),
            "program": clean(row.get("program")),
            "entry_date": iso_date(row.get("entry_date")),
            "position": clean(row.get("position_text_lv")),
            "subject_name": clean(row.get("sanctions_subject_name"))
            if clean(row.get("sanctions_subject_legal_form_code"))
            else None,
            "registered_on": iso_date(row.get("registered_on")),
        }
        for row in rows
    ]


def _financial(row, year):
    if row["metadata"] is None:
        return None
    view = financial_view({key: row[key] for key in ("metadata", "income", "balance")})
    return {
        "year": year,
        "report_id": row["report_id"],
        "period_start": view["period_start"],
        "period_end": view["period_end"],
        "turnover": view["turnover"],
        "profit_after_tax": view["profit_after_tax"],
        "employees": view["employees"],
        "equity": view["equity"],
    }


# Official register facts summarised per company in a batch (newest list first).
OFFICIAL_FAMILIES = {
    "min_wage": "VID: darbinieku vidējā alga ≤ minimālā",
    "blacklist": "PTAC melnais saraksts",
    "decisions": "PTAC lēmumi",
    "commitments": "PTAC rakstveida apņemšanās",
}


def official_records(facts):
    """Per family: label, count, newest date and fines; minimum wage only from the newest VID list."""
    grouped = defaultdict(list)
    for fact in facts or ():
        grouped[fact["family"]].append(fact)
    summaries = []
    for family, label in OFFICIAL_FAMILIES.items():
        items = grouped.get(family, [])
        if family == "min_wage":
            items = [item for item in items if item["in_latest"]]
        if not items:
            continue
        dates = [
            item["event_on"] or item["start_on"]
            for item in items
            if item["event_on"] or item["start_on"]
        ]
        fines = [item["amount"] for item in items if item["amount"] is not None]
        summaries.append({
            'family': family,
            'label': label,
            'count': len(items),
            'latest_on': max(dates) if dates else None,
            'period_end': max((item['end_on'] for item in items if item['end_on']), default=None),
            'fines_eur': sum(fines) if fines else None,
            'source': items[0]['source'],
        })  # fmt: skip
    return summaries


def official_summary(record):
    """'PTAC lēmumi (2×, pēdējais 2026-07-16, soda naudas kopā 290000.5 EUR)' for the CSV."""
    details = [f"{record['count']}×"]
    if record["latest_on"]:
        details.append(f"pēdējais {record['latest_on']}")
    if record["fines_eur"]:
        details.append(
            f"soda {'naudas kopā' if record['count'] > 1 else 'nauda'} {csv_number(record['fines_eur'])} EUR"
        )
    return f"{record['label']} ({', '.join(details)})"


def state_aid_text(aid):
    """'De minimis atbalsts (12×, kopā 5000 EUR, pēdējais 2026-03-01; ALTUM, LIAA)' for the CSV."""
    if not aid:
        return ""
    return (
        f"De minimis atbalsts ({aid['records']}×, kopā {csv_number(aid['amount_eur'])} EUR, "
        f"pēdējais {aid['latest_on']}; {', '.join(aid['institutions'])})"
    )


def list_screening(result):
    """Compact sanctions-list screening of one company: shown matches only, plus counts."""
    if result is None:
        return None
    return {
        "counts": result["counts"],
        "matches": [
            {
                "level": m["level"],
                "strength": m["strength"],
                "evidence": m["evidence"],
                "role": m["subject"]["role_label"],
                "subject_name": m["subject"]["name"],
                "entry_name": m["entry"]["name"],
                "source": m["entry"]["source"],
                "regimes": m["entry"]["regimes"],
                "url": m["entry"]["url"],
            }
            for m in result["matches"]
        ],
    }


def company_row(row, records, year, facts=None, listed=None, aid=None):
    vat, rating = vat_view(records.get(VAT, [])), rating_view(records.get(RATING, []))
    if vat:
        vat = {
            "active": vat["active"],
            "registered_on": iso_date(vat["registered_on"]),
            "excluded_on": iso_date(vat["excluded_on"]),
        }
    if rating:
        rating = {
            "value": clean(rating["value"]),
            "description": clean(rating["description"]),
            "date": iso_date(rating["date"]),
        }
    return {
        "registration_number": row["registration_number"],
        "name": row["name"],
        "legal_name": row["legal_name"],
        "legal_form": clean(row["legal_form"]),
        "status": row["status"],
        "registered_on": clean(row["registered_on"]),
        "terminated_on": iso_date(row["terminated_on"]),
        "address": row["address"],
        "municipality": row["municipality"],
        "industry": row["industry"],
        "industry_year": row["industry_year"],
        "financial": _financial(row, year),
        "latest_report_year": row["latest_report_year"],
        "vat": vat,
        "tax_rating": rating,
        "register_records": register_records(records),
        "official_records": official_records(facts),
        "state_aid": aid,
        "sanctions": sanctions(records.get(SANCTIONS, [])),
        "sanctions_lists": list_screening(listed),
    }


def _exact_matches(conn, names):
    """MATCHES_SQL rows per name entry index."""
    params = {
        **_key_params(),
        "patterns": [like_pattern(entry["core"]) for entry in names],
        "cores": [entry["core"] for entry in names],
        "fulls": [entry["full"] for entry in names],
        "types": [",".join(entry["types"]) for entry in names],
        "variants": ["|".join(full_name_variants(entry)) for entry in names],
    }
    matches = defaultdict(list)
    for row in conn.execute(text(MATCHES_SQL), params).mappings():
        matches[row["position"] - 1].append(row)
    return matches


def _exact_count(entry, rows):
    """How many companies the entry names exactly (within its written legal form, if any)."""
    total = rows[0]["total"] if rows else 0
    form_total = rows[0]["form_total"] if rows else 0
    exact = form_total if entry["types"] else total
    if exact > 1 and not entry["types"] and rows[0]["full_total"] == 1:
        # The whole written register name (e.g. 'Paraugu rajona Testa pagasta zemnieku saimniecība "PARAUGKALNI"')
        # names one company although its quoted core is shared; that company is the exact match.
        return 1
    return exact


def _apply_matches(entry, rows):
    """Resolve the entry from its exact-match rows; returns 'unmatched' or 'inactive_exact' when undecided."""
    exact = _exact_count(entry, rows)
    if exact == 1 and rows[0]["status"] != "active":
        # A lone exact match to an inactive company is not auto-picked while
        # active companies carry a similar name; the user chooses.
        return "inactive_exact"
    if exact == 1:
        entry.update(resolution="name", number=rows[0]["registration_number"])
    elif rows:
        total = rows[0]["total"]
        entry.update(
            resolution="ambiguous",
            candidates=[_candidate(row) for row in rows[:CANDIDATE_LIMIT]],
            candidate_total=exact or total,
            form_mismatch=exact == 0,
        )
    else:
        return "unmatched"
    return None


def _suggestions(conn, lookups):
    """SUGGESTIONS_SQL candidates per lookup entry index."""
    rows = conn.execute(
        text(SUGGESTIONS_SQL),
        {
            **_key_params(),
            "patterns": [like_pattern(entry["core"]) for entry in lookups],
            "words": [f"% {escape_like(entry['core'])} %" for entry in lookups],
        },
    ).mappings()
    suggestions = defaultdict(list)
    for row in rows:
        suggestions[row["position"] - 1].append(_candidate(row))
    return suggestions


def _resolve_inactive_exact(entry, match, suggestions):
    """Pick the lone inactive exact match unless active similar names exist; then the user chooses."""
    exact = _candidate(match)
    active = [
        candidate
        for candidate in suggestions
        if candidate["status"] == "active"
        and candidate["registration_number"] != exact["registration_number"]
    ]
    if not active:
        entry.update(resolution="name", number=exact["registration_number"])
        return
    entry.update(
        resolution="ambiguous",
        candidates=[exact, *active][:CANDIDATE_LIMIT],
        candidate_total=1 + len(active),
        form_mismatch=False,
        inactive_exact=True,
    )


def resolve_names(conn, entries):
    """Exact-name matches for name entries, then suggestions where nothing matched exactly."""
    names = [entry for entry in entries if entry["kind"] == "name"]
    if not names:
        return
    matches = _exact_matches(conn, names)
    unmatched, inactive_exact = [], []
    for index, entry in enumerate(names):
        outcome = _apply_matches(entry, matches[index])
        if outcome == "unmatched":
            unmatched.append(entry)
        elif outcome == "inactive_exact":
            inactive_exact.append((entry, matches[index][0]))
    lookups = unmatched + [entry for entry, _ in inactive_exact]
    if not lookups:
        return
    suggestions = _suggestions(conn, lookups)
    for index, entry in enumerate(unmatched):
        entry.update(resolution="not_found", candidates=suggestions[index])
    for offset, (entry, match) in enumerate(inactive_exact, start=len(unmatched)):
        _resolve_inactive_exact(entry, match, suggestions[offset])


def _item(position, entry, company, first_line):
    return {
        "line": position,
        "input": entry["input"],
        "occurrences": entry["occurrences"],
        "resolution": entry["resolution"],
        "reason": entry.get("reason"),
        "candidates": entry.get("candidates", []),
        "candidate_total": entry.get("candidate_total", len(entry.get("candidates", []))),
        "form_mismatch": entry.get("form_mismatch", False),
        "inactive_exact": entry.get("inactive_exact", False),
        "company": company,
        "same_as_line": first_line,
    }


DIRECT_RESOLUTIONS = {"invalid": "invalid", "number": "registration_number", "choice": "choice"}


def _resolve_direct(entries):
    """Invalid entries, registration numbers and user choices need no name lookup."""
    for entry in entries:
        if entry["kind"] in DIRECT_RESOLUTIONS:
            entry["resolution"] = DIRECT_RESOLUTIONS[entry["kind"]]


def _company_data(conn, numbers, year):
    """Company rows and register records (by table) for the resolved numbers."""
    rows, records = {}, defaultdict(lambda: defaultdict(list))
    if not numbers:
        return rows, records
    for row in conn.execute(text(ROWS_SQL), {"numbers": numbers, "year": year}).mappings():
        rows.setdefault(row["registration_number"], row)
    statement = text(RECORDS_SQL).bindparams(bindparam("tables", expanding=True))
    for row in conn.execute(
        statement, {"numbers": numbers, "tables": list(RECORD_TABLES)}
    ).mappings():
        records[row["company_number"]][row["table_name"]].append(row["data"])
    return rows, records


def _official_facts(conn, numbers):
    """(available, facts by number, sources by key) from the official register-facts tables."""
    if not register_facts.tables_available(conn):
        return False, {}, {}
    facts = register_facts.batch_facts(conn, numbers, OFFICIAL_FAMILIES)
    return True, facts, {s["key"]: s for s in register_facts.sources(conn)}


def _items(prepared, rows, records, year, facts, listed, aid):
    """One result item per prepared entry; repeated companies point at their first line."""
    items, first_line = [], {}
    for position, entry in enumerate(prepared, start=1):
        company = None
        number = entry.get("number")
        if number and entry["resolution"] in ("registration_number", "name", "choice"):
            if number in rows:
                company = company_row(
                    rows[number],
                    records[number],
                    year,
                    facts.get(number),
                    (listed or {}).get(number),
                    aid.get(number),
                )
            else:
                entry.update(resolution="not_found", candidates=[])
        repeated = first_line.get(number) if company else None
        if company and repeated is None:
            first_line[number] = position
        items.append(_item(position, entry, company, repeated))
    return items


def _counts(items):
    counts = defaultdict(int)
    for item in items:
        counts["resolved" if item["company"] else item["resolution"]] += 1
    return {key: counts[key] for key in ("resolved", "ambiguous", "not_found", "invalid")}


def _official_sources(fact_sources):
    return {
        key: {
            k: source[k]
            for k in ("title", "publisher", "dataset_url", "source_modified_at", "acquired_at")
        }
        for key, source in fact_sources.items()
        if key.split(":")[1] in OFFICIAL_FAMILIES
    }


def _aid_source(aid_source):
    return aid_source and {
        k: aid_source[k]
        for k in ('title', 'publisher', 'dataset_url', 'licence_id', 'source_modified_at', 'acquired_at',
                  'window_start', 'latest_assigned_on')
    }  # fmt: skip


def screen(entries, year=None, choices=None):
    """Resolve and describe a batch; raises ScreeningError (422) for an over-long batch."""
    prepared = prepare(entries, choices)
    if year is None:
        year = discovery_options()["default_year"]
    with engine().connect() as conn:
        conn.execute(text(f"SET LOCAL statement_timeout='{STATEMENT_TIMEOUT}'"))
        at = ready(conn)
        provenance = snapshot(conn)
        _resolve_direct(prepared)
        resolve_names(conn, prepared)
        numbers = list(dict.fromkeys(entry["number"] for entry in prepared if entry.get("number")))
        rows, records = _company_data(conn, numbers, year)
        facts_available, facts, fact_sources = _official_facts(conn, numbers)
        aid, aid_source = state_aid_summary(conn, numbers)
        listed = screen_companies(conn, numbers) if numbers else None
        lists = checked_sources(conn) if listed is not None else []
    items = _items(prepared, rows, records, year, facts, listed, aid)
    sources = {s["name"]: s for s in provenance["sources"] if s["name"] in SOURCE_TABLES}
    return {
        "year": year,
        "snapshot_at": at.isoformat(),
        "limit": MAX_COMPANIES,
        "basis": {
            "report_type": "individual",
            "currency": "EUR",
            "period": "calendar_year",
            "year": year,
            "profit_measure": "profit_after_tax",
        },
        "checks": {
            "financial": True,
            "register": True,
            # Only the UR register's own sanctions table is in this snapshot.
            "ur_sanctions": SANCTIONS in sources,
            # Official sanctions lists (EU, UN, OFAC, UK, FID, UR risks) when imported.
            "sanctions_lists": bool(lists),
            "licences": False,
            # VID minimum-wage list and PTAC records (blacklist, decisions, commitments).
            "official_records": facts_available,
            # Finance Ministry de minimis register (aid granted in the last three fiscal years).
            "state_aid": aid_source is not None,
        },
        "official_sources": _official_sources(fact_sources),
        "state_aid_source": _aid_source(aid_source),
        "sources": sources,
        "sanctions_lists": lists,
        "counts": _counts(items),
        "items": items,
    }


def record_summary(record):
    """'Likvidācijas process (1×, kopš 2003-11-20)' — the CSV text of one register summary."""
    details = [f"{record['count']}×"]
    if record["latest_on"]:
        details.append(f"pēdējais {record['latest_on']}")
    if record["open"]:
        details.append("beigu datums nav norādīts")
    elif record["ended_on"]:
        details.append(f"beidzās {record['ended_on']}")
    return f"{record['label']} ({', '.join(details)})"


def sanction_summary(record):
    parts = [record["list"], record["program"], record["position"], record["subject_name"]]
    if record["entry_date"]:
        parts.append(f"iekļauts {record['entry_date']}")
    return " · ".join(part for part in parts if part)


def min_wage_period(company):
    record = next(
        (r for r in company.get("official_records", []) if r["family"] == "min_wage"), None
    )
    if not record or not record["latest_on"]:
        return ""
    return f"{record['latest_on']}–{record['period_end'] or ''}"


LEVEL_LABELS = {"confirmed": "apstiprināts", "strong": "stipra", "medium": "vidēja", "weak": "vāja"}


def list_match_summary(match):
    if match["strength"] == "identifier":
        kind = "atbilst identifikators"
    elif match["strength"] == "register_link":
        kind = "UR sasaiste"
    else:
        kind = f"iespējama vārda sakritība ({LEVEL_LABELS[match['level']]})"
    return f"{match['source']}: {match['entry_name']} · {match['role']} {match['subject_name']} · {kind}"


def candidate_summary(candidate):
    status = "aktīvs" if candidate["status"] == "active" else "neaktīvs"
    return f"{candidate['registration_number']} {candidate['legal_name'] or candidate['name']} ({status})"


def export_row(item, context):
    company = item["company"] or {}
    financial = company.get("financial") or {}
    vat = company.get("vat") or {}
    rating = company.get("tax_rating") or {}
    number = company.get("registration_number")
    vat_status = "" if not vat else "active" if vat["active"] else "inactive"
    return [
        str(item["line"]),
        csv_text(item["input"]),
        item["resolution"],
        number or "",
        csv_text(company.get("name")),
        csv_text(company.get("legal_name")),
        csv_text(company.get("legal_form")),
        company.get("status") or "",
        csv_date(company.get("registered_on")),
        csv_date(company.get("terminated_on")),
        csv_text(company.get("address")),
        csv_text(company.get("municipality")),
        csv_text(company.get("industry")),
        csv_text(company.get("industry_year")),
        str(context["year"]) if company and context["year"] is not None else "",
        financial_basis(context["year"]) if company else "",
        csv_text(financial.get("report_id")),
        csv_number(financial.get("turnover")),
        csv_number(financial.get("profit_after_tax")),
        csv_number(financial.get("employees")),
        csv_number(financial.get("equity")),
        csv_number(company.get("latest_report_year")),
        vat_status,
        csv_date(vat.get("registered_on")),
        csv_date(vat.get("excluded_on")),
        csv_text(rating.get("value")),
        csv_date(rating.get("date")),
        csv_text("; ".join(record_summary(r) for r in company.get("register_records", []))),
        csv_text("; ".join(official_summary(r) for r in company.get("official_records", []))),
        min_wage_period(company),
        csv_text(state_aid_text(company.get("state_aid"))),
        context["state_aid_date"] if company else "",
        csv_text("; ".join(sanction_summary(r) for r in company.get("sanctions", []))),
        context["sanctions_date"] if company else "",
        csv_text("; ".join(list_match_summary(m) for m in company["sanctions_lists"]["matches"]))
        if company.get("sanctions_lists")
        else "",
        context["lists_checked"] if company.get("sanctions_lists") else "",
        csv_text("; ".join(candidate_summary(c) for c in item["candidates"]))
        if not company
        else "",
        str(item["same_as_line"] or ""),
        context["register_date"] if company else "",
        context["financial_date"] if company else "",
        context["snapshot_date"],
        f"/company/{number}" if number else "",
    ]


def export(entries, year=None, choices=None):
    """(filename, CSV text) for a screened batch; unresolved entries keep their state."""
    result = screen(entries, year, choices)
    sources = result["sources"]

    def source_date(*names):
        dates = [csv_date(sources[name]["observed_at"]) for name in names if name in sources]
        return min(dates) if dates else ""

    context = {
        "year": result["year"],
        "snapshot_date": csv_date(result["snapshot_at"]),
        "register_date": source_date("register"),
        "financial_date": source_date(
            "financial_statements", "income_statements", "balance_sheets"
        ),
        "sanctions_date": source_date(SANCTIONS),
        "state_aid_date": csv_date(
            (result["state_aid_source"] or {}).get("source_modified_at")
            or (result["state_aid_source"] or {}).get("acquired_at")
        ),
        "lists_checked": csv_text(
            "; ".join(
                f"{s['short_title']} {csv_date(s['published_at'] or s['acquired_at'])}"
                for s in result["sanctions_lists"]
            )
        ),
    }
    body = encode([COLUMNS]) + encode(export_row(item, context) for item in result["items"])
    year = result["year"] if result["year"] is not None else "gads"
    return f"uznemumu-parbaude-{year}-dati-{context['snapshot_date']}.csv", "﻿" + body
