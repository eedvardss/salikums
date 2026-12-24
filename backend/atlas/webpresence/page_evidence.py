"""What a public page says: company names, owner evidence, business phones and usable URLs.

Deterministic rules only. A search snippet or a provider's text never decides a match.
"""

import hashlib
import math
import re
import unicodedata
from contextlib import suppress
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urlunsplit

DENIED_HOSTS = (
    "firmas.lv",
    "lursoft.lv",
    "company.lursoft.lv",
    "zo.lv",
    "1188.lv",
    "1189.lv",
    "zl.lv",
    "zv.lv",
    "viss.lv",
    "kontakti.lv",
    "europages.com",
    "kompass.com",
    "facebook.com",
    "linkedin.com",
    "instagram.com",
    "youtube.com",
    "wikipedia.org",
    "bloomberg.com",
    "delfi.lv",
    "lsm.lv",
    "db.lv",
    "tvnet.lv",
    "yelp.com",
    "rekvizitai.vz.lt",
    "creditreform.lv",
    "infolapa.zl.lv",
)
LEGAL = re.compile(r"\b(?:reg\w*|pvn|vat|rekviz\w*|registration|registrac\w*)\b", re.IGNORECASE)
GENERIC_NAME = {
    "sia",
    "as",
    "akciju",
    "sabiedriba",
    "ierobezotu",
    "atbildibu",
    "valsts",
    "latvia",
    "latvija",
    "corporation",
    "limited",
    "company",
    "grupa",
    "group",
}
EXCLUDED_PAGE = re.compile(
    r"/(?:news|jaunumi|blog|article|companies|uznemumi|suppliers|clients|partners)(?:/|$)",
    re.IGNORECASE,
)
PHONE = re.compile(r"(?<![\w+])(?:(?:\+371|00371)[ .()-]*)?([2689](?:[ .()-]*\d){7})(?![ .()-]*\d)")


def normalized(value):
    return "".join(
        c for c in unicodedata.normalize("NFKD", value.casefold()) if not unicodedata.combining(c)
    )


def tokens(name):
    return [
        t
        for t in re.findall(r"[a-z0-9]+", normalized(name))
        if len(t) >= 2 and t not in GENERIC_NAME
    ]


def name_matches(name, text):
    text = re.sub(
        r"(?:https?://|www\.)\S+|[\w.+-]+@[\w.-]+|\b[\w-]+\.(?:lv|com|eu|net|org)\b",
        " ",
        text,
        flags=re.IGNORECASE,
    )
    parts = tokens(name)
    haystack = set(re.findall(r"[a-z0-9]+", normalized(text)))
    return bool(parts) and sum(p in haystack for p in parts) >= math.ceil(len(parts) * 0.75)


def denied_host(url):
    """Hosts never contacted: state sites and company directories (also not as a redirect hop)."""
    try:
        host = (urlsplit(url).hostname or "").lower().rstrip(".")
    except ValueError:
        return True
    return host.endswith(".gov.lv") or any(
        host == d or host.endswith("." + d) for d in DENIED_HOSTS
    )


def permitted_candidate(url):
    try:
        p = urlsplit(url)
        host = (p.hostname or "").lower().rstrip(".")
        return (
            p.scheme in ("https", "http")
            and bool(host)
            and not p.username
            and not p.password
            and p.port in (None, 80, 443)
            and not denied_host(url)
            and not EXCLUDED_PAGE.search(p.path)
            and not re.search(r"\.(pdf|docx?|xlsx?|zip)$", p.path, re.IGNORECASE)
        )
    except ValueError:
        return False


def origin(url):
    p = urlsplit(url)
    return urlunsplit((p.scheme, p.netloc, "", "", ""))


def host_key(url):
    return (urlsplit(url).hostname or "").lower().removeprefix("www.")


class Page(HTMLParser):
    def __init__(self, html, url):
        super().__init__(convert_charrefs=True)
        self.url, self.parts, self.links, self.icons, self.identity_titles = url, [], [], [], []
        self.skip = 0
        self.title = 0
        self.document_title = 0
        self.anchor = None
        self.feed(html)
        self.text = re.sub(r"\s+", " ", "".join(self.parts)).strip()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("script", "style", "noscript", "template"):
            self.skip += 1
        if self.skip:
            return
        if tag == "title":
            self.document_title += 1
        if tag in ("title", "h1"):
            self.title += 1
        if tag in ("p", "div", "li", "tr", "section", "footer", "header", "h1", "h2", "h3", "br"):
            self.parts.append("\n")
        if tag == "a" and a.get("href"):
            try:
                self.anchor = [urljoin(self.url, a["href"]), ""]
            except ValueError:
                self.anchor = None
        if tag == "link" and "icon" in (a.get("rel") or "").lower() and a.get("href"):
            with suppress(ValueError):
                self.icons.append(urljoin(self.url, a["href"]))

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "template"):
            self.skip = max(0, self.skip - 1)
            return
        if self.skip:
            return
        if tag == "title":
            self.document_title = max(0, self.document_title - 1)
        if tag in ("title", "h1"):
            self.title = max(0, self.title - 1)
        if tag == "a" and self.anchor:
            self.links.append(tuple(self.anchor))
            self.anchor = None
        if tag in ("p", "div", "li", "tr", "section", "footer", "header", "h1", "h2", "h3", "td"):
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip:
            if not self.document_title:
                self.parts.append(data)
            if self.title:
                self.identity_titles.append(data)
            if self.anchor:
                self.anchor[1] += data


