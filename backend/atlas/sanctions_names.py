"""Sanctions match keys: name normalisation and the keys stored for each list entry.

Entries are stored per list with their match keys:

* ``r:<LV number>`` — a Latvian registration number published by the list
  ("atbilst identifikators");
* ``u:<LV number>`` — the UR sanctions-risk dataset's own link between a
  sanctioned subject and the company in which it holds a role;
* ``e:<name>`` / ``p:<name>`` — a normalized entity / person name or alias.

Names are folded (diacritics, case, punctuation), common Latvian/Russian
transliteration variants are unified (š/sh, ž/zh, h/kh, j/y, ks/x, -ejs/-ey,
Latvian nominative -s) and the tokens sorted, so "Testovs Sergejs" and
"Sergey TESTOV" share a key. A person key needs at least two name tokens; a
list name that also carries a patronymic gets a second, weaker key without
it. Low-quality/weak aliases are never matched. Short entity names
(``MIN_ENTITY_LETTERS``) are not matched at all.
"""

import re
import unicodedata

from .domain import search_text
from .sanctions_entries import lv_numbers

MIN_ENTITY_LETTERS = 5
LATIN = re.compile(r"[a-z0-9 ]*")
EXTRA_LETTERS = str.maketrans(
    {
        "ø": "o",
        "æ": "ae",
        "œ": "oe",
        "ß": "ss",
        "ł": "l",
        "đ": "d",
        "ð": "d",
        "ı": "i",
        "þ": "th",
    }
)
TRANSLITERATION = (
    ('shch', 'sc'), ('sch', 's'), ('tch', 'c'), ('kh', 'h'), ('zh', 'z'), ('sh', 's'), ('ch', 'c'),
    ('ts', 'c'), ('tz', 'c'), ('ph', 'f'), ('x', 'ks'), ('w', 'v'), ('q', 'k'),
    ('yu', 'ju'), ('ya', 'ja'), ('yo', 'jo'), ('ye', 'je'), ('y', 'j'),
)  # fmt: skip
PATRONYMIC = re.compile(r"(?:ov|ev|av|iv)(?:ic|na)$")
# Legal-form words (folded) dropped from organisation names before comparison.
LEGAL_FORM_WORDS = frozenset(
    [
        "sia",
        "as",
        "ik",
        "zs",
        "ks",
        "ps",
        "kb",
        "vsia",
        "vas",
        "psia",
        "sabiedriba",
        "ar",
        "ierobezotu",
        "atbildibu",
        "akciju",
        "individualais",
        "komersants",
        "uznemums",
        "zemnieku",
        "saimnieciba",
        "komanditsabiedriba",
        "pilnsabiedriba",
        "kooperativa",
        "biedriba",
        "nodibinajums",
        "fonds",
        "arvalsts",
        "komersanta",
        "filiale",
        "parstavnieciba",
        "ltd",
        "limited",
        "llc",
        "llp",
        "lp",
        "inc",
        "incorporated",
        "corp",
        "corporation",
        "co",
        "company",
        "plc",
        "gmbh",
        "ag",
        "sa",
        "sarl",
        "sas",
        "srl",
        "spa",
        "bv",
        "nv",
        "oy",
        "oyj",
        "ab",
        "aps",
        "uab",
        "ou",
        "tov",
        "pp",
        "ooo",
        "oao",
        "zao",
        "pao",
        "ao",
        "jsc",
        "ojsc",
        "cjsc",
        "pjsc",
        "fze",
        "fzco",
        "fzc",
        "fz",
        "dmcc",
        "sro",
        "doo",
        "ead",
        "eood",
        "kft",
        "zrt",
        "sp",
        "zoo",
        "the",
        "joint",
        "stock",
        "open",
        "closed",
        "public",
        "private",
        "obshchestvo",
        "ogranichennoi",
        "ogranichennoy",
        "otvetstvennostyu",
        "aktsionernoe",
        "publichnoe",
        "zakrytoe",
        "otkrytoe",
        "tovarystvo",
        "z",
        "obmezhenoyu",
        "vidpovidalnistyu",
    ]
)


