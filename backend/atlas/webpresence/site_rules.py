"""Which company a site belongs to, and its main phone: rules over already fetched pages.

``RULE`` needs a printed registration number in a legal passage; ``NAME_PROOF_RULE`` is the
weaker name-domain-with-address rule. See the module text of ``sites.py`` for the reasoning.
"""

import collections
import hashlib
import re
from urllib.parse import urlsplit

from .page_evidence import LEGAL, PHONE, name_matches, normalized, tokens
from .pipeline import owner_evidence_allowed

RULE = "registry_owner_on_site"

# Second, weaker rule for sites that never print a registration number: the domain is the
# company's whole name and its pages show that name together with the UR registered address.
NAME_PROOF_RULE = "name_domain_with_address"
NUMBER = re.compile(r"(?<!\d)(?:LV\s*)?(\d{11})(?!\d)", re.IGNORECASE)

# Context that names someone other than the site owner.
THIRD_PARTY = re.compile(
    r"klient|partner|piegadataj|supplier|customer|paraugs|piemers|sponsor|atbalstitaj"
    r"|izstradaj|izstradats|developed|design(?:ed)? by|made by|powered|hosting|mitinat|izgatavoj"
    r"|apdrosinatajs|insurer|banka:|bank:"
)
PERSON = re.compile(
    r"vaditaj|valdes|direktor|manager|director|specialist|parstav|kontaktpersona|personal|prese|press"
    r"|medij|gramatved|jurist|ceo|cfo|cto|agent|konsultant|treneri|arsts|dr\."
)
PHONE_LABEL = re.compile(
    r"(?:talrun\w*|\btalr\b|\btel\b|\bt\b|phone|telephone|\bmob\w*|zvan\w*|call us)\s*[.:]?\s*$"
)


def site_key(url):
    host = (urlsplit(url if "//" in url else "//" + url).hostname or "").lower().rstrip(".")
    return re.sub(r"^www\d*\.", "", host)


def owner_matches(page, registry):
    """Registry numbers this page names as a legal owner, with the passage that shows it."""
    found = {}
    text = page.text
    for m in NUMBER.finditer(text):
        number = m.group(1)
        company = registry.get(number)
        if not company or number in found or not tokens(company["name"]):
            continue
        before = text[max(0, m.start() - 100) : m.start()]
        context = text[max(0, m.start() - 220) : m.end() + 180]
        if not LEGAL.search(normalized(before)):
            continue
        if not name_matches(company["name"], context):
            continue
        near = normalized(text[max(0, m.start() - 160) : m.start()])
        if THIRD_PARTY.search(near):
            continue
        evidence = {
            "rule": RULE,
            "registration_number": number,
            "source_url": page.url,
            "excerpt": context.strip(),
            "page_sha256": hashlib.sha256(text.encode()).hexdigest(),
        }
        if owner_evidence_allowed(evidence):
            found[number] = evidence
    return found


def placeholder(digits):
    """Template numbers such as 20000000, 21234567 or 29999999."""
    tail = digits[1:]
    return len(set(tail)) <= 2 or tail in "01234567890" or tail in "98765432109"


def _phone(raw):
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("00371"):
        digits = digits[5:]
    elif digits.startswith("371") and len(digits) == 11:
        digits = digits[3:]
    if not re.fullmatch(r"[2689]\d{7}", digits) or placeholder(digits):
        return None
    return "+371" + digits


def phone_votes(pages):
    """Count each public number: a tel: link counts twice, a labelled number once; person contexts never."""
    votes, sources = collections.Counter(), {}
    for page in pages:
        text = page.text
        for url, label in page.links:
            if not url.lower().startswith("tel:"):
                continue
            number = _phone(url[4:])
            if not number:
                continue
            at = text.find(label.strip()) if label.strip() else -1
            if at >= 0 and PERSON.search(normalized(text[max(0, at - 140) : at])):
                continue
            votes[number] += 2
            sources.setdefault(number, page.url)
        for m in PHONE.finditer(text):
            before = normalized(text[max(0, m.start() - 40) : m.start()])
            if not PHONE_LABEL.search(before) or re.search(r"(?:fax|fakss?)\s*[:.]?\s*$", before):
                continue
            if PERSON.search(normalized(text[max(0, m.start() - 140) : m.start()])):
                continue
            number = _phone(m.group(0))
            if number:
                votes[number] += 1
                sources.setdefault(number, page.url)
    return votes, sources


