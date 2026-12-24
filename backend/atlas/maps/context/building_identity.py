"""One building identity for utility reports, the water-arrears layer and the place panel.

A key is the normalised street name plus house number (with letter, slash and
korpuss), never a guess: combined addresses, unknown street types and other
cities give no key, so they can never borrow another building's figures.
"""

import re
import unicodedata

# Every Rīga street type in the VZD address register (checked 2 December 2026).
_STREET_TYPES = "iela|gatve|bulvāris|prospekts|šoseja|krastmala|līnija|šķērslīnija|gāte|aleja|laukums|dambis|sēta|skvērs"
_BUILDING = re.compile(rf"(?:{_STREET_TYPES}) \d+[a-zā-ž]?(?:/\d+[a-zā-ž]?)?(?: k-\d+)?$")


def normalise(value):
    """Unicode-composed, case-folded text with single spaces."""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", value).casefold()).strip()


def is_riga(address):
    """Whether one comma-separated part of the address is exactly the city of Rīga."""
    return any(normalise(part) == "rīga" for part in address.split(","))


def _riga_street_part(parts):
    parts = [
        part
        for part in parts
        if normalise(part) != "rīga" and not re.fullmatch(r"LV-\d{4}", part, re.IGNORECASE)
    ]
    if len(parts) != 1:
        return None
    # Only an explicitly separated apartment suffix is removed. Building k-1 stays.
    return re.sub(r"\s+-\s*\d+[A-Za-z]?\s*$", "", parts[0])


def building_key(value, require_riga=False):
    """'Brīvības iela 48 - 21, Rīga, LV-1011' -> 'brīvības iela 48'; None when not one building."""
    parts = [part.strip() for part in value.split(",") if part.strip()]
    if require_riga:
        if not is_riga(value):
            return None
        value = _riga_street_part(parts)
        if value is None:
            return None
    elif len(parts) != 1:
        return None  # combined addresses are not attributable to one building
    value = re.sub(r"\s*([/-])\s*", r"\1", normalise(value))
    return value if _BUILDING.search(value) else None
