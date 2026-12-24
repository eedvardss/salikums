"""Hronoloģija: dated register events built only from published source dates.

Every event carries the date exactly as a source field publishes it and says
which date that is (registration, effective date, document date …). Records
without a usable date are counted, never dated by inference. UR role and capital
files describe the current state, so a missing row is never read as a removal.
Personal codes and birth data are not part of these source rows; person links
use only the existing source-occurrence ``person_ref``.
"""

import re
from datetime import date

from sqlalchemy import text

from ..core.db import engine
from ..core.domain import clean, number
from ..funding import deminimis
from ..persons.presentation import (
    PERSON_TABLES,
    PersonNotFound,
    display_name,
    is_legal_entity_role,
    parse_reference,
    person_reference,
)
from . import register_facts

COMPANY_TABLES = (
    *PERSON_TABLES,
    "equity_capitals",
    "register_name_history",
    "reorganizations",
    "memorandum_date",
    "liquidations",
    "insolvency_legal_person_proceeding",
    "suspensions_prohibitions",
    "securing_measures",
    "sanctions",
    "pdb_pvnmaksataji_odata",
)
# A company with an unusually long register history is still read in one bounded query.
MAX_SOURCE_ROWS = 20000
MAX_LIMIT = 100
MAX_OFFSET = 10000
EARLIEST_YEAR = 1800  # Earlier values are data-entry errors such as "0119-12-09".