def main_phone(pages):
    """The site's one main number: a clear leader seen at least twice (or as a tel: link)."""
    votes, sources = phone_votes(pages)
    top = votes.most_common(2)
    if not top or top[0][1] < 2 or (len(top) == 2 and top[1][1] == top[0][1]):
        return None
    number = top[0][0]
    return {
        "number": number,
        "source_url": sources[number],
        "rule": "main_site_phone",
        "votes": top[0][1],
    }


def address_pattern(address):
    """Street and house number of a UR address as a regex over normalized page text.

    "Rīga, Brīvības iela 40 - 27" matches "Brīvības ielā 40" or "brivibas 40"; the flat
    number is ignored. Addresses without a house number (farmsteads) give no pattern."""
    for part in reversed([p.strip() for p in (address or "").split(",")]):
        m = re.match(r"^\s*([^\d]*?)\s*(\d+)([a-z])?\b", normalized(part))
        if not m or not m.group(1):
            continue
        words = [w for w in re.findall(r"[a-z]+", m.group(1)) if len(w) >= 3]
        if not words:
            return None
        stem = words[0][: max(4, len(words[0]) - 2)]
        letter = rf"\s?{m.group(3)}" if m.group(3) else ""
        return re.compile(
            rf"\b{re.escape(stem)}[a-z]*\W+(?:[a-z.]+\W+){{0,2}}{m.group(2)}{letter}(?![\d])"
        )
    return None


def _normalized_with_positions(text):
    """normalized(text) plus, for each of its characters, the index of the original one."""
    out, positions = [], []
    for i, char in enumerate(text):
        for c in normalized(char):
            out.append(c)
            positions.append(i)
    return "".join(out), positions


def name_proof(pages, company, registry=None):
    """Evidence that a site whose domain is the company's name belongs to it: one page shows
    the company's name tokens and its registered street address. None when not shown."""
    pattern = address_pattern(company.get("address"))
    if pattern is None:
        return None
    for page in pages:
        text, positions = _normalized_with_positions(page.text)
        m = pattern.search(text)
        if m and name_matches(company["name"], page.text):
            # Cut the excerpt from the original text around the address that matched.
            start, end = positions[m.start()], positions[m.end() - 1] + 1
            excerpt = page.text[max(0, start - 160) : end + 120]
            # Another registration number printed by that address names a different owner
            # (a parent company, the operator of a brand site): not this company's site.
            # Only registered companies count: an 11-digit run can also be a phone (371…).
            if any(
                n != company["registration_number"] and n in (registry or {})
                for n in NUMBER.findall(excerpt)
            ):
                return None
            return {
                "rule": NAME_PROOF_RULE,
                "registration_number": company["registration_number"],
                "source_url": page.url,
                "excerpt": excerpt,
                "page_sha256": hashlib.sha256(page.text.encode()).hexdigest(),
            }
    return None


def registrable_label(host):
    labels = host.lower().removeprefix("www.").split(".")
    return re.sub(r"[^a-z0-9]", "", labels[-2] if len(labels) > 1 else labels[0])


def host_name_score(host, name):
    """How plainly the domain carries the company's own name: 3 for exactly the name
    ("parotests.lv" for PAROTESTS), 2 for the name inside a longer domain ("testex.lv" for
    Testex, "parotestsmajas.lv" for PAROTESTS), 1 for one distinctive word, 0 for a brand it
    sells. Only the registered domain counts, so "fonds.testvieta.lv" does not match "fonds"."""
    label = registrable_label(host)
    words = [t for t in tokens(name) if len(t) >= 4]
    whole = "".join(t for t in tokens(name) if len(t) >= 2)
    if not label or not whole:
        return 0
    if label == whole:
        return 3
    if len(label) >= 4 and (label in whole or whole in label):
        return 2
    return int(any(t in label for t in words))


def site_rank(r, number, name, published_host=None):
    """Several sites can show one registration number: an importer's own site and
    the brand sites it distributes (testex.lv vs zimols-paraugs.lv). Prefer, in order: the
    site's own evidence names the company, the domain carries its name, the main
    domain over a subdomain, a site the strict pipeline already verified, then the
    shorter host."""
    job = r.get("job", {})
    host = r["host"].lower().removeprefix("www.")
    # A site the strict pipeline verified earlier stays proven even if this scan missed the number.
    verified_before = job.get("source") == "published" and job.get("expected") == number
    return (
        number in r.get("owners", {}) or verified_before,
        host_name_score(host, name),
        host.count(".") <= 1,
        # The site shown today keeps its place unless another names the company better.
        host == published_host,
        verified_before,
        -len(host),
    )
