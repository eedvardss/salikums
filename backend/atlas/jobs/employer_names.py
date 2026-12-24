"""Match a free-text employer string from a job ad to a registered company, deterministically.

Names are folded (case, diacritics, quotes, punctuation, legal forms such as SIA/AS/"filiāle", "(LU)"-style
abbreviations) and looked up in an index built from what the register already holds: the registered name and
its quoted part, former names, the website's domain name (company-web enrichment) and active word trade marks.
Only a unique answer is accepted; with two candidates the active company wins over inactive ones.
"""

import json
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from ..core.paths import DATA, RUNTIME
from ..core.registration_numbers import LEGAL_ENTITY_IN_TEXT as _REG

KINDS = ("name", "quoted", "former", "web", "trademark")  # strongest first
CONFIDENCE = {"name": 0.97, "quoted": 0.93, "former": 0.9, "web": 0.9, "trademark": 0.8}
INDIVIDUAL_FORMS = ("IK", "ZEM", "IND", "MIL")
AGENCY_INDUSTRIES = ("7810", "7820", "7830")
WEB_COMPANIES = RUNTIME / "company-web/published/companies.json"
REVIEWED_ALIASES = DATA / "employer-aliases.json"

_LEGAL_PHRASES = (
    "valsts pasvaldibas sabiedriba ar ierobezotu atbildibu",
    "pasvaldibas sabiedriba ar ierobezotu atbildibu",
    "valsts sabiedriba ar ierobezotu atbildibu",
    "sabiedriba ar ierobezotu atbildibu",
    "pasvaldibas akciju sabiedriba",
    "valsts akciju sabiedriba",
    "akciju sabiedriba",
    "individualais komersants",
    "atvasinata publiska persona",
    "nodibinajums",
    "biedriba",
    "latvijas filiale",
    "latvia branch",
    "filiale",
    "branch",
)
_LEGAL_TOKENS = {
    'sia', 'as', 'aas', 'vas', 'vsia', 'psia', 'ltd', 'limited', 'uab', 'ou', 'oy', 'ab', 'gmbh', 'bv', 'llc',
    'inc', 'sp', 'zoo', 'ooo', 'nv', 'srl', 'sarl', 'plc', 'asa', 'oyj', 'kb', 'ik', 'sa', 'ltda',
}  # fmt: skip
_FORM_WORDS = {
    'sia': 'SIA', 'vsia': 'SIA', 'psia': 'SIA', 'as': 'AS', 'aas': 'AS', 'vas': 'AS',
}  # fmt: skip
_PHRASE_RE = re.compile(
    r"(?<![a-z0-9])(" + "|".join(re.escape(p) for p in _LEGAL_PHRASES) + r")(?![a-z0-9])"
)
# A company named like a staffing firm that has no other business line on record (new registrations have no code yet).
_AGENCY_NAME = re.compile(
    r"recruit|staffing|\bstaff|talent|workforce|employment|\bhr\b|personal|\bjobs\b"
)
_PAREN = re.compile(r"\([^)]*\)")
_NON_WORD = re.compile(r"[^a-z0-9]+")


def fold(value):
    """Lower case, no diacritics."""
    value = unicodedata.normalize("NFKD", str(value or "").lower())
    return (
        "".join(ch for ch in value if not unicodedata.combining(ch))
        .replace("ß", "ss")
        .replace("ø", "o")
    )


def normalise_name(value):
    """Comparison key of an employer or company name; empty when nothing distinctive is left."""
    value = _PAREN.sub(" ", fold(value))
    value = _NON_WORD.sub(" ", value.replace("&", " ")).strip()
    value = _PHRASE_RE.sub(" ", f" {value} ")
    tokens = [t for t in value.split() if t not in _LEGAL_TOKENS]
    key = " ".join(tokens)
    return key if len(key.replace(" ", "")) >= 3 else ""


def stated_form(value):
    """'SIA' or 'AS' when an employer string names that legal form (and is not a branch), else None."""
    text = " " + _NON_WORD.sub(" ", fold(value)).strip() + " "
    if "filiale" in text or "branch" in text:
        return None
    if " sabiedriba ar ierobezotu atbildibu " in text:
        return "SIA"
    if " akciju sabiedriba " in text:
        return "AS"
    forms = {_FORM_WORDS[t] for t in text.split() if t in _FORM_WORDS}
    return forms.pop() if len(forms) == 1 else None


_FOREIGN_FORMS = {"uab", "ou", "oy", "gmbh", "ltd", "limited", "bv", "llc", "inc", "plc", "zoo"}


def foreign_forms(value):
    """Legal forms of other countries named in an employer string."""
    return _FOREIGN_FORMS & set(_NON_WORD.sub(" ", fold(value)).split())


def states_individual(value):
    """True when an employer string names a sole trader or a farm itself ("IK ...", "... zemnieku saimniecība")."""
    tokens = set(_NON_WORD.sub(" ", fold(value)).split())
    return bool(tokens & {"ik", "individualais", "saimnieciba", "zs"})