DATE_KINDS = {
    "registered": "Reģistrēts",
    "effective": "Spēkā no",
    "document": "Dokumenta datums",
    "started": "Sākts",
    "ended": "Beidzies",
    "until": "Lietots līdz",
    "listed": "Iekļauts sarakstā",
    "decision": "Lēmuma datums",
    "received": "Saņemta",
    "assigned": "Piešķirts",
    "period": "Periods no",
    "period_end": "Periods līdz",
}
CATEGORIES = {
    "registered": "register",
    "memorandum": "register",
    "name_change": "register",
    "reorganization": "register",
    "vat_registered": "tax",
    "vat_excluded": "tax",
    "officer": "people",
    "member": "ownership",
    "stockholder": "ownership",
    "beneficial_owner": "ownership",
    "capital": "capital",
    "terminated": "status",
    "liquidation": "status",
    "insolvency_started": "status",
    "insolvency_ended": "status",
    "suspension": "status",
    "securing_measure": "status",
    "sanction": "status",
    "min_wage": "tax",
    "ptac_blacklist": "authority",
    "ptac_decision": "authority",
    "ptac_commitment": "authority",
    "iub_complaint": "authority",
    "public_benefit": "register",
    "interest_representative": "register",
    "state_aid": "support",
}
LABELS = {
    "registered": "Uzņēmums reģistrēts",
    "terminated": "Darbība izbeigta",
    "memorandum": "Dibināšanas dokuments",
    "name_change": "Iepriekšējais nosaukums",
    "capital": "Pamatkapitāls",
    "officer": "Amatpersona",
    "member": "Dalībnieks",
    "stockholder": "Akcionārs",
    "beneficial_owner": "Patiesais labuma guvējs",
    "reorganization": "Reorganizācija",
    "liquidation": "Likvidācija",
    "insolvency_started": "Sākts process tiesā",
    "insolvency_ended": "Process tiesā beidzies",
    "suspension": "Darbības apturēšana vai aizliegums",
    "securing_measure": "Nodrošinājuma līdzeklis",
    "sanction": "Sankciju saraksta ieraksts",
    "vat_registered": "Reģistrēts PVN maksātāju reģistrā",
    "vat_excluded": "Izslēgts no PVN maksātāju reģistra",
    "min_wage": "VID sarakstā: darbinieku vidējā alga ≤ minimālā",
    "ptac_blacklist": "PTAC melnais saraksts",
    "ptac_decision": "PTAC lēmums",
    "ptac_commitment": "Rakstveida apņemšanās PTAC",
    "iub_complaint": "Sūdzība IUB",
    "public_benefit": "Sabiedriskā labuma organizācijas statuss",
    "interest_representative": "Iekļauts interešu pārstāvju sarakstā",
    "state_aid": "De minimis atbalsts",
}
# Same-day order, newest first: an end/status change above roles, registration last.
TYPE_ORDER = {
    kind: rank
    for rank, kind in enumerate((
        "terminated", "liquidation", "insolvency_ended", "insolvency_started", "suspension",
        "securing_measure", "sanction", "ptac_blacklist", "ptac_decision", "ptac_commitment", "iub_complaint",
        "min_wage", "public_benefit", "interest_representative", "state_aid", "reorganization", "name_change", "capital",
        "beneficial_owner", "stockholder", "member", "officer", "vat_excluded", "vat_registered",
        "memorandum", "registered",
    ))
}  # fmt: skip
POSITIONS = {
    "CHAIR_OF_BOARD": "Valdes priekšsēdētājs",
    "DEPUTY_CHAIR_OF_BOARD": "Valdes priekšsēdētāja vietnieks",
    "BOARD_MEMBER": "Valdes loceklis",
    "MEMBER_OF_BOARD": "Valdes loceklis",
    "CHAIR_OF_COUNCIL": "Padomes priekšsēdētājs",
    "CHAIR_OF_SUPERVISORY_BOARD": "Padomes priekšsēdētājs",
    "DEPUTY_CHAIR_OF_COUNCIL": "Padomes priekšsēdētāja vietnieks",
    "MEMBER_OF_COUNCIL": "Padomes loceklis",
    "LIQUIDATOR": "Likvidators",
    "REPRESENTATIVE_OF_THE_LIQUIDATOR": "Likvidatora pārstāvis",
    "PROCURIST": "Prokūrists",
    "OWNER": "Īpašnieks",
    "CO_OWNER": "Līdzīpašnieks",
    "ADMINISTRATOR": "Administrators",
    "AUTHORISED_REPRESENTATIVE": "Pilnvarotā persona",
    "PRESIDENT": "Prezidents",
    "MANAGER": "Vadītājs",
    "MANAGING_DIRECTOR": "Rīkotājdirektors",
    "ESTATE_TRUSTEE": "Mantojuma aizgādnis",
    "REPRESENTATIVE_MANAGER": "Pārstāvis",
    "MEMBER": "Loceklis",
}
GOVERNING_BODIES = {
    "EXECUTIVE_BOARD": "Valde",
    "EXECUTIVE_BODY": "Izpildinstitūcija",
    "MANAGEMENT_BODY": "Pārvaldes institūcija",
    "SUPERVISORY_BOARD": "Padome",
    "LIQUIDATION_COMMITTEE": "Likvidācijas komisija",
    "EXECUTIVE_COMMITTEE": "Izpildkomiteja",
    "DIRECTORATE": "Direkcija",
    "SENATE": "Senāts",
    "AUDITOR": "Revidents",
}
PROCEEDINGS = {
    "INSOLVENCY": "Maksātnespējas process",
    "LEGAL_PROTECTION": "Tiesiskās aizsardzības process",
    "OUT_OF_COURT_LEGAL_PROTECTION": "Ārpustiesas tiesiskās aizsardzības process",
}
COMPANY_NOTES = (
    "Hronoloģijā redzami tikai notikumi ar datumu UR datu kopijā; vēsturiskie ieraksti var būt nepilnīgi.",
    (
        "Amatpersonu, dalībnieku, akcionāru, patieso labuma guvēju un pamatkapitāla datnes rāda pašreizējo "
        "stāvokli. Iepriekšējās lomas un to beigas tajās nav publicētas, tāpēc šeit neparādās."
    ),
    (
        "Reģistrācijas datums ir UR ieraksta datums; vecākiem ierakstiem tas var atšķirties no faktiskā "
        "iecelšanas vai lēmuma datuma. Ja avotā ir arī spēkā stāšanās vai dokumenta datums, abi norādīti atsevišķi."
    ),
    "Gada pārskati nav iekļauti: finanšu datu kopā publicēts tikai ieraksta izveides laiks, nevis iesniegšanas datums.",
    "PVN reģistrācijas notikumi ir no VID PVN maksātāju reģistra.",
    (
        "VID, PTAC, IUB un UR sarakstu notikumi ir no šo iestāžu atvērtajiem datiem un rāda tikai to, ka "
        "ieraksts publicēts. VID minimālās algas saraksts rāda tikai periodus, kas publicēti kopš importa sākuma."
    ),
    (
        "De minimis atbalsts ir no Finanšu ministrijas reģistra, kas rāda kārtējo un divus iepriekšējos fiskālos gadus; "
        "datums ir atbalsta piešķiršanas datums."
    ),
)
PERSON_NOTES = (
    "Hronoloģijā redzami tikai notikumi ar datumu UR datu kopijā; vēsturiskie ieraksti var būt nepilnīgi.",
    "UR publicē pašreizējās lomas: beigušās lomas un iepriekšējie uzņēmumi šeit neparādās.",
    (
        "Reģistrācijas datums ir UR ieraksta datums; vecākiem ierakstiem tas var atšķirties no faktiskā "
        "iecelšanas datuma."
    ),
)
_REG = re.compile(r"\d{11}")