def verify_page(company, page, homepage):
    """Conservative owner evidence; a search snippet alone never qualifies."""
    number = company["registration_number"]
    if not re.fullmatch(r"\d{11}", number) or not permitted_candidate(page.url):
        return None
    parts = tokens(company["name"])
    domain = normalized(host_key(page.url)).split(".")[0].replace("-", "")
    brand = (
        any(len(t) >= 3 and t in domain for t in parts)
        or (len("".join(parts)) >= 3 and "".join(parts) in domain)
        or name_matches(company["name"], " ".join(homepage.identity_titles))
    )
    if not brand:
        return None
    for match in re.finditer(r"(?<!\d)(?:LV\s*)?" + number + r"(?!\d)", page.text, re.IGNORECASE):
        context = page.text[max(0, match.start() - 220) : match.end() + 180]
        before = page.text[max(0, match.start() - 100) : match.start()]
        if (
            LEGAL.search(normalized(before))
            and name_matches(company["name"], context)
            and not re.search(
                r"klientu saraksts|our clients|musu klienti|our partners|piegadataju saraksts",
                normalized(context),
            )
        ):
            return {
                "rule": "exact_registration_in_named_legal_details_and_site_identity",
                "registration_number": number,
                "source_url": page.url,
                "excerpt": context.strip(),
                "page_sha256": hashlib.sha256(page.text.encode()).hexdigest(),
            }
    return None


def business_phones(page):
    output = {}
    for m in PHONE.finditer(page.text):
        before = page.text[max(0, m.start() - 95) : m.start()]
        if re.search(r"(?:\+\d{1,3}|00\d{1,3})\s*$", before):
            continue
        context = normalized(before)
        if re.search(r"(?:fax|fakss?)\s*[:.]?\s*$", context):
            continue
        if not re.search(
            r"talrun|\btalr\.|phone|telephone|zvan|biroj|administracij|klientu (?:servis|centr)",
            context,
        ):
            continue
        if re.search(
            r"personala|press|prese|medij|aizsardz|investor|kontaktpersona|sabiedrisk|vaditaj|parstav"
            r"|specialist|dispecer",
            context,
        ):
            continue
        number = "+371" + re.sub(r"\D", "", m.group(1))
        output[number] = {
            "number": number,
            "source_url": page.url,
            "evidence": (before + m.group()).strip(),
            "label": "Klientu serviss" if "klientu" in context else "Publisks uzņēmuma tālrunis",
        }
    return list(output.values())


def verified_contact_phones(company, pages, website):
    """Single public contact, corroborated by registry address on a verified site."""
    address = set(re.findall(r"[a-z0-9]+", normalized(company.get("address") or "")))
    if len(address) < 4 or not any(t.isdigit() for t in address):
        return []
    result = []
    for page in pages:
        if host_key(page.url) != host_key(website) or not re.search(
            r"/(?:kontakti|contacts?)/?$", urlsplit(page.url).path, re.IGNORECASE
        ):
            continue
        text = normalized(page.text)
        if not address.issubset(set(re.findall(r"[a-z0-9]+", text))) or not name_matches(
            company["name"], page.text
        ):
            continue
        if re.search(
            r"\b(?:vaditajs|vaditaja|specialists|specialiste|parstavis|parstave|darbinieki"
            r"|manager|director|employee|preses|mediju)\b",
            text,
        ):
            continue
        ids = set(re.findall(r"(?<!\d)(\d{11})(?!\d)", text))
        if ids - {company["registration_number"]}:
            continue
        phones = business_phones(page)
        links = {re.sub(r"[^+0-9]", "", u[4:]) for u, label in page.links if u.startswith("tel:")}
        if len(phones) != 1 or links != {phones[0]["number"]}:
            continue
        result.append(
            {**phones[0], "rule": "single_contact_on_verified_site_with_registry_address"}
        )
    return result
