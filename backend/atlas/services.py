"""Reusable business services for REST and MCP. PostgreSQL only."""

from collections import defaultdict
from datetime import datetime

from sqlalchemy import text

from .companies import register_facts
from .companies.industry_catalogue import industry_name, nace_code
from .companies.wages import (
    ANNUAL_TAX,
    PAY_TAXES_WITHHELD,
    QUARTERLY_TAX,
    annual_tax_newest_first,
    wage_history,
    withhold_small_group_pay_taxes,
)
from .core.db import engine
from .core.domain import (
    clean,
    contains_pattern,
    escape_like,
    financial_view,
    latest_reports,
    number,
    search_text,
)
from .core.publication import (
    person_publication_enabled,
    require_publication,
    wage_min_employees,
)
from .core.registration_numbers import company_number_from
from .funding.deminimis import aid_count
from .funding.lad_support import support_count as rural_support_count
from .jobs import vacancies
from .persons.discovery import search_person_directory as _search_person_directory
from .persons.enrichment import ownership_percentages, role_dates
from .persons.identity_store import company_resolutions
from .persons.presentation import (
    is_legal_entity_role,
    present_people,
    without_personal_codes,
)
from .persons.professional_service import get_professional as _get_professional
from .persons.professional_service import (
    get_professional_matches as _get_professional_matches,
)
from .persons.professional_service import search_professionals as _search_professionals
from .persons.search import search_people as _search_people
from .persons.service import get_person as _get_person
from .procurement import construction_activity
from .procurement.overview import counts as procurement_overview
from .registers.environment import environment_count
from .registers.ip_rights import rights_count
from .registers.licences import licence_count
from .sanctions.service import tables_available as sanctions_available

VAT = "pdb_pvnmaksataji_odata"
RATING = "reitings_uznemumi"
DEFAULT_SOURCE_URL = "https://data.gov.lv"
UNNAMED = "Nosaukums avotā nav norādīts"
SUMMARY_COLUMNS = ("registration_number", "name", "status", "address", "registered_on")
TITLES = {
    "register_name_history": "Iepriekšējie nosaukumi",
    "equity_capitals": "Pamatkapitāls",
    "area_of_activity": "Darbības jomas",
    "liquidations": "Likvidācijas",
    "suspensions_prohibitions": "Darbības apturēšana un aizliegumi",
    "securing_measures": "Nodrošinājumi",
    "insolvency_legal_person_proceeding": "Maksātnespējas procesi",
    "special_statuses": "Īpašie statusi",
    "sanctions": "Sankciju ieraksti",
    "farm_land": "Lauksaimniecības zeme",
    "memorandum_date": "Dibināšanas dokumenti",
    "religious_affiliations": "Reliģiskā piederība",
    "areas_of_activity_of_associations_foundations": "Biedrības darbības jomas",
    "political_parties": "Politiskās partijas",
    "arbitration_list": "Šķīrējtiesu reģistrs",
    "arbitration_members": "Šķīrējtiesu sastāvs",
    "akf_data": "Ārvalstu komersanta filiāle",
    "property_investment_appraisers_list": "Mantiskā ieguldījuma vērtētāji",
    "pdb_samaksato_nodoklu_kopsummas_cet": "VID ceturkšņu nodokļi",
    "pdb_saimndarbibaaptureta_odata": "VID apturēta saimnieciskā darbība",
    "deminimis": "De minimis atbalsts",
    "ppi_public_persons_institutions": "Publisko personu iestādes",
    "ppi_delegated_entities": "Deleģētie uzdevumi",
    "members_joint_owners": "Dalībnieku kopīpašums",
    "stockholders_joint_owners": "Akcionāru kopīpašums",
    "reorganizations": "Reorganizācijas",
    "eis_contracts": "Publisko iepirkumu līgumi",
    "eu_projects": "ES fondu projekti",
}
# Tables presented in dedicated response fields rather than as generic sections.
DEDICATED_TABLES = {
    "officers",
    "members",
    "stockholders",
    "beneficial_owners",
    ANNUAL_TAX,
    RATING,
    VAT,
}
# Register sections whose rows name natural persons; left out of company-only responses.
PERSON_SECTIONS = {
    "arbitration_members",
    "members_joint_owners",
    "stockholders_joint_owners",
    "property_investment_appraisers_list",
    "beneficial_owners",
}
PERSON_NOTE = "Personu lomas apvienotas"


def coverage_notes(persons=True):
    notes = _COVERAGE_NOTES
    if not persons:
        notes = [n for n in notes if not n.startswith(PERSON_NOTE)]
    return [n.replace("{minimum}", str(wage_min_employees())) for n in notes]