def stated_registration_number(value):
    """The only 11-digit Latvian legal-entity number in a text, else None."""
    found = set(_REG.findall(str(value or "")))
    return found.pop() if len(found) == 1 else None


def web_label(url):
    """'tstb' for https://www.tstb.lv/lv; None for hosts that carry no brand name."""
    try:
        host = (urlsplit(url).hostname or "").lower()
    except ValueError:
        return None
    parts = [p for p in host.split(".") if p and p != "www"]
    if len(parts) < 2:
        return None
    label = normalise_name(parts[-3] if len(parts) > 2 and len(parts[-2]) <= 3 else parts[-2])
    return label or None


@dataclass(frozen=True)
class Resolution:
    number: str | None
    kind: str | None = None  # which name matched
    confidence: float = 0.0
    reason: str = ""  # why nothing was accepted, or how the tie was resolved


class NameIndex:
    """Folded name -> {company number: strongest kind}; plus status and industry per company."""

    def __init__(self):
        self.names = defaultdict(dict)
        self.active = {}
        self.industry = {}
        self.display = {}
        self.form = {}
        self.agency = {}
        self.direct = (
            set()
        )  # register says agency, but its ads show no intermediation: a direct hirer
        self.reviewed = {}  # folded brand string -> company number, from data/employer-aliases.json

    def add(self, key, number, kind):
        if not key:
            return
        known = self.names[key].get(number)
        if known is None or KINDS.index(kind) < KINDS.index(known):
            self.names[key][number] = kind

    def add_company(self, number, name, quoted, active, industry=None, form=None):
        self.active[number] = active
        self.form[number] = form
        self.display[number] = name
        if industry:
            self.industry[number] = industry
        self.add(normalise_name(name), number, "name")
        quoted_key = normalise_name(quoted)
        if quoted_key and quoted_key != normalise_name(name):
            self.add(quoted_key, number, "quoted")

    def agency_reason(self, number):
        """'nace' for NACE 78.10/78.20/78.30, 'name' for a recruitment-style name in a business-services line."""
        if number in self.direct:
            return None
        if number not in self.agency:
            self.agency[number] = self._agency_reason(number)
        return self.agency[number]

    def _agency_reason(self, number):
        industry = self.industry.get(number, "")
        if industry[:4] in AGENCY_INDUSTRIES:
            return "nace"
        if _AGENCY_NAME.search(fold(self.display.get(number, ""))) and (
            not industry or industry[:2] in ("70", "74", "82")
        ):
            return "name"
        return None

    def is_agency(self, number):
        return self.agency_reason(number) is not None

    def resolve(self, value, *, strict=False):
        """The one company a name stands for. ``strict``: two active companies under the name (any kind) is no answer."""
        key = normalise_name(value)
        if not key:
            return Resolution(None, reason="empty")
        reviewed = self.reviewed.get(key)
        if reviewed and self.active.get(reviewed):
            return Resolution(reviewed, "reviewed", 1.0)
        found = self._candidates(key, value)
        if not found:
            return Resolution(None, reason="unknown")
        if strict and sum(1 for n in found if self.active.get(n)) > 1:
            return Resolution(None, reason="ambiguous")
        return self._strongest(found, value)

    def _candidates(self, key, value):
        """{company number: kind} under the name key, less the companies the wording of ``value`` rules out."""
        found = self.names.get(key)
        if not found:
            return {}
        if not states_individual(
            value
        ):  # a sole trader's or farm's name is never a brand or a short name
            found = {n: k for n, k in found.items() if self.form.get(n) not in INDIVIDUAL_FORMS}
        foreign = foreign_forms(
            value
        )  # "TSW ENGINEERING UAB" is not the Latvian SIA of the same name
        if found and foreign:
            found = {
                n: k
                for n, k in found.items()
                if self.form.get(n) in ("FIL", "PAR")
                or foreign & set(_NON_WORD.sub(" ", fold(self.display.get(n, ""))).split())
            }
        form = stated_form(value)  # "AAS" never means the SIA of the same name
        if found and form:
            found = {
                n: k
                for n, k in found.items()
                if self.form.get(n) not in ("SIA", "AS") or self.form[n] == form
            }
        return found

    def _strongest(self, found, value):
        """The single company of the strongest name kind, an active one preferred; else no answer."""
        for kind in KINDS:
            tier = [n for n, k in found.items() if k == kind]
            if not tier:
                continue
            if len(tier) == 1:
                return self._accept(tier[0], kind, "unique", value)
            active = [n for n in tier if self.active.get(n)]
            if len(active) == 1:
                return self._accept(active[0], kind, "active_preferred", value, penalty=0.04)
            return Resolution(None, reason="ambiguous")
        return Resolution(None, reason="unknown")

    def _accept(self, number, kind, reason, value, penalty=0.0):
        if not self.active.get(number):
            return Resolution(
                None, reason="inactive"
            )  # an ad that is open now is not posted by a deregistered company
        if self.form.get(number) in ("FIL", "PAR") and not re.search(
            r"filiale|parstavnieciba|branch", fold(value)
        ):
            penalty += 0.15  # "Testenture" is not the Latvian branch of a foreign group by default
        confidence = CONFIDENCE[kind] - penalty
        if len(self._key_tokens(number, kind)) < 2 and kind in ("quoted", "web", "trademark"):
            confidence -= 0.03  # a one-word brand is a weaker claim
        return Resolution(number, kind, round(confidence, 2), reason)

    def _key_tokens(self, number, kind):
        return normalise_name(self.display.get(number, "")).split()


