"""The client an agency's ad names in its text, matched exactly against the register.

Candidates are company names and registration numbers written in the text; words that are ordinary
language in the ads at hand (``generic_keys``, ``common_tokens``, ``caps_blocklist``) are left out.
"""

import re
import sqlite3
from collections import Counter
from dataclasses import dataclass, replace
from pathlib import Path

from ..addresses import search_index
from . import employer_names as names

STATED_WINDOW = 70  # characters after a name in which a registration number belongs to it
MIN_WEAK_NAME = 10  # characters of a name without a legal form, quotes or number beside it
MIN_CAPS_NAME = 5
# Words near a company name that make it likely to be the client (folded).
_CUES = (
    "klient",
    "sadarbib",
    "darba deve",
    "uznemum",
    "pasutit",
    "darbaspeka",
    "client",
    "employer",
    "partner",
)


@dataclass(frozen=True)
class Candidate:
    number: str
    key: str
    kind: str  # which register name matched, or 'number' for a registration number in the text
    start: int
    end: int
    count: int  # mentions of the company in the text
    strong: bool  # legal form, quotes or registration number beside the name


def generic_keys(texts, index):
    """Names that are mostly written in lower case in ad texts are ordinary words, not companies."""
    seen, capitalised = Counter(), Counter()
    for body in texts:
        for mention in names.mentions(body, index):
            seen[mention.key] += 1
            capitalised[mention.key] += mention.capitalised
    return {key for key, n in seen.items() if n >= 4 and capitalised[key] / n < 0.7}


def common_tokens(texts, share=0.03):
    """Words found in at least ``share`` of the texts: a name made only of those ("Darba vieta") is no company."""
    texts = list(texts)
    seen = Counter()
    for body in texts:
        seen.update({names.fold(m.group()) for m in names.WORD_TOKEN.finditer(body)})
    return {word for word, n in seen.items() if n >= max(share * len(texts), 5)}


# A brand in capitals is about the employer when company or staff words stand close: "TESTAPP ir …",
# "ar citiem PARAUGFIRMA grāmatvežiem un IT komandu", "TESTKVIST darbinieku ēdnīcā", "klients PARAUGRAPS".
CAPS_CUE_WINDOW = 45
_CAPS_CUE = re.compile(
    r"\b(ir|is|klient\w*|uznemum\w*|company|aicina|komand\w*|darbiniek\w*|koleg\w*|gramatvez\w*|team)\b"
)
CAPS_MAX_ADS = 10  # a brand set in capitals is rare; a word in more ads is a heading or a term (MANAGER, HACCP)
_DICTIONARY = Path("/usr/share/dict/words")


def caps_blocklist(texts):
    """Words a capitalised one-word name must not be: frequent, written in lowercase somewhere, English or a place."""
    seen, lowercase = Counter(), set()
    for body in texts:
        tokens = list(names.WORD_TOKEN.finditer(body))
        seen.update({names.fold(m.group()) for m in tokens})
        # A word written in lowercase somewhere is ordinary language (mākslinieks, talants), not a brand.
        lowercase.update(names.fold(m.group()) for m in tokens if m.group().islower())
    blocked = {word for word, n in seen.items() if n > CAPS_MAX_ADS} | lowercase
    if _DICTIONARY.exists():
        blocked |= {names.fold(word) for word in _DICTIONARY.read_text(errors="ignore").split()}
    return frozenset(blocked | place_words())


def place_words():
    """Settlement and municipality names from the local VZD address index ("Jelgava", "Katlakalns")."""
    path = search_index.INDEX
    if not path.exists():
        return set()
    with sqlite3.connect(path) as db:
        labels = [row[0] for row in db.execute("SELECT label FROM entries")]
    places = set()
    for label in labels:
        for part in label.split(", ")[1:]:
            if not part.startswith("LV-"):
                places.add(names.fold(re.sub(r" (pag|nov)\.$", "", part)))
    return {word for place in places for word in place.split()}


def has_cue(body, start, end):
    window = names.fold(body[max(0, start - 90) : end + 90])
    return any(cue in window for cue in _CUES)