_COVERAGE_NOTES = [
    "Faila datums ir vietējās avota kopijas datums, nevis apliecinājums par aktuālo stāvokli.",
    "Tukšs lauks nozīmē, ka šajā avota kopijā nav datu. Publicēta nulle tiek saglabāta.",
    (
        "Individuālie un konsolidētie pārskati netiek summēti. "
        "Vienam periodam un veidam izmantota jaunākā iesniegtā versija."
    ),
    "Vēsturiskie LVL pārskati nav pārrēķināti EUR. Nezināms mērogs netiek minēts.",
    "VID darbinieku vidējais skaits un UR gada pārskata darbinieki ir atšķirīgi rādītāji.",
    (
        "Bruto algas aplēse izmanto tā paša VID perioda samaksātās VSAOI, standarta kopējo iemaksu likmi "
        "un vidējo nodarbināto skaitu. Tie nav uzņēmuma deklarētie algu dati; mazāk nekā {minimum} nodarbinātajiem "
        "aplēse netiek rādīta. VID iemaksas noapaļo līdz 10 €, tāpēc periodā ar mazāk nekā 500 € iemaksu "
        "aplēse netiek rādīta."
    ),
    (
        "NACE kods saglabāts no VID avota. VID nenorāda klasifikatora redakciju; nozares nosaukums ņemts no "
        "CSP NACE 2 vai NACE 2.1 vārdnīcas tikai tad, ja redakcija ir skaidra (kods ir tikai vienā redakcijā, "
        "nosaukums abās sakrīt vai to nosaka VID taksācijas gads)."
    ),
    "Pašreizējā kopijā VID gada nodokļi aptver 2023.–2024. gadu; ceturkšņi — 2025. IV līdz 2026. II.",
    (
        f"{PERSON_NOTE} pēc vārda un sakrītošiem daļējiem identifikācijas datiem. Tā nav oficiāli "
        "apstiprināta identitāte; nepietiekamas vai pretrunīgas sakritības paliek atsevišķi."
    ),
    "Ierakstu neesamība risku reģistrā nav apliecinājums risku neesamībai.",
]


class CompanyNotFound(Exception):
    pass