def _add_reviewed_aliases(index):
    if REVIEWED_ALIASES.exists():
        for alias in json.loads(REVIEWED_ALIASES.read_text())["aliases"]:
            index.reviewed[normalise_name(alias["name"])] = alias["number"]


def _add_companies(index, conn):
    """Every registered company with its quoted name, status, industry and legal form."""
    industries = dict(conn.execute("SELECT registration_number, industry FROM discovery_companies"))
    for number, name, status, quoted, form in conn.execute(
        "SELECT registration_number, name, status, data->>'name_in_quotes', data->>'type' FROM companies"
    ):
        index.add_company(number, name, quoted, status == "active", industries.get(number), form)


def _add_former_names(index, conn):
    for number, name in conn.execute(
        "SELECT company_number, data->>'name' FROM source_records WHERE table_name='register_name_history'"
    ):
        if number in index.active:
            index.add(normalise_name(name), number, "former")


def _add_web_labels(index, web_path):
    """Brand names from company websites (www.tstb.lv -> 'tstb')."""
    web = Path(web_path)
    if not web.exists():
        return
    for number, record in json.loads(web.read_text()).items():
        label = web_label(record.get("website"))
        if label and number in index.active:
            index.add(label, number, "web")


def _add_trademarks(index, conn):
    """Active word marks owned by a matched company."""
    for number, title in conn.execute(
        """SELECT DISTINCT o.company_number, r.title FROM ip_rights r JOIN ip_owners o ON o.right_id = r.id
        WHERE r.kind = 'trademark' AND r.mark_type = 'Word' AND r.status_group = 'active'
        AND o.company_number IS NOT NULL AND o.match_status = 'matched'"""
    ):
        if number in index.active:
            index.add(normalise_name(title), number, "trademark")


def load_index(conn, *, web_path=WEB_COMPANIES):
    """Index every registered company, former names, website brand names and active word marks."""
    index = NameIndex()
    _add_reviewed_aliases(index)
    _add_companies(index, conn)
    _add_former_names(index, conn)
    _add_web_labels(index, web_path)
    _add_trademarks(index, conn)
    return index


# --- Company names inside ad text --------------------------------------------------

MIN_MENTION = 5  # characters of the folded name
MAX_NGRAM = 8
WORD_TOKEN = re.compile(r"[^\W_]+")
_OPENING = "\"“„«‘‚'`”"
_CLOSING = "\"”“»’'`"
_FORM_TOKENS = _LEGAL_TOKENS | {"sia", "as", "aas"}


@dataclass(frozen=True)
class Mention:
    key: str
    start: int
    end: int
    quoted: bool
    form: bool  # a legal form such as SIA or AS stands next to the name
    capitalised: bool


def mentions(text, index):
    """Longest non-overlapping spans of ``text`` that equal a registered or brand name key of ``index``."""
    tokens = [(m.start(), m.end(), fold(m.group())) for m in WORD_TOKEN.finditer(text)]
    raws = [text[start:end] for start, end, _ in tokens]
    found = []
    i = 0
    while i < len(tokens):
        hit = None
        for n in range(min(MAX_NGRAM, len(tokens) - i), 0, -1):
            key = " ".join(t[2] for t in tokens[i : i + n])
            if len(key.replace(" ", "")) >= MIN_MENTION and key in index.names:
                hit = (n, key)
                break
        if not hit:
            i += 1
            continue
        n, key = hit
        start, end = tokens[i][0], tokens[i + n - 1][1]
        before = text[start - 1] if start else " "
        after = text[end] if end < len(text) else " "
        # "as" is an English word: a short legal form counts only as "AS", "SIA" or "Sia", never "such as".
        near = {
            tokens[j][2]
            for j in (i - 1, i + n)
            if 0 <= j < len(tokens)
            and (
                len(tokens[j][2]) > 3
                or raws[j].isupper()
                or (raws[j].istitle() and tokens[j][2] != "as")
            )
        }
        found.append(
            Mention(
                key,
                start,
                end,
                before in _OPENING and after in _CLOSING,
                bool(near & _FORM_TOKENS),
                text[start].isupper(),
            )
        )
        i += n
    return found


@dataclass(frozen=True)
class StatedNumber:
    number: str
    start: int
    end: int


def registration_numbers(text):
    """Latvian legal-entity numbers written out in a text, in order, each once."""
    seen = {}
    for match in _REG.finditer(str(text or "")):
        seen.setdefault(match.group(1), StatedNumber(match.group(1), match.start(1), match.end(1)))
    return list(seen.values())
