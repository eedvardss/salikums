"""Public person labels and groups, using the shared evidence resolver."""

import re
import unicodedata
from collections import defaultdict

PERSON_TABLES = ('officers', 'members', 'stockholders', 'beneficial_owners')
REFERENCE = re.compile(r"(officers|members|stockholders|beneficial_owners):(\d{11}):([A-Za-z0-9_-]{1,100})")


# Role holders that are organisations; anything else (and every beneficial owner)
# may be a natural person, including the joint-owner rows that list people.
LEGAL_ENTITY_TYPES = frozenset({'LEGAL_ENTITY', 'FOREIGN_ENTITY', 'DEPOSITORY'})


class PersonNotFound(Exception):
    pass


def is_legal_entity_role(table, record):
    """True for a UR role record held by an organisation, never for a natural person."""
    return table != 'beneficial_owners' and record.get('entity_type') in LEGAL_ENTITY_TYPES


def person_reference(table, company, record):
    """Anchor a public overview to a source occurrence, not an invented global identity."""
    if table not in PERSON_TABLES:
        return None
    if table != "beneficial_owners" and record.get("entity_type") != "NATURAL_PERSON":
        return None
    name = record.get("name") or " ".join(filter(None, [record.get("forename"), record.get("surname")]))
    if not name.strip() or not company or record.get("id") is None:
        return None
    return f"{table}:{company}:{record['id']}"


def parse_reference(reference):
    """Split a person_reference() back into (table, company, source_id)."""
    match = REFERENCE.fullmatch(reference)
    if not match:
        raise PersonNotFound(reference)
    return match.groups()


def name_key(value):
    # Preserve accents: different names must not become equal through transliteration.
    return " ".join(unicodedata.normalize("NFC", value or "").split()).casefold()


def name_aliases(records):
    aliases = defaultdict(dict)
    for row in records:
        first, last = (" ".join((row.get(k) or "").split()) for k in ("forename", "surname"))
        if not first or not last:
            continue
        canonical = f"{first} {last}"
        for spelling in (canonical, f"{last} {first}"):
            aliases[name_key(spelling)][name_key(canonical)] = canonical
    return {key: next(iter(values.values())) for key, values in aliases.items() if len(values) == 1}


def display_name(record, aliases):
    first, last = (" ".join((record.get(k) or "").split()) for k in ("forename", "surname"))
    if first or last:
        return " ".join(filter(None, (first, last)))
    name = " ".join((record.get("name") or "").split())
    if record.get("entity_type") == "NATURAL_PERSON":
        return aliases.get(name_key(name), name) or "Vārds nav norādīts"
    return name or "Nosaukums nav norādīts"


def present_people(people, resolutions=None):
    """Use the shared resolver; absent evidence always stays occurrence-scoped."""
    resolutions = resolutions or {}
    groups = {}
    for kind in ("officers", "members", "beneficial_owners"):
        for row in people[kind]:
            raw = row['raw']
            source = row.get('kind') or kind
            occurrence = f"{source}:{row['id']}"
            company = raw.get('at_legal_entity_registration_number') or raw.get(
                'legal_entity_registration_number'
            )
            reference = person_reference(source, company, raw)
            resolution = resolutions.get(reference)
            row['name'] = resolution['display_name'] if resolution else display_name(raw, {})
            if raw.get('entity_type') == 'LEGAL_ENTITY' and row.get('registration_number'):
                key = f"company:{row['registration_number']}"
            else:
                key = resolution['resolved_ref'] if resolution else f'record:{occurrence}'
            group = groups.setdefault(
                key,
                {
                    'id': occurrence,
                    'name': row['name'],
                    'registration_number': row.get('registration_number'),
                    'person_ref': reference,
                    'match_method': resolution['match_method'] if resolution else 'source_record',
                    'roles': [],
                },
            )
            group['roles'].append({**row, 'source_kind': source})
            # Prefer a structured-name role within this company as the profile origin.
            if reference and source == 'beneficial_owners':
                group['person_ref'] = reference
    return list(groups.values())