def date_key(value):
    value = clean(value) or ""
    for fmt in ("%d.%m.%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt).isoformat()
        except ValueError:
            pass
    return value


def snapshot(conn):
    row = (
        conn.execute(text("SELECT observed_at,counts,sources FROM snapshots WHERE id=1"))
        .mappings()
        .one()
    )
    return dict(row)


def company_summary(row):
    return {key: row[key] for key in SUMMARY_COLUMNS}


# A name search that finds nothing falls back to trigram word similarity (pg_trgm ``<%``, the
# GIN index on search_name, threshold pg_trgm.word_similarity_threshold = 0.6): "paraugenergp"
# still finds Paraugenergo. Registration numbers and very short queries are never fuzzed.
SIMILAR_MIN_LENGTH = 4
SIMILAR_COUNT_CAP = 200


def _exact_condition(q):
    """Number, number prefix (digits only) or name substring; every branch can use an index."""
    # Only a digits-only query adds the prefix branch: a placeholder pattern there would be an
    # unindexable LIKE and turn every name search into a full table scan (35 ms -> under 1 ms).
    prefix = "registration_number LIKE :reg_prefix OR " if q.isascii() and q.isdigit() else ""
    return f"(registration_number = :exact OR {prefix}search_name LIKE :pattern ESCAPE '\\')"


def _exact_companies(conn, q, limit, offset):
    """(total, rows) of names containing the query, or the registration number itself."""
    pattern = contains_pattern(q)
    condition = _exact_condition(q)
    params = {
        # A pasted VAT or formatted number ("LV40003900008", "4000 390 0008") is the exact number.
        "exact": company_number_from(q) or q,
        "core_exact": q.casefold(),
        "reg_prefix": escape_like(q) + "%",
        "pattern": pattern,
        "prefix": pattern[1:],
        "limit": limit,
        "offset": offset,
    }
    total = conn.execute(
        text(f"SELECT count(*) FROM companies WHERE {condition}"), params
    ).scalar_one()
    rows = conn.execute(
        text(f"""SELECT {",".join(SUMMARY_COLUMNS)} FROM companies WHERE {condition}
            ORDER BY CASE WHEN status='active' THEN 0 ELSE 1 END, registration_number=:exact DESC,
                lower(coalesce(data->>'name_in_quotes',''))=:core_exact DESC,
                search_name LIKE :prefix ESCAPE '\\' DESC, length(name), name, registration_number
            LIMIT :limit OFFSET :offset"""),
        params,
    ).mappings()
    return total, list(rows)


def _may_be_a_typo(q):
    folded = search_text(q).strip()
    return (
        len(folded) >= SIMILAR_MIN_LENGTH
        and not company_number_from(q)
        and not folded.replace(" ", "").isdigit()
    )


def _similar_companies(conn, q, limit, offset):
    """(total capped at SIMILAR_COUNT_CAP, rows) of names most similar to the query, best first."""
    params = {
        "folded": search_text(q).strip(),
        "limit": limit,
        "offset": offset,
        "cap": SIMILAR_COUNT_CAP,
    }
    total = conn.execute(
        text(
            "SELECT count(*) FROM (SELECT 1 FROM companies WHERE :folded <% search_name LIMIT :cap) s"
        ),
        params,
    ).scalar_one()
    rows = conn.execute(
        text(f"""SELECT {",".join(SUMMARY_COLUMNS)} FROM companies WHERE :folded <% search_name
            ORDER BY word_similarity(:folded, search_name) DESC, status='active' DESC,
                length(name), name, registration_number
            LIMIT :limit OFFSET :offset"""),
        params,
    ).mappings()
    return total, list(rows)


def search_companies(q, limit=20, offset=0):
    """Companies by name or number; ``match`` is "similar" when only near-miss names were found."""
    require_publication()
    q = (q or "").strip()[:200]
    limit = max(1, min(int(limit), 50))
    offset = max(0, min(int(offset), 10000))
    result = {"items": [], "total": 0, "limit": limit, "offset": offset, "match": "exact"}
    if not q:
        return result
    with engine().connect() as conn:
        total, rows = _exact_companies(conn, q, limit, offset)
        if not total and _may_be_a_typo(q):
            total, rows = _similar_companies(conn, q, limit, offset)
            result["match"] = "similar"
    return {**result, "items": [company_summary(r) for r in rows], "total": total}


def _people(records):
    people = {
        "officers": [
            {
                "id": str(r["id"]),
                "name": r["name"] or UNNAMED,
                "position": r.get("position"),
                "representation": r.get("rights_of_representation_type"),
                "since": r.get("registered_on"),
                "raw": r,
            }
            for r in records["officers"]
        ],
        "members": [
            {
                "id": str(r["id"]),
                "name": r["name"] or UNNAMED,
                "registration_number": clean(r.get("legal_entity_registration_number"))
                if r.get("entity_type") == "LEGAL_ENTITY"
                else None,
                "shares": number(r.get("number_of_shares")),
                "nominal_value": number(r.get("share_nominal_value")),
                "currency": r.get("share_currency"),
                "since": r.get("date_from"),
                "kind": table,
                "raw": r,
            }
            for table in ("members", "stockholders")
            for r in records[table]
        ],
        "beneficial_owners": [
            {
                "id": str(r["id"]),
                "name": " ".join(filter(None, [r.get("forename"), r.get("surname")])),
                "nationality": r.get("nationality"),
                "since": r.get("registered_on"),
                "raw": r,
            }
            for r in records["beneficial_owners"]
        ],
    }
    percentages = ownership_percentages(records)
    for kind, values in people.items():
        for person in values:
            person.update(role_dates(person["raw"]))
            is_member = kind == "members" and person.get("kind") == "members"
            person["ownership_percent"] = percentages.get(person["id"]) if is_member else None
    return people


def _tax_row(r):
    return {
        "year": r["Taksacijas_gads"],
        "total_paid": number(r.get("Samaksato_VID_administreto_nodoklu_kopsumma_tukst_EUR"), 1000),
        "personal_income_tax": number(r.get("Taja_skaita_IIN"), 1000),
        "social_insurance": number(r.get("Taja_skaita_VSAOI"), 1000),
        "pay_taxes_withheld": bool(r.get(PAY_TAXES_WITHHELD)),
        "employees": number(r.get("Videjais_nodarbinato_personu_skaits_cilv")),
        "industry": clean(r.get("Pamatdarbibas_NACE_kods")),
        "raw": r,
    }


def rating_view(rows):
    if not rows:
        return None
    r = rows[-1]
    return {
        "value": r.get("Reitings"),
        "description": r.get("Skaidrojums"),
        "date": r.get("Informacijas_atjaunosanas_datums"),
    }


def vat_view(rows):
    if not rows:
        return None

    def active(row):
        return str(row.get("Aktivs")).strip().lower()

    r = max(rows, key=lambda x: (active(x) == "ir", date_key(x.get("Registrets"))))
    return {
        "number": str(r.get("Numurs")),
        "active": active(r) in ("true", "1", "1.0", "jā", "ja", "ir"),
        "registered_on": clean(r.get("Registrets")),
        "excluded_on": clean(r.get("Izslegts")),
        "raw": r,
    }


def _sections(records, sources):
    source_by_name = {s["name"]: s for s in sources}

    def section(id_, title, table, rows):
        url = source_by_name.get(table, {}).get("url", DEFAULT_SOURCE_URL)
        return {"id": id_, "title": title, "source": url, "rows": rows}

    sections = [
        section(table, TITLES.get(table, table), table, rows)
        for table, rows in records.items()
        if rows and table not in DEDICATED_TABLES
    ]
    if len(records[VAT]) > 1:
        sections.append(section("vat_history", "PVN reģistrācijas vēsture", VAT, records[VAT]))
    return sections


def _legal_entities_only(people):
    """Company-only mode: keep organisations holding roles, drop every natural person."""
    return {
        kind: [p for p in values if is_legal_entity_role(p.get("kind") or kind, p["raw"])]
        for kind, values in people.items()
    }


def _company_row(conn, registration_number):
    row = (
        conn.execute(
            text(
                f"SELECT {','.join(SUMMARY_COLUMNS)},data FROM companies WHERE registration_number=:reg"
            ),
            {"reg": registration_number},
        )
        .mappings()
        .first()
    )
    if row is None:
        raise CompanyNotFound(registration_number)
    return row


def _source_records(conn, registration_number):
    """Register and supplemental rows of one company by table, cleaned for publication."""
    records = defaultdict(list)
    rows = conn.execute(
        text("""SELECT table_name,data FROM source_records WHERE company_number=:reg
            ORDER BY table_name,source_id"""),
        {"reg": registration_number},
    ).mappings()
    for r in rows:
        # Rows imported before the importer withheld every personal-code-shaped party number.
        data = (
            without_personal_codes(r["data"]) if r["table_name"] == "eis_contracts" else r["data"]
        )
        records[r["table_name"]].append(data)
    # Pay-linked VID taxes of very small staff are withheld everywhere the rows appear (taxes, raw, sections).
    for table in (ANNUAL_TAX, QUARTERLY_TAX):
        records[table] = [withhold_small_group_pay_taxes(r) for r in records[table]]
    # De minimis aid has its own tables and tab; a leftover register copy is never shown.
    records.pop("deminimis", None)
    return records


def _financial_reports(conn, registration_number):
    return [
        dict(r)
        for r in conn.execute(
            text("""SELECT metadata,income,balance,cash_flow FROM financial_reports
                WHERE company_number=:reg ORDER BY year DESC"""),
            {"reg": registration_number},
        ).mappings()
    ]


def _funding_count(conn, registration_number):
    if not conn.execute(text("SELECT to_regclass('funding_participants')")).scalar():
        return None
    return conn.execute(
        text(
            "SELECT count(DISTINCT project_id) FROM funding_participants WHERE company_number=:reg"
        ),
        {"reg": registration_number},
    ).scalar_one()


def _related_counts(conn, reg):
    """How much each other source holds about the company; the page shows a tab only when there is something."""
    return {
        "funding_count": _funding_count(conn, reg),
        "licence_count": licence_count(conn, reg),
        "ip_rights_count": rights_count(conn, reg),
        "rural_support_count": rural_support_count(conn, reg),
        "environment_count": environment_count(conn, reg),
        "state_aid_count": aid_count(conn, reg),
        "register_facts": register_facts.overview(conn, reg),
        "vacancy_count": vacancies.open_count(conn, reg),
        "vacancy_history": vacancies.ever_listed(conn, reg),
        "sanctions_lists": sanctions_available(conn),
        "procurement_activity": procurement_overview(conn, reg),
        "construction_register": construction_activity.overview(conn, reg),
    }


def _company_view(row, tax):
    d = row["data"]
    # The same row (and code rule) as the discovery index, rankings and comparisons.
    industry = nace_code(tax[0].get("Pamatdarbibas_NACE_kods")) if tax else None
    industry_label, industry_classification = industry_name(
        industry, tax[0].get("Taksacijas_gads") if tax else None
    )
    return {
        **company_summary(row),
        "industry_label": industry_label,
        "industry_classification": industry_classification,
        "terminated_on": clean(d.get("terminated")),
        "closed_on": clean(d.get("closed")),
        "legal_form": d.get("type_text"),
        "register": d.get("regtype_text"),
        "sepa": d.get("sepa"),
        "industry": industry,
        "raw": d,
    }


def _published_people(records, resolutions, persons):
    """Role groups, plus the records left once natural persons are withheld (company-only mode)."""
    people = _people(records)
    if not persons:
        # After _people: ownership percentages need every holder to reconcile.
        people = _legal_entities_only(people)
        records = defaultdict(
            list, {t: rows for t, rows in records.items() if t not in PERSON_SECTIONS}
        )
    people["groups"] = present_people(people, resolutions)
    people["withheld"] = not persons
    return people, records


def _relevant_sources(records, has_reports, persons):
    """Sources consulted for the response; dedicated fields are listed even when they hold no rows."""
    relevant = {"register", *records, *DEDICATED_TABLES} - (
        PERSON_SECTIONS if not persons else set()
    )
    if has_reports:
        relevant.update(
            ("financial_statements", "income_statements", "balance_sheets", "cash_flow_statements")
        )
    return relevant


def get_company(registration_number):
    # Without person approval the response omits natural persons (role groups
    # and supplemental registry rows alike) but stays available.
    require_publication()
    persons = person_publication_enabled()
    with engine().connect() as conn:
        row = _company_row(conn, registration_number)
        records = _source_records(conn, registration_number)
        reports = _financial_reports(conn, registration_number)
        provenance = snapshot(conn)
        resolutions = company_resolutions(conn, registration_number) if persons else {}
        counts = _related_counts(conn, registration_number)
    tax = annual_tax_newest_first(records[ANNUAL_TAX])
    people, records = _published_people(records, resolutions, persons)
    financials = [financial_view(r) for r in latest_reports(reports)]
    observed_at = provenance["observed_at"].isoformat()
    sources = provenance["sources"]
    relevant = _relevant_sources(records, bool(reports), persons)
    return {
        **counts,
        "company": _company_view(row, tax),
        "financials": financials,
        "people": people,
        "taxes": [_tax_row(r) for r in tax],
        "wages": wage_history(records[ANNUAL_TAX], records[QUARTERLY_TAX], observed_at, sources),
        "rating": rating_view(records[RATING]),
        "vat": vat_view(records[VAT]),
        "sections": _sections(records, sources),
        "sources": [s for s in sources if s["name"] in relevant],
        "coverage": {
            "snapshot_at": observed_at,
            "financial_count": len(financials),
            "notes": coverage_notes(persons),
        },
    }


def get_financials(registration_number):
    """The company's published financial reports alone (the CSV export), without the rest of the profile."""
    require_publication()
    with engine().connect() as conn:
        _company_row(conn, registration_number)
        reports = _financial_reports(conn, registration_number)
    return [financial_view(r) for r in latest_reports(reports)]


def get_relationships(registration_number, depth=1):
    require_publication()
    persons = person_publication_enabled()
    from .companies.relationship_network import NOTES, GraphSource, expand_network

    with engine().connect() as conn:
        name = conn.execute(
            text("SELECT name FROM companies WHERE registration_number=:reg"),
            {"reg": registration_number},
        ).scalar_one_or_none()
        if name is None:
            raise CompanyNotFound(registration_number)
        root = {
            "id": f"company:{registration_number}",
            "label": name,
            "type": "company",
            "registration_number": registration_number,
            "person_ref": None,
        }
        # The first note describes person matching, which company-only mode omits.
        return expand_network(
            root, GraphSource(conn, persons).neighbors, depth, notes=NOTES if persons else NOTES[1:]
        )


def health():
    with engine().connect() as conn:
        s = snapshot(conn)
    return {
        "status": "ok",
        "companies": s["counts"]["companies"],
        "snapshot_at": s["observed_at"].isoformat(),
    }


def search_people(q, limit=20, offset=0):
    require_publication(person=True)
    return _search_people(q, limit, offset)


def get_person(reference, limit=20, offset=0, candidate_offset=0):
    # This response includes professional_matches even for a UR role profile.
    require_publication(person=True, professional=True)
    return _get_person(reference, limit, offset, candidate_offset)


def search_person_directory(q, limit=20, offset=0):
    # Directory results combine UR roles with professional profiles and matches.
    require_publication(person=True, professional=True)
    return _search_person_directory(q, limit, offset)


def search_professionals(q, limit=20, offset=0):
    require_publication(person=True, professional=True)
    return _search_professionals(q, limit, offset)


def get_professional(
    reference, limit=50, affiliation_offset=0, credential_offset=0, history_offset=0
):
    require_publication(person=True, professional=True)
    return _get_professional(
        reference, limit, affiliation_offset, credential_offset, history_offset
    )


def get_professional_matches(reference, limit=20, offset=0):
    require_publication(person=True, professional=True)
    return _get_professional_matches(reference, limit, offset)