def source_date(value):
    """An ISO date from a published value, or None. Never guessed or repaired."""
    value = clean(value)
    if not value:
        return None
    match = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})(?:[ T].*)?", value) or re.fullmatch(
        r"(\d{2})\.(\d{2})\.(\d{4})\.?", value
    )
    if not match:
        return None
    parts = match.groups()
    year, month, day = parts if len(parts[0]) == 4 else parts[::-1]
    try:
        parsed = date(int(year), int(month), int(day))
    except ValueError:
        return None
    return parsed.isoformat() if parsed.year >= EARLIEST_YEAR else None


def company_ref(registration_number):
    value = clean(registration_number)
    return value if value and _REG.fullmatch(value) else None


def event(kind, table, record_id, dates, **fields):
    """One event; ``dates`` is [(kind, raw value)] with the primary date first.

    Returns None when no listed date is usable. Secondary dates appear only when
    they are usable and differ from the primary date.
    """
    usable = [(k, d) for k, d in ((k, source_date(v)) for k, v in dates) if d]
    if not usable:
        return None
    (date_kind, primary), *rest = usable
    other = [{"kind": k, "label": DATE_KINDS[k], "date": d} for k, d in rest if d != primary]
    return {
        "id": f"{table}:{record_id}:{kind}",
        "type": kind,
        "category": CATEGORIES[kind],
        "label": LABELS[kind],
        "date": primary,
        "date_kind": date_kind,
        "date_label": DATE_KINDS[date_kind],
        "other_dates": other,
        "party": None,
        "role": None,
        "detail": None,
        "flow": None,
        "shares": None,
        "votes": None,
        "amount": None,
        "currency": None,
        "source": {"table": table, "record_id": str(record_id)},
        **fields,
    }


def officer_role(record):
    position = clean(record.get("position"))
    body = clean(record.get("governing_body"))
    if position:
        return POSITIONS.get(position, position)
    return GOVERNING_BODIES.get(body, body) if body else None


def role_event(table, record, party):
    """A role record's event; ``party`` is whoever is shown next to it."""
    record_id = record.get("id")
    if record_id is None:
        return None
    if table == "officers":
        return event("officer", table, record_id, [("registered", record.get("registered_on"))],
                     party=party, role=officer_role(record))  # fmt: skip
    if table == "beneficial_owners":
        return event(
            "beneficial_owner",
            table,
            record_id,
            [("registered", record.get("registered_on"))],
            party=party,
        )
    kind = "member" if table == "members" else "stockholder"
    return event(
        kind, table, record_id,
        [("effective", record.get("date_from")), ("registered", record.get("registered_on"))],
        party=party,
        shares=number(record.get("number_of_shares")),
        votes=number(record.get("votes")) if table == "stockholders" else None,
        amount=number(record.get("share_nominal_value")),
        currency=clean(record.get("share_currency")),
    )  # fmt: skip


def role_party(table, company, record, resolutions):
    """The person or company holding a role, linked only through existing references."""
    entity = record.get("entity_type")
    reference = person_reference(table, company, record)
    resolution = resolutions.get(reference) if reference else None
    name = resolution["display_name"] if resolution else display_name(record, {})
    registration = (
        company_ref(record.get("legal_entity_registration_number"))
        if entity == "LEGAL_ENTITY"
        else None
    )
    return {
        "name": name,
        "kind": "person"
        if table == "beneficial_owners" or entity == "NATURAL_PERSON"
        else "entity",
        "registration_number": registration,
        "person_ref": reference,
    }


