"""Latvian registration numbers: one exact form and one tolerant reader, shared by every adapter and search.

A legal-entity number is 11 ASCII digits whose first digit is 4–9 (the register also has 6-prefixed
numbers). Personal codes start with 0–3 (``DDMMYY-NNNNN`` or the ``32…`` format), so a 0–3 prefix is
never read as a company. The company register also keeps older 9-digit numbers; only exact company
lookups (search, API routes) accept those.

Formatting is the only thing the tolerant reader removes (quotes, an ``LV`` VAT prefix, spaces, dots,
dashes, trailing punctuation, full-width digits); it never guesses a missing or extra digit.
"""

import re
import unicodedata

LEGAL_ENTITY = re.compile(r'[4-9][0-9]{10}')
# Any number stored in companies.registration_number (legal entities and older 9-digit entries).
COMPANY_NUMBER = r'[0-9]{9}|[0-9]{11}'
# A legal-entity number written inside longer text, not part of a longer digit run.
LEGAL_ENTITY_IN_TEXT = re.compile(r'(?<![0-9])([4-9][0-9]{10})(?![0-9])')
_QUOTES = '\'"`´‘’‚„“”«»'
_FORMATTING = re.compile(r'[\s.\-‐‑‒–—]')
_DIGIT_SEPARATOR = re.compile(r'(?<=[0-9])[\s\-](?=[0-9])')


def legal_entity_number(value):
    """The value when it is exactly a Latvian legal-entity number, else None (any non-text value too)."""
    return value if isinstance(value, str) and LEGAL_ENTITY.fullmatch(value) else None


def compact(value):
    """Number text without formatting: '"LV 4000 390 0008",' -> '40003900008'. Letters and digits stay."""
    if value is None or isinstance(value, bool):
        return ''
    text = unicodedata.normalize('NFKC', str(value)).strip().strip(_QUOTES).strip()
    text = text.rstrip(',;:').strip().strip(_QUOTES)
    text = re.sub(r'^LV(?=[\s\-]*[0-9])', '', text, flags=re.IGNORECASE)
    return _FORMATTING.sub('', text)


def legal_entity_number_from(value):
    """The legal-entity number a published or pasted value states, read tolerantly; else None."""
    return legal_entity_number(compact(value))


def company_number_from(value):
    """A 9- or 11-digit company register number a pasted value states (search, screening); else None."""
    number = compact(value)
    return number if re.fullmatch(COMPANY_NUMBER, number) else None


def legal_entity_numbers_in(text, *, joined=False):
    """Legal-entity numbers written in a text, in order; ``joined`` first removes spaces/dashes between digits."""
    text = unicodedata.normalize('NFKC', str(text or ''))
    if joined:
        text = _DIGIT_SEPARATOR.sub('', text)
    return LEGAL_ENTITY_IN_TEXT.findall(text)