def _is_capitalised_brand(body, mention, name, ordinary_words):
    """One rare word in capitals with a company or staff word close by ("PARAUGFIRMA grāmatvežiem")."""
    if len(name) < MIN_CAPS_NAME or not name.isupper() or any(c.isspace() for c in name):
        return False
    if names.fold(name) in ordinary_words:
        return False
    # "(EBITDA)" is a term, "mesh/MANET" a technology and "LIETVEDIS/-E" a job title, not a client.
    before = body[mention.start - 1 : mention.start]
    after = body[mention.end : mention.end + 2]
    if before in ("(", "/") or after.startswith(("/", ")")):
        return False
    around = body[max(0, mention.start - CAPS_CUE_WINDOW) : mention.end + CAPS_CUE_WINDOW]
    return bool(_CAPS_CUE.search(names.fold(around)))


def _is_quoted_brand(mention, name, ordinary_words):
    """A quoted lone word ("APPLY", "Black") is a label unless it is rare."""
    bare = name.strip('"“”„«» ')
    lone_word = not any(c.isspace() for c in bare)
    return mention.quoted and not (lone_word and names.fold(bare) in ordinary_words)


def _mentioned_company(body, mention, index, ordinary_words):
    """The company a name mention stands for, or None when the name is too weak or contradicted."""
    name = body[mention.start : mention.end].strip()
    strong = (
        _is_quoted_brand(mention, name, ordinary_words)
        or mention.form
        or _is_capitalised_brand(body, mention, name, ordinary_words)
    )
    if not strong and (
        len(mention.key) < MIN_WEAK_NAME or not has_cue(body, mention.start, mention.end)
    ):
        return None
    resolution = index.resolve(mention.key, strict=True)
    stated = names.stated_registration_number(
        body[mention.end : mention.end + STATED_WINDOW].split("\n")[0]
    )
    if stated and stated != resolution.number:
        return None  # the text gives another company's number beside this name
    return Candidate(
        number=resolution.number,
        key=mention.key,
        kind=resolution.kind,
        start=mention.start,
        end=mention.end,
        count=1,
        strong=strong or bool(stated),
    )


def _mentioned_companies(body, index, generic, common, ordinary_words):
    """Every company mention in the text: by name first, then by a written-out registration number."""
    for mention in names.mentions(body, index):
        if not mention.capitalised or mention.key in generic or set(mention.key.split()) <= common:
            continue
        candidate = _mentioned_company(body, mention, index, ordinary_words)
        if candidate:
            yield candidate
    for stated in names.registration_numbers(body):
        yield Candidate(
            number=stated.number,
            key=stated.number,
            kind="number",
            start=stated.start,
            end=stated.end,
            count=1,
            strong=True,
        )


def candidates(body, index, generic, exclude=(), common=frozenset(), caps_block=frozenset()):
    """Companies named in ``body`` that could be the employer, most mentioned first.

    A name counts when it stands next to a legal form, quotes or a registration number, or is one rare word in
    capitals with a company or staff word close by ("PARAUGFIRMA grāmatvežiem"); a plain name only when it is
    long enough and a word such as "klients" or "sadarbībai" is close by. ``sole_client`` then decides.
    """
    found = {}
    for mentioned in _mentioned_companies(body, index, generic, common, caps_block):
        number = mentioned.number
        if not number or number in exclude or not index.active.get(number):
            continue
        if index.is_agency(number):
            continue
        first = found.get(number)
        if first:
            mentioned = replace(
                first, count=first.count + 1, strong=first.strong or mentioned.strong
            )
        found[number] = mentioned
    return sorted(found.values(), key=lambda c: (-c.count, c.start))


def sole_client(found):
    """The candidate of an ad that names exactly one company, beside a legal form, quotes or a registration number.

    A text that names several companies (a list of partners, a parent group) leaves the client unknown.
    """
    return found[0] if len(found) == 1 and found[0].strong else None


def attribute(ads, texts, index, generic, common, caps_block=frozenset()):
    """Find the client of each agency ad. ``ads``: [(csp id, agency number or None)].

    Returns ({csp id: (client number, 1.0) or None}, number of ads with one candidate); ads without a text are
    absent. The sole-candidate rule decides alone.
    """
    outcome, attributed = {}, 0
    for ad_id, agency in ads:
        body = texts.get(ad_id)
        if not body:
            continue
        found = candidates(
            body,
            index,
            generic,
            exclude={agency} if agency else (),
            common=common,
            caps_block=caps_block,
        )
        sole = sole_client(found)
        outcome[ad_id] = (sole.number, 1.0) if sole else None
        attributed += bool(sole)
    return outcome, attributed
