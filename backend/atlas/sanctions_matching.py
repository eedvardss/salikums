"""Screening of a company and its UR role holders against the stored sanctions keys.

A company's subjects (the company, its former names and every person or
organisation in its UR role tables) are turned into query keys, looked up in
``sanctions_keys``, and each hit is weighed:

A name match is a candidate for review, never a finding, and is shown only
with corroboration (``assess``): an organisation entry with a Latvian
connection and no conflicting Latvian registration number, or a person whose
date of birth (month/year) agrees with the date part of the masked personal
code held in the private identity evidence. The code itself is never output.
Uncorroborated candidates are only counted.
"""

import re
from collections import defaultdict

from sqlalchemy import text

from .registration_numbers import legal_entity_number_from
from .sanctions_entries import lv_numbers
from .sanctions_names import (
    LEGAL_FORM_WORDS,
    canonical,
    entity_key,
    fold_tokens,
    person_keys,
)

STRENGTH_ORDER = {
    "identifier": 0,
    "register_link": 1,
    "full_name": 2,
    "partial_name": 3,
}
KIND_STRENGTH = {
    "identifier": "identifier",
    "register_link": "register_link",
    "name_core": "partial_name",
}  # every other key kind is a full-name match
LEVEL_ORDER = {"confirmed": 0, "strong": 1, "medium": 2, "weak": 3}
ROLE_LABELS = {
    "company": "Uzņēmums",
    "former_name": "Iepriekšējais nosaukums",
    "officers": "Amatpersona",
    "members": "Dalībnieks",
    "stockholders": "Akcionārs",
    "beneficial_owners": "Patiesais labuma guvējs",
}
PERSON_TABLES = ("officers", "members", "stockholders", "beneficial_owners")


def iso_or_none(value):
    return value.isoformat() if value else None


# --- Subjects ---------------------------------------------------------------------


def birth_code(masked_code):
    """DDMMYY from a masked Latvian personal code ('120461-*****'); None if not a date."""
    match = re.fullmatch(r"(\d{2})(\d{2})(\d{2})-?\*+", masked_code or "")
    if not match or not (1 <= int(match[1]) <= 31 and 1 <= int(match[2]) <= 12):
        return None
    return "".join(match.groups())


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
            subject = _role_subject(table, row, masked_codes, persons)
            if subject is not None:
                subjects.append(subject)
    return subjects


def _role_subject(table, row, masked_codes, persons):
    """One UR role holder as a subject; None when unnamed or a person not to be screened."""
    if table == "beneficial_owners":
        name = " ".join(filter(None, (row.get("forename"), row.get("surname"))))
        person = True
    else:
        name = row.get("name") or ""
        person = row.get("entity_type") == "NATURAL_PERSON"
    if not name.strip() or (person and not persons):
        return None
    number = legal_entity_number_from(row.get("legal_entity_registration_number"))
    return {
        'role': table,
        'type': 'person' if person else 'entity',
        'name': ' '.join(name.split()),
        'names': [name],
        'registration_numbers': [number] if not person and number else [],
        'own_numbers': [number] if not person and number else [],
        'foreign': row.get('entity_type') == 'FOREIGN_ENTITY',
        'nationality': row.get('nationality'),
        'birth': birth_code(masked_codes.get((table, str(row.get('id'))))) if person else None,
    }  # fmt: skip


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


# --- Evidence -----------------------------------------------------------------------


def entry_view(row):
    """A stored list entry as shown in a match."""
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
        "listed_on": iso_or_none(row["listed_on"]),
        "url": row["url"],
        # Published dates of birth let a reader tell namesakes apart.
        "birth_dates": row["birth_dates"] if person else [],
        "nationalities": row["nationalities"],
        "identifiers": row["identifiers"],
        "details": row["details"],
    }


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


def evidence(subject, entry):
    """What, besides the name, agrees or conflicts for a name match."""
    if subject["type"] != "person":
        return _organisation_evidence(subject, entry)
    return _person_evidence(subject, entry)


def _organisation_evidence(subject, entry):
    listed = {n for i in entry["identifiers"] for n in lv_numbers(i.get("number"))}
    own = set(subject.get("own_numbers") or ())
    if listed and own and not listed & own:
        return "identifier_differs"  # a different Latvian company of the same name
    return "latvian_entry" if latvian(entry) else None


def _person_evidence(subject, entry):
    own = subject.get("birth")
    full, months, years = listed_births(entry["birth_dates"])
    if own and (full or months or years):
        return _birth_evidence(own, full, months, years)
    return _nationality_evidence(subject, entry)


def _birth_evidence(own, full, months, years):
    """The most precise published form decides; any listed alternative may match."""
    if own in full:
        return "birth_date_matches"
    if not full and own[2:] in months:
        return "birth_month_matches"
    if not full and not months and own[4:] in years:
        return "birth_year_matches"
    return "birth_date_differs"


def _nationality_evidence(subject, entry):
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
    if match["strength"] in ("identifier", "register_link"):
        return True, "confirmed"
    if subject["type"] != "person":
        return _assess_organisation(match, subject)
    return _assess_person(match)


def _assess_organisation(match, subject):
    if match["evidence"] == "latvian_entry":
        return True, "medium"
    if subject.get("foreign") and _identical_with_form(
        subject["name"], match["matched_name"] or ""
    ):
        return True, "weak"
    return False, None


def _assess_person(match):
    strength, proof = match["strength"], match["evidence"]
    if proof == "birth_date_matches":
        return True, "strong" if strength == "full_name" else "medium"
    if (
        proof in ("birth_month_matches", "birth_year_matches")
        and strength == "full_name"
    ):
        return True, "medium" if proof == "birth_month_matches" else "weak"
    return False, None


# --- Screening ----------------------------------------------------------------------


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
    shown, hidden = _visible(_best_matches(rows, wanted, subjects))
    shown.sort(key=_display_order)
    return shown, hidden


def _best_matches(rows, wanted, subjects):
    """{(subject index, entry id): (subject, match)} keeping the strongest key per pair."""
    best = {}
    for row in rows:
        strength = KIND_STRENGTH.get(row["kind"], "full_name")
        for index in wanted[row["key"]]:
            current = best.get((index, row["id"]))
            if (
                current
                and STRENGTH_ORDER[current[1]["strength"]] <= STRENGTH_ORDER[strength]
            ):
                continue
            subject = subjects[index]
            best[(index, row["id"])] = (subject, _match(subject, row, strength))
    return best


def _match(subject, row, strength):
    entry = entry_view(row)
    return {
        "subject": {
            "role": subject["role"],
            "role_label": ROLE_LABELS[subject["role"]],
            "type": subject["type"],
            "name": subject["name"],
            "registration_number": (subject.get("registration_numbers") or [None])[0],
        },
        "strength": strength,
        "matched_name": row["matched_name"],
        "evidence": None
        if strength in ("identifier", "register_link")
        else evidence(subject, entry),
        "entry": entry,
    }


def _visible(best):
    """(shown matches with their level, count of hidden candidates)."""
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
    return shown, hidden


def _display_order(match):
    return (
        STRENGTH_ORDER[match["strength"]] > 1,
        LEVEL_ORDER[match["level"]],
        match["subject"]["role"] != "company",
        match["subject"]["name"],
        match["entry"]["source"],
        match["entry"]["id"],
    )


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