def company_events(company, records, *, resolutions=None, company_names=None):
    """All dated events for one company.

    ``company``: {registration_number, name, registered_on, data}.
    ``records``: iterable of (table_name, source_id, data).
    Returns (events newest first, count of source records without a usable date).
    """
    resolutions = resolutions or {}
    company_names = company_names or {}
    reg = company["registration_number"]
    data = company.get("data") or {}
    events = [
        event(
            "registered",
            "register",
            reg,
            [("registered", company.get("registered_on") or data.get("registered"))],
        ),
        event("terminated", "register", reg, [("registered", data.get("terminated"))]),
    ]
    undated = 0
    for table, source_id, record in records:
        produced = _record_events(reg, table, source_id, record, resolutions, company_names)
        if produced is None:
            continue  # Not an event-bearing record (e.g. another company's row).
        produced = [e for e in produced if e]
        if not produced:
            undated += 1
        events.extend(produced)
    return order([e for e in events if e]), undated


def _named(registration, names):
    reg = clean(registration)
    if not reg:
        return None
    return {
        "registration_number": reg if _REG.fullmatch(reg) else None,
        "code": reg,
        "name": names.get(reg),
    }


def _joined(separator, *values):
    """Non-empty cleaned values joined by ``separator``; None when nothing is left."""
    return separator.join(filter(None, (clean(value) for value in values))) or None


def _capital_events(reg, table, source_id, record, names):
    return [event("capital", table, source_id, [("effective", record.get("date_from"))],
                  detail=clean(record.get("equity_capital_type_text")),
                  amount=number(record.get("amount")), currency=clean(record.get("currency")))]  # fmt: skip


def _name_change_events(reg, table, source_id, record, names):
    return [event("name_change", table, source_id, [("until", record.get("date_to"))],
                  detail=clean(record.get("name")))]  # fmt: skip


def _memorandum_events(reg, table, source_id, record, names):
    return [event("memorandum", table, source_id,
                  [("document", record.get("document_date")), ("registered", record.get("registered_on"))])]  # fmt: skip


def _reorganization_events(reg, table, source_id, record, names):
    before, after = (
        clean(record.get("source_entity_regcode")),
        clean(record.get("final_entity_regcode")),
    )
    if reg not in (before, after):
        return None
    return [event("reorganization", table, source_id, [("registered", record.get("registered"))],
                  detail=clean(record.get("reorganization_type_text")),
                  flow={"from": _named(before, names), "to": _named(after, names)})]  # fmt: skip


def _liquidation_events(reg, table, source_id, record, names):
    detail = _joined(
        " — ", record.get("liquidation_type_text"), record.get("grounds_for_liquidation")
    )
    return [event("liquidation", table, source_id,
                  [("effective", record.get("date_from")), ("registered", record.get("registered_on"))],
                  detail=detail)]  # fmt: skip


def _insolvency_events(reg, table, source_id, record, names):
    if clean(record.get("debtor_registration_number")) not in (None, reg):
        return None
    form = clean(record.get("proceeding_form"))
    process = PROCEEDINGS.get(form, form)
    court = clean(record.get("court_name"))
    return [
        event("insolvency_started", table, source_id, [("started", record.get("proceeding_started_on"))],
              role=process, detail=court),
        event("insolvency_ended", table, source_id, [("ended", record.get("proceeding_ended_on"))],
              role=process, detail=clean(record.get("proceeding_resolution_name"))),
    ]  # fmt: skip


def _suspension_events(reg, table, source_id, record, names):
    detail = _joined(" — ", record.get("suspension_code_text"), record.get("ground_for"))
    return [
        event(
            "suspension", table, source_id, [("effective", record.get("date_from"))], detail=detail
        )
    ]


def _securing_measure_events(reg, table, source_id, record, names):
    detail = _joined(" — ", record.get("securing_measure_type_text"), record.get("type_details"))
    return [event("securing_measure", table, source_id, [("effective", record.get("date_from"))],
                  detail=detail, role=clean(record.get("institution_name")))]  # fmt: skip


