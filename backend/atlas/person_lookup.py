"""Shared name lookup expression for imports and the person overview service."""
import re
import unicodedata

PERSON_PREDICATE = """(table_name = 'beneficial_owners' OR
    (table_name IN ('officers','members','stockholders') AND data->>'entity_type' = 'NATURAL_PERSON'))"""
PERSON_NAME_SQL = r"""lower(regexp_replace(btrim(normalize(CASE WHEN table_name = 'beneficial_owners'
    THEN coalesce(data->>'forename','') || ' ' || coalesce(data->>'surname','') ELSE data->>'name' END, NFC)), '\s+', ' ', 'g'))"""

def lookup_name(value):
    return " ".join(unicodedata.normalize("NFC", value or "").split()).lower()

class PersonNotFound(Exception):
    pass

def parse_reference(reference):
    match = re.fullmatch(r"(officers|members|stockholders|beneficial_owners):(\d{11}):([A-Za-z0-9_-]{1,100})", reference)
    if not match:
        raise PersonNotFound(reference)
    return match.groups()
