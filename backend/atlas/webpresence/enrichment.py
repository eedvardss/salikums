"""Manual company-web pilot. Search supplies URLs; deterministic rules decide matches.

select exports the default company's-list sample. run consumes saved search results;
there is no scheduler, LLM matching, registry mutation or public API publication.
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import io
import ipaddress
import json
import math
import re
import socket
import ssl
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import suppress
from datetime import UTC, datetime
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

from ..core.crawler import USER_AGENT

VERSION = 3
MAX_BYTES = 2_000_000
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
CONTACT = re.compile(
    r"kontakt|contact|rekviz|privat|privacy|legal|noteikum|terms|cookies?|s[iī]kdat|about|par-mums",
    re.IGNORECASE,
)
EXCLUDED_PAGE = re.compile(
    r"/(?:news|jaunumi|blog|article|companies|uznemumi|suppliers|clients|partners)(?:/|$)",
    re.IGNORECASE,
)
PHONE = re.compile(r"(?<![\w+])(?:(?:\+371|00371)[ .()-]*)?([2689](?:[ .()-]*\d){7})(?![ .()-]*\d)")


def now():
    return datetime.now(UTC).isoformat()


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


class FetchError(Exception):
    pass


class SafeFetcher:
    """Public-IP-pinned HTTP, bounded reads, robots checks and per-origin throttling."""

    def __init__(self):
        self.robots = {}
        self.robots_errors = {}
        self.locks = {}
        self.guard = threading.Lock()
        self.last = {}
        self.delays = {}

    def raw(self, url, redirects=0, robots_fetch=False):
        p = urlsplit(url)
        if (
            p.scheme not in ("http", "https")
            or not p.hostname
            or p.username
            or p.password
            or p.port not in (None, 80, 443)
        ):
            raise FetchError("unsafe_url")
        port = p.port or (443 if p.scheme == "https" else 80)
        addresses = list(
            dict.fromkeys(
                x[4][0] for x in socket.getaddrinfo(p.hostname, port, type=socket.SOCK_STREAM)
            )
        )
        if not addresses or any(not ipaddress.ip_address(a).is_global for a in addresses):
            raise FetchError("non_public_address")
        addresses.sort(key=lambda a: ipaddress.ip_address(a).version)
        key = origin(url)
        with self.guard:
            lock = self.locks.setdefault(key, threading.Lock())
        with lock:
            time.sleep(max(0, self.delays.get(key, 1) - (time.monotonic() - self.last.get(key, 0))))
            self.last[key] = time.monotonic()
            conn = http.client.HTTPConnection(p.hostname, port, timeout=8)
            try:
                sock = socket.create_connection((addresses[0], port), timeout=8)
                if p.scheme == "https":
                    sock = ssl.create_default_context().wrap_socket(
                        sock, server_hostname=p.hostname
                    )
                conn.sock = sock
                conn.request(
                    "GET",
                    urlunsplit(("", "", p.path or "/", p.query, "")),
                    headers={
                        "Host": (("[" + p.hostname + "]") if ":" in p.hostname else p.hostname)
                        + (":" + str(port) if port != (443 if p.scheme == "https" else 80) else ""),
                        "User-Agent": USER_AGENT,
                        "Accept": "text/html,image/*;q=0.8,*/*;q=0.1",
                        "Accept-Encoding": "identity",
                    },
                )
                response = conn.getresponse()
                status, mime = response.status, response.getheader("Content-Type", "")
                redirect = response.getheader("Location")
                data = response.read(MAX_BYTES + 1)
                if len(data) > MAX_BYTES:
                    raise FetchError("response_too_large")
            finally:
                conn.close()
        if status in (301, 302, 303, 307, 308) and redirect:
            target = urljoin(url, redirect)
            if redirects >= 4:
                raise FetchError("redirect_limit")
            if denied_host(target):
                raise FetchError("denied_host_redirect")
            # Re-check permission at every redirected target, including a different host.
            if not robots_fetch and not self.allowed(target):
                raise FetchError(
                    self.robots_errors.get(origin(target), "robots_disallowed") + "_redirect"
                )
            return self.raw(target, redirects + 1, robots_fetch=robots_fetch)
        return status, mime, data, url

    def allowed(self, url):
        key = origin(url)
        with self.guard:
            entry = self.robots.get(key)
        if entry is None:
            try:
                status, _, data, _ = self.raw(key + "/robots.txt", robots_fetch=True)
                html = data.lstrip().lower().startswith((b"<!doctype html", b"<html"))
                if status in (404, 410):
                    entry = True
                elif status == 200 and html:
                    # The site answers /robots.txt with an ordinary page (often its home page):
                    # RFC 9309 ignores lines that are not rules, so there are none to obey.
                    # Default per-site spacing still applies.
                    entry = True
                elif status == 200:
                    entry = RobotFileParser()
                    entry.parse(data.decode("utf-8", "replace").splitlines())
                    delay = entry.crawl_delay(USER_AGENT) or 1
                    rate = entry.request_rate(USER_AGENT)
                    if rate and rate.requests:
                        delay = max(delay, rate.seconds / rate.requests)
                    if delay > 10:
                        entry = False
                        self.robots_errors[key] = "robots_crawl_delay_exceeds_budget"
                    else:
                        self.delays[key] = max(1, delay)
                else:
                    entry = False
                    self.robots_errors[key] = (
                        f"robots_http_{status}" if status != 200 else "robots_invalid_html"
                    )
            except (OSError, ValueError, FetchError, http.client.HTTPException) as exc:
                entry = False
                self.robots_errors[key] = (
                    "robots_fetch_" + type(exc).__name__ + ": " + str(exc)[:100]
                )
            with self.guard:
                self.robots[key] = entry
        return entry if isinstance(entry, bool) else entry.can_fetch(USER_AGENT, url)

    def page(self, url):
        if not self.allowed(url):
            raise FetchError(self.robots_errors.get(origin(url), "robots_disallowed"))
        status, mime, data, final = self.raw(url)
        if status != 200:
            raise FetchError(f"http_{status}")
        if "html" not in mime.lower():
            raise FetchError("not_html")
        charset = re.search(r"charset=([\w-]+)", mime, re.IGNORECASE)
        try:
            html = data.decode(charset.group(1) if charset else "utf-8", "replace")
        except LookupError:
            html = data.decode("utf-8", "replace")
        if (
            re.search(
                r"verify you are human|captcha|access denied|just a moment",
                html[:15000],
                re.IGNORECASE,
            )
            and len(html) < 50000
        ):
            raise FetchError("challenge_or_denied")
        return Page(html, final)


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


def candidate_urls(record):
    # Provider text is data only. No model picks websites or interprets evidence.
    raw = record.get("result", "")
    found = re.findall(r"^.*?\((https?://[^\s)]+)\)\s*$", raw, re.MULTILINE)
    if "urls" in record:
        found.extend(record["urls"])
    return list(dict.fromkeys(u for u in found if permitted_candidate(u)))


def favicon(fetcher, pages, output):
    from PIL import Image

    urls = list(dict.fromkeys(u for page in pages for u in page.icons))
    if pages:
        urls.append(origin(pages[0].url) + "/favicon.ico")
    for url in urls[:3]:
        try:
            if not fetcher.allowed(url):
                continue
            status, _, data, final = fetcher.raw(url)
            if status != 200 or len(data) > 1_000_000:
                continue
            with Image.open(io.BytesIO(data)) as im:
                if im.width * im.height > 1_000_000:
                    continue
                im.load()
                im = im.convert("RGBA")
                im.thumbnail((128, 128))
                buf = io.BytesIO()
                im.save(buf, format="PNG")
            digest = hashlib.sha256(buf.getvalue()).hexdigest()
            path = output / "icons" / (digest + ".png")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(buf.getvalue())
            return {"source_url": final, "path": "icons/" + path.name, "sha256": digest}
        except (OSError, ValueError, FetchError, http.client.HTTPException):
            pass
    return None


_FETCH_ERRORS = (OSError, ValueError, FetchError, http.client.HTTPException)
SITES_PER_COMPANY = 3
PAGES_PER_SITE = 5


def _host_groups(candidates):
    """Candidate URLs grouped by host, in first-seen order."""
    groups = {}
    for url in candidates:
        groups.setdefault(host_key(url), []).append(url)
    return groups


def _link_priority(url):
    """Prefer explicit legal/contact pages over repeated About navigation."""
    path = urlsplit(url).path
    if re.search(r"kontakt|contact|rekviz", path, re.IGNORECASE):
        return 0
    if re.search(r"privat|privacy|cookie|sikdat|legal|noteikum|terms", path, re.IGNORECASE):
        return 1
    return 2


def _contact_links(page, host):
    """Same-host links whose label or path looks like a contact/legal page."""
    return [
        u
        for u, label in page.links
        if host_key(u) == host and CONTACT.search(label + " " + urlsplit(u).path)
    ]


def _host_page(fetcher, url, host):
    """Fetch ``url``; a redirect off the host (or to a non-permitted URL) is a failure."""
    page = fetcher.page(url)
    if host_key(page.url) != host or not permitted_candidate(page.url):
        raise FetchError("different_domain_redirect")
    return page


def _crawl_host(company, host, seeds, fetcher, verify, attempts):
    """Read up to PAGES_PER_SITE pages of one host, contacts first, until owner evidence and a second page."""
    pages, queue, visited = [], [origin(seeds[0]) + "/", *seeds[:3]], set()
    evidence = None
    while queue and len(visited) < PAGES_PER_SITE:
        url = queue.pop(0).split("#")[0]
        if url in visited or host_key(url) != host or not permitted_candidate(url):
            continue
        visited.add(url)
        try:
            page = _host_page(fetcher, url, host)
            pages.append(page)
            attempts.append({"url": url, "final_url": page.url, "status": "fetched"})
            if evidence is None:
                evidence = verify(company, page, pages[0])
            queue = sorted(
                dict.fromkeys([*queue, *_contact_links(page, host)[:16]]), key=_link_priority
            )
        except _FETCH_ERRORS as exc:
            attempts.append({"url": url, "status": "blocked_or_failed", "reason": str(exc)[:160]})
            continue
        if evidence and len(pages) >= 2:
            break
    return pages, evidence


def _accept_site(result, company, pages, evidence, fetcher, output):
    """Record the verified website, its business phones and contact-page phones."""
    result["websites"].append(
        {
            "url": origin(pages[0].url),
            "evidence": evidence,
            "favicon": favicon(fetcher, pages, output),
        }
    )
    phones = {p["number"]: p for page in pages for p in business_phones(page)}
    result["phones"].extend(phones.values())
    result["contact_page_phones"] = verified_contact_phones(company, pages, pages[0].url)
    result["status"] = "verified"


def _final_status(result):
    """No candidates, or every fetch blocked, overrides the verification status."""
    if not result["candidates"]:
        return "no_candidate"
    if result["attempts"] and all(a["status"] != "fetched" for a in result["attempts"]):
        return "blocked"
    return result["status"]


def enrich(company, record, fetcher, output, verify=None):
    """Fetch candidate sites; ``verify`` (default verify_page) decides owner evidence."""
    verify = verify or verify_page
    result = {
        **company,
        "checked_at": now(),
        "rules_version": VERSION,
        "status": "unverified",
        "websites": [],
        "phones": [],
        "attempts": [],
        "candidates": candidate_urls(record),
    }
    for host, seeds in list(_host_groups(result["candidates"]).items())[:SITES_PER_COMPANY]:
        pages, evidence = _crawl_host(company, host, seeds, fetcher, verify, result["attempts"])
        if evidence:
            _accept_site(result, company, pages, evidence, fetcher, output)
            break
    result["status"] = _final_status(result)
    return result


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    tmp.replace(path)


REPORT_STYLE = (
    "body{font:15px system-ui;margin:32px;color:#24332c;background:#faf9f6}"
    "table{border-collapse:collapse;width:100%;background:white}"
    "td,th{text-align:left;padding:14px;vertical-align:top;border-bottom:1px solid #ddd}"
    "a{color:#176e64}small{color:#666}pre{white-space:pre-wrap;max-width:500px}"
    "img{vertical-align:middle}details{margin-top:8px}"
)
REPORT_INTRO = (
    "<h1>Company website pilot · 100 companies</h1><p>Deterministic rules, exact registration-number "
    "evidence. Unverified results are not published to company profiles. Phone labels and original "
    "evidence are retained in results.json.</p>"
)
REPORT_HEAD = (
    "<table><thead><tr><th>Company</th><th>Status</th><th>Website and evidence</th>"
    "<th>Public business contacts</th></tr></thead><tbody>"
)


def _evidence(summary, source_url, excerpt):
    return (
        f'<details><summary>{summary}</summary><a href="{escape(source_url, quote=True)}">Source</a>'
        f"<pre>{escape(excerpt)}</pre></details>"
    )


def report_html(summary, results):
    rows = []
    for r in results:
        sites = r["websites"]
        websites = "".join(
            f'<a href="{escape(w["url"], quote=True)}">{escape(w["url"])}</a>' for w in sites
        )
        evidence = "".join(
            _evidence("Matching evidence", w["evidence"]["source_url"], w["evidence"]["excerpt"])
            for w in sites
        )
        icons = "".join(
            f'<img width="24" height="24" src="{escape(w["favicon"]["path"], quote=True)}" alt="">'
            for w in sites
            if w.get("favicon")
        )
        phones = "".join(
            _evidence(escape(p["number"] + " · " + p["label"]), p["source_url"], p["evidence"])
            for p in r["phones"]
        )
        company = f"{icons} <strong>{escape(r['name'])}</strong><br><small>{r['registration_number']}</small>"
        rows.append(
            f"<tr><td>{company}</td><td>{r['status']}</td><td>{websites}{evidence}</td><td>{phones}</td></tr>"
        )
    return (
        '<!doctype html><meta charset="utf-8"><title>Salikums company web pilot</title>'
        f"<style>{REPORT_STYLE}</style>{REPORT_INTRO}<p>{escape(json.dumps(summary, ensure_ascii=False))}</p>"
        f"{REPORT_HEAD}{''.join(rows)}</tbody></table>"
    )


def select_sample(output, limit):
    """Export the default discovery page and its search queries for a manual run."""
    from ..companies.discovery import discover

    result = discover(limit=max(1, min(limit, 100)))
    sample = {
        "selection": {
            "order": "active companies, turnover descending, registration number tie-break",
            "year": result["year"],
            "snapshot_at": result["snapshot_at"],
        },
        "companies": [
            {k: row.get(k) for k in ("registration_number", "name", "address")}
            for row in result["items"]
        ],
    }
    save_json(output, sample)
    queries = [
        {
            "registration_number": c["registration_number"],
            "query": f'"{c["registration_number"]}" OR "{c["name"]}" kontakti',
        }
        for c in sample["companies"]
    ]
    save_json(output.with_name("search-queries.json"), queries)


def enrich_all(companies, records, output, workers, results):
    """Enrich pending companies concurrently, saving each result as it completes."""
    fetcher, total = SafeFetcher(), len(results) + len(companies)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(enrich, c, records.get(c["registration_number"], {}), fetcher, output): c
            for c in companies
        }
        for future in as_completed(futures):
            c = futures[future]
            try:
                result = future.result()
            except Exception as exc:  # noqa: BLE001 - one broken company must not stop the batch
                result = {
                    **c,
                    "status": "error",
                    "reason": type(exc).__name__,
                    "websites": [],
                    "phones": [],
                }
                result["checked_at"] = now()
            results.append(result)
            save_json(output / "companies" / (c["registration_number"] + ".json"), result)
            progress = {
                "done": len(results),
                "total": total,
                "company": c["name"],
                "status": result["status"],
            }
            print(json.dumps(progress, ensure_ascii=False), flush=True)


def current_phones(result):
    """Reapply the current extractor to retained phone evidence."""
    return [
        phone
        for phone in result.get("phones", [])
        if any(
            p["number"] == phone["number"]
            for p in business_phones(
                Page("<p>" + escape(phone["evidence"]) + "</p>", phone["source_url"])
            )
        )
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    select = sub.add_parser("select")
    select.add_argument("--output", type=Path, required=True)
    select.add_argument("--limit", type=int, default=100)
    run = sub.add_parser("run")
    run.add_argument("--sample", type=Path, required=True)
    run.add_argument("--search-results", type=Path, required=True)
    run.add_argument("--output", type=Path, required=True)
    run.add_argument("--workers", type=int, choices=range(1, 5), default=4)
    run.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if args.command == "select":
        select_sample(args.output, args.limit)
        return
    sample = json.loads(args.sample.read_text())
    records = {
        r["registration_number"]: r for r in json.loads(args.search_results.read_text())["records"]
    }
    args.output.mkdir(parents=True, exist_ok=True)
    fingerprint = hashlib.sha256(
        args.sample.read_bytes() + args.search_results.read_bytes() + str(VERSION).encode()
    ).hexdigest()
    manifest = {
        "fingerprint": fingerprint,
        "rules_version": VERSION,
        "selection": sample["selection"],
        "started_at": now(),
    }
    manifest_path = args.output / "manifest.json"
    if (
        args.resume
        and manifest_path.exists()
        and json.loads(manifest_path.read_text())["fingerprint"] != fingerprint
    ):
        parser.error("Resume inputs or matching rules differ; choose a new output directory.")
    save_json(manifest_path, manifest)
    results, pending = [], []
    for c in sample["companies"]:
        if not re.fullmatch(r"\d{11}", c["registration_number"]):
            parser.error("Pilot requires 11-digit company registration numbers.")
        path = args.output / "companies" / (c["registration_number"] + ".json")
        if args.resume and path.exists():
            results.append(json.loads(path.read_text()))
        else:
            pending.append(c)
    enrich_all(pending, records, args.output, args.workers, results)
    # Reapply extraction to retained evidence on resume as well as fresh results.
    # This keeps exported phone fields consistent with the current extractor.
    for result in results:
        result["phones"] = current_phones(result)
        save_json(args.output / "companies" / (result["registration_number"] + ".json"), result)
    ordering = {c["registration_number"]: i for i, c in enumerate(sample["companies"])}
    results.sort(key=lambda c: ordering[c["registration_number"]])
    counts = {
        s: sum(r["status"] == s for r in results) for s in sorted({r["status"] for r in results})
    }
    summary = {
        "companies": len(results),
        "statuses": counts,
        "with_phone": sum(bool(r.get("phones")) for r in results),
        "with_icon": sum(any(w.get("favicon") for w in r.get("websites", [])) for r in results),
        "finished_at": now(),
    }
    save_json(args.output / "results.json", {"summary": summary, "results": results})
    save_json(args.output / "verified.json", [r for r in results if r["status"] == "verified"])
    (args.output / "report.html").write_text(report_html(summary, results))
    print(json.dumps(summary, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