def _sanction_events(reg, table, source_id, record, names):
    detail = _joined(" · ", record.get("list_text"), record.get("program"))
    return [event("sanction", table, source_id,
                  [("listed", record.get("entry_date")), ("registered", record.get("registered_on"))],
                  detail=detail)]  # fmt: skip


def _vat_events(reg, table, source_id, record, names):
    number_ = clean(record.get("Numurs"))
    return [
        event(
            "vat_registered",
            table,
            source_id,
            [("registered", record.get("Registrets"))],
            detail=number_,
        ),
        event(
            "vat_excluded",
            table,
            source_id,
            [("effective", record.get("Izslegts"))],
            detail=number_,
        ),
    ]


# Register table -> builder of that record's events (None: the row is not about this company).
RECORD_EVENTS = {
    "equity_capitals": _capital_events,
    "register_name_history": _name_change_events,
    "memorandum_date": _memorandum_events,
    "reorganizations": _reorganization_events,
    "liquidations": _liquidation_events,
    "insolvency_legal_person_proceeding": _insolvency_events,
    "suspensions_prohibitions": _suspension_events,
    "securing_measures": _securing_measure_events,
    "sanctions": _sanction_events,
    "pdb_pvnmaksataji_odata": _vat_events,
}


def _record_events(reg, table, source_id, record, resolutions, names):
    if table in PERSON_TABLES:
        return [role_event(table, record, role_party(table, reg, record, resolutions))]
    builder = RECORD_EVENTS.get(table)
    return builder(reg, table, source_id, record, names) if builder else None


COMPLAINT_LABELS = {
    "buyer": "Sūdzība par iepirkumu (IUB)",
    "complainant": "Iesniegta sūdzība (IUB)",
}
MAX_DETAIL = 280


def _short(value):
    value = " ".join((value or "").split())
    return value if len(value) <= MAX_DETAIL else value[: MAX_DETAIL - 1].rstrip() + "…"


def _min_wage_events(kind, source, fact):
    period = [("period", fact["start_on"]), ("period_end", fact["end_on"])]
    return [event(kind, source, fact["record_number"], period)]


def _ptac_events(kind, source, fact):
    details = fact.get("details") or {}
    reference = details.get("reference")
    parts = [
        fact.get("title"),
        f"Nr. {reference}" if reference else None,
        fact.get("status_label"),
        details.get("description") if kind == "ptac_blacklist" else None,
    ]
    return [
        event(
            kind,
            source,
            fact["record_number"],
            [("decision", fact["event_on"])],
            detail=_short(" · ".join(filter(None, parts))) or None,
            amount=fact.get("amount"),
            currency=fact.get("currency"),
        )
    ]


def _complaint_events(kind, source, fact):
    details = fact.get("details") or {}
    counterpart = details.get("counterpart_name")
    party = role = None
    if counterpart:
        party = {
            "name": counterpart,
            "kind": "entity",
            "registration_number": company_ref(details.get("counterpart_number")),
            "person_ref": None,
        }
        role = (details.get("counterpart_role") or "").lower() or None
    parts = (fact.get("title"), details.get("procurement_id"), fact.get("status_label"))
    return [
        event(
            kind,
            source,
            fact["record_number"],
            [("received", fact["event_on"])],
            party=party,
            label=COMPLAINT_LABELS.get(fact.get("role"), LABELS[kind]),
            role=role,
            detail=_short(" · ".join(filter(None, parts))) or None,
        )
    ]


def _public_benefit_events(kind, source, fact):
    decisions = (fact.get("details") or {}).get("decisions") or []
    return [
        event(
            kind,
            source,
            f"{fact['record_number']}:{position}",
            [
                ("effective", decision.get("effective_on")),
                ("decision", decision.get("decided_on")),
            ],
            detail=decision.get("decision"),
        )
        for position, decision in enumerate(decisions)
    ]


def _interest_representative_events(kind, source, fact):
    return [event(kind, source, fact["record_number"], [("listed", fact["start_on"])])]


# Register-fact family -> (event type, builder of that fact's events).
FACT_EVENTS = {
    "min_wage": ("min_wage", _min_wage_events),
    "blacklist": ("ptac_blacklist", _ptac_events),
    "decisions": ("ptac_decision", _ptac_events),
    "commitments": ("ptac_commitment", _ptac_events),
    "complaints": ("iub_complaint", _complaint_events),
    "public_benefit": ("public_benefit", _public_benefit_events),
    "interest_representatives": ("interest_representative", _interest_representative_events),
}


