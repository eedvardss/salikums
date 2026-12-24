"""Company references as people write them: a registration number, or a name with its legal form."""

import re
import unicodedata

from ..core.domain import search_text

MAX_ENTRY_LENGTH = 200
MIN_TOKEN_LENGTH = 3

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
    """One written reference -> a lookup description, or None for a blank entry."""
    value = " ".join(str(raw).split())
    if not value:
        return None
    if len(value) > MAX_ENTRY_LENGTH:
        return {"kind": "invalid", "reason": "too_long", "key": ("invalid", value.casefold())}
    return _number_entry(unicodedata.normalize("NFKC", value)) or _name_entry(value)