def fold_tokens(value):
    """Lower-case Latin tokens with diacritics removed; [] for non-Latin script."""
    folded = search_text(value).translate(EXTRA_LETTERS)
    folded = re.sub(r"['’`´]", "", folded)
    # Punctuation, symbols and separators of any script („ ” « » – ®) split words like ASCII ones do;
    # only letters of another script make a name non-Latin.
    folded = "".join(" " if unicodedata.category(c)[0] in "PSZC" else c for c in folded)
    folded = re.sub(r"[^0-9a-z\u0080-￿]+", " ", folded).strip()
    if not LATIN.fullmatch(folded):
        return []
    return folded.split()


def canonical(token):
    """One spelling for common Latvian/English transliterations of the same name."""
    for source, target in TRANSLITERATION:
        token = token.replace(source, target)
    token = re.sub(r"(.)\1+", r"\1", token)
    if len(token) > 3 and token.endswith("s"):
        token = token[:-1]  # Latvian nominative: Testovs / Testov, Sergejs / Sergej
    token = re.sub(r"ij$", "i", token)  # Dmitrijs / Dmitriy / Dmitri
    return re.sub(r"([aeou])i$", r"\1j", token)  # Sergei / Sergey / Sergejs


def person_keys(name):
    """[(kind, key)]: the full name, and a weaker key without patronymics if present."""
    tokens = [canonical(t) for t in fold_tokens(name)]
    tokens = [t for t in tokens if t]
    if len(tokens) < 2:
        return []
    keys = [("name_full", "p:" + " ".join(sorted(tokens)))]
    core = [t for t in tokens if not PATRONYMIC.search(t)]
    if len(tokens) > 2 and len(core) >= 2 and len(core) != len(tokens):
        keys.append(("name_core", "p:" + " ".join(sorted(core))))
    return keys


def entity_key(name):
    """Organisation name without legal-form words; None when too short to match safely."""
    tokens = [canonical(t) for t in fold_tokens(name) if t not in LEGAL_FORM_WORDS]
    tokens = [t for t in tokens if t]
    if sum(len(t) for t in tokens if not t.isdigit()) < MIN_ENTITY_LETTERS:
        return None
    return "e:" + " ".join(sorted(tokens))




def entry_keys(entry):
    """Match keys of one list entry as (kind, key, matched name)."""
    keys = _identifier_keys(entry) | _name_keys(entry)
    return _strongest_per_key(keys)


def _identifier_keys(entry):
    """Latvian registration numbers the entry publishes, and the UR register link."""
    keys = set()
    for identifier in entry["identifiers"]:
        country = (identifier.get("country") or "").casefold()
        number = identifier.get("number") or ""
        if country in ("lv", "latvia", "latvija") or "latvia" in number.casefold():
            keys.update(("identifier", f"r:{n}", None) for n in lv_numbers(number))
    related = entry["details"].get("related_registration_number")
    if entry["source_key"] == "lv_ur" and related:
        keys.add(("register_link", f"u:{related}", None))
    return keys


def _name_keys(entry):
    """Person or organisation keys of the entry's name and matchable aliases."""
    keys = set()
    # UR risk rows are about a role in one linked company: matched by that link only.
    names = () if entry["source_key"] == "lv_ur" else (entry["name"], *entry["aliases"])
    for name in names:
        if entry["subject_type"] == "person":
            keys.update((kind, key, name) for kind, key in person_keys(name))
        elif entry["subject_type"] == "entity" and (key := entity_key(name)):
            keys.add(("name_full", key, name))
    return keys


def _strongest_per_key(keys):
    """A key reached by both the full and the patronymic-free form keeps the full kind."""
    best = {}
    for kind, key, name in sorted(
        keys, key=lambda k: (k[1], k[0] != "name_full", k[2] or "")
    ):
        best.setdefault(
            (kind if kind in ("identifier", "register_link") else "name", key),
            (kind, key, name),
        )
    return sorted(best.values(), key=lambda k: (k[1], k[0]))