def fact_events(facts):
    """Events from official register facts (``register_facts.item_view`` rows)."""
    events = []
    for fact in facts:
        if fact["family"] in FACT_EVENTS:
            kind, build = FACT_EVENTS[fact["family"]]
            events += build(kind, fact["source"], fact)
    return [e for e in events if e]


def aid_events(rows):
    """One event per de minimis record (``deminimis.company_rows`` items), dated by the grant."""
    return [
        event(
            "state_aid",
            "deminimis",
            row["id"],
            [("assigned", row["assigned_on"])],
            detail=_short(
                " · ".join(
                    filter(None, (row["institution_short"] or row["institution"], row["programme"]))
                )
            ),
            amount=row["amount"],
            currency=row["currency"],
        )
        for row in rows
    ]


def order(events):
    """Newest first; same-day ties in a stable, readable type order."""
    ordered = sorted(
        events,
        key=lambda e: (TYPE_ORDER[e["type"]], (e.get("party") or {}).get("name") or "", e["id"]),
    )
    return sorted(ordered, key=lambda e: e["date"], reverse=True)


def year_counts(events):
    counts = {}
    for item in events:
        year = int(item["date"][:4])
        counts[year] = counts.get(year, 0) + 1
    return [{"year": year, "count": count} for year, count in sorted(counts.items(), reverse=True)]


def page(events, limit, offset):
    limit = max(1, min(int(limit), MAX_LIMIT))
    offset = max(0, min(int(offset), MAX_OFFSET))
    items = events[offset : offset + limit]
    return {
        "items": items,
        "total": len(events),
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(items) < len(events),
        "years": year_counts(events),
    }


def _sources(conn, tables):
    snapshot = (
        conn.execute(text("SELECT observed_at,sources FROM snapshots WHERE id=1")).mappings().one()
    )
    seen, sources = set(), []
    for source in snapshot["sources"]:
        if source["name"] in tables and source["name"] not in seen:
            seen.add(source["name"])
            sources.append({k: source.get(k) for k in ("name", "url", "observed_at")})
    return snapshot["observed_at"].isoformat(), sources


class CompanyMissing(Exception):
    pass


def _company_records(conn, registration_number, persons):
    """((table, source id, data) rows, truncated); natural persons' rows only with ``persons``."""
    rows = conn.execute(
        text("""SELECT table_name,source_id,data FROM source_records
            WHERE company_number=:reg AND table_name=ANY(:tables)
            ORDER BY table_name,source_id LIMIT :cap"""),
        {
            "reg": registration_number,
            "tables": list(COMPANY_TABLES),
            "cap": MAX_SOURCE_ROWS + 1,
        },
    ).all()
    records = [
        (r.table_name, r.source_id, r.data)
        for r in rows[:MAX_SOURCE_ROWS]
        if persons
        or r.table_name not in PERSON_TABLES
        or is_legal_entity_role(r.table_name, r.data)
    ]
    return records, len(rows) > MAX_SOURCE_ROWS


def _reorganized_company_names(conn, company, records):
    """{number: name} of the company itself and every company it merged with or split from."""
    reg = company["registration_number"]
    others = {
        clean(data.get(side))
        for table, _, data in records
        if table == "reorganizations"
        for side in ("source_entity_regcode", "final_entity_regcode")
    } - {None, reg}
    names = {reg: company["name"]}
    if others:
        names.update(
            conn.execute(
                text(
                    "SELECT registration_number,name FROM companies WHERE registration_number=ANY(:codes)"
                ),
                {"codes": sorted(others)},
            ).all()
        )
    return names


def _person_display_names(conn, registration_number):
    rows = conn.execute(
        text("""SELECT reference,display_name FROM atlas_private.person_evidence
            WHERE company_number=:reg"""),
        {"reg": registration_number},
    ).mappings()
    return {row["reference"]: dict(row) for row in rows}


def _source_entry(source):
    """A register-fact or de minimis source in the shape of the snapshot's own sources."""
    return {
        "name": source["key"],
        "url": source["dataset_url"],
        "observed_at": source["source_modified_at"] or source["acquired_at"],
    }


def _register_facts(conn, registration_number):
    """(facts, the sources that published them)."""
    if not register_facts.tables_available(conn):
        return [], []
    facts = register_facts.company_facts(conn, registration_number)
    used = {fact["source"] for fact in facts}
    return facts, [_source_entry(s) for s in register_facts.sources(conn) if s["key"] in used]


def _state_aid(conn, registration_number, persons):
    """(de minimis awards, their source)."""
    awards = deminimis.company_rows(conn, registration_number, deminimis.CHRONOLOGY_ITEMS, persons)
    source = deminimis.source_view(conn) if awards else None
    return awards, [_source_entry(source)] if source else []


def load_company(registration_number, limit=50, offset=0, persons=True):
    """Dated events of one company; ``persons=False`` leaves out events naming natural persons."""
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout = '8s'"))
        company = (
            conn.execute(
                text(
                    "SELECT registration_number,name,registered_on,data FROM companies WHERE registration_number=:reg"
                ),
                {"reg": registration_number},
            )
            .mappings()
            .first()
        )
        if company is None:
            raise CompanyMissing(registration_number)
        records, truncated = _company_records(conn, registration_number, persons)
        names = _reorganized_company_names(conn, company, records)
        resolutions = _person_display_names(conn, registration_number) if persons else {}
        snapshot_at, sources = _sources(conn, {"register", *(table for table, _, _ in records)})
        facts, fact_sources = _register_facts(conn, registration_number)
        awards, award_sources = _state_aid(conn, registration_number, persons)
    events, undated = company_events(
        dict(company), records, resolutions=resolutions, company_names=names
    )
    events = order(events + fact_events(facts) + [e for e in aid_events(awards) if e])
    return {
        "company_number": registration_number,
        **page(events, limit, offset),
        "undated_count": undated,
        "source_rows_truncated": truncated,
        "snapshot_at": snapshot_at,
        "sources": [*sources, *fact_sources, *award_sources],
        "notes": list(COMPANY_NOTES),
    }


def person_events(rows):
    """Role events for one resolved person; ``rows`` carry company and source data."""
    events, undated = [], 0
    for row in rows:
        party = {
            "name": row["company_name"],
            "kind": "company",
            "registration_number": row["company_number"],
            "person_ref": None,
            "status": row["company_status"],
        }
        item = role_event(row["table_name"], row["data"], party)
        if item:
            item["id"] = f"{row['company_number']}:{item['id']}"
            events.append(item)
        else:
            undated += 1
    return order(events), undated


def load_person(reference, limit=50, offset=0):
    table, company, source_id = parse_reference(reference)
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout = '8s'"))
        seed = conn.execute(
            text("""SELECT s.data,e.resolved_ref FROM source_records s
                JOIN atlas_private.person_evidence e ON e.company_number=s.company_number
                    AND e.table_name=s.table_name AND e.source_id=s.source_id
                WHERE s.table_name=:table AND s.company_number=:company AND s.source_id=:source_id"""),
            {"table": table, "company": company, "source_id": source_id},
        ).mappings().first()  # fmt: skip
        if not seed or not person_reference(table, company, seed["data"]):
            raise PersonNotFound(reference)
        rows = conn.execute(
            text("""SELECT s.company_number,s.table_name,s.source_id,s.data,
                    c.name AS company_name,c.status AS company_status
                FROM atlas_private.person_evidence e
                JOIN source_records s ON s.company_number=e.company_number
                    AND s.table_name=e.table_name AND s.source_id=e.source_id
                JOIN companies c ON c.registration_number=s.company_number
                WHERE e.resolved_ref=:resolved ORDER BY s.company_number,s.table_name,s.source_id
                LIMIT :cap"""),
            {"resolved": seed["resolved_ref"], "cap": MAX_SOURCE_ROWS},
        ).mappings().all()  # fmt: skip
        snapshot_at, sources = _sources(conn, set(PERSON_TABLES))
    events, undated = person_events(rows)
    return {
        "reference": reference,
        **page(events, limit, offset),
        "undated_count": undated,
        "snapshot_at": snapshot_at,
        "sources": sources,
        "notes": list(PERSON_NOTES),
    }
