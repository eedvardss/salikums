"""Site-first company contacts: Latvian websites -> owner registration number -> website, main phone, icon.

The name-guessing pipeline (company_web_pipeline) starts from a company and guesses domains; most
guesses do not exist. This pass starts from sites that do exist (published websites, PVD distance-selling
registrations, Common Crawl's .lv hosts), reads up to four public pages per site and asks which registered
company the site names as its owner. It also re-reads contact pages for the main phone and the largest icon.

A site is attributed only when one registry number qualifies on it: the exact 11-digit number after a
legal label (Reģ. nr., PVN, rekvizīti…), the company's meaningful name tokens in the same passage, and no
client/partner/developer wording. A number that qualifies on more than two sites (web studios, parked
domains) is not attributed by this pass. Phones are published only for legal entities, never next to a
person's role, and only one main number per company.

Sites that never print a registration number get a second, weaker rule (NAME_PROOF_RULE): the domain
is exactly a legal entity's whole name and one page shows that name with the company's UR registered
street address and house number. When several group companies qualify the site is left unattributed,
and published records rank this rule below a printed registration number.

One-off command; no schedule. Robots rules, public-IP pinning and per-site spacing come from SafeFetcher.

    .venv/bin/python -m atlas.webpresence.sites hosts --crawl CC-MAIN-2026-30 ...
    .venv/bin/python -m atlas.webpresence.sites scan --workers 32
    .venv/bin/python -m atlas.webpresence.sites proof-jobs      # second pass, then:
    .venv/bin/python -m atlas.webpresence.sites scan --jobs jobs-proof.json
    .venv/bin/python -m atlas.webpresence.sites consolidate
"""

import argparse
import collections
import hashlib
import http.client
import io
import json
import re
import sys
import threading
import time
import zlib
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import suppress
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from ..core.db import psycopg_url
from ..core.paths import RUNTIME
from . import enrichment as base
from .pipeline import owner_evidence_allowed

ROOT = RUNTIME / "company-web"
OUT = ROOT / "sites-v2"
RULE = "registry_owner_on_site"
# Second, weaker rule for sites that never print a registration number: the domain is the
# company's whole name and its pages show that name together with the UR registered address.
NAME_PROOF_RULE = "name_domain_with_address"
RULES_VERSION = 2
MAX_PAGES = 4
SITE_DEADLINE = 60
NATURAL_PERSON_FORMS = {
    "individuālais komersants",
    "individuālais uzņēmums",
    "zemnieku saimniecība",
    "zvejnieku saimniecība",
}
NUMBER = re.compile(r"(?<!\d)(?:LV\s*)?(\d{11})(?!\d)", re.IGNORECASE)
# Context that names someone other than the site owner.
THIRD_PARTY = re.compile(
    r"klient|partner|piegadataj|supplier|customer|paraugs|piemers|sponsor|atbalstitaj"
    r"|izstradaj|izstradats|developed|design(?:ed)? by|made by|powered|hosting|mitinat|izgatavoj"
    r"|apdrosinatajs|insurer|banka:|bank:"
)
PRIORITY = (
    re.compile(r"kontakt|contact|rekviz|sazin", re.IGNORECASE),
    re.compile(
        r"privat|privacy|sikdat|cookie|noteikum|terms|legal|impressum|datu-aizsardz", re.IGNORECASE
    ),
    re.compile(r"par-mums|par_mums|about|uznemum|company", re.IGNORECASE),
)
PERSON = re.compile(
    r"vaditaj|valdes|direktor|manager|director|specialist|parstav|kontaktpersona|personal|prese|press"
    r"|medij|gramatved|jurist|ceo|cfo|cto|agent|konsultant|treneri|arsts|dr\."
)
PHONE_LABEL = re.compile(
    r"(?:talrun\w*|\btalr\b|\btel\b|\bt\b|phone|telephone|\bmob\w*|zvan\w*|call us)\s*[.:]?\s*$"
)


def now():
    return base.now()


def site_key(url):
    host = (urlsplit(url if "//" in url else "//" + url).hostname or "").lower().rstrip(".")
    return re.sub(r"^www\d*\.", "", host)


class SitePage(base.Page):
    """Page that also keeps <link rel=…icon…> declarations with their sizes."""

    def __init__(self, html, url):
        self.icon_links = []
        super().__init__(html, url)

    def handle_starttag(self, tag, attrs):
        if tag == "link":
            a = dict(attrs)
            rel = (a.get("rel") or "").lower()
            if "icon" in rel and a.get("href"):
                with suppress(ValueError):
                    self.icon_links.append(
                        (urljoin(self.url, a["href"]), rel, a.get("sizes") or "")
                    )
        super().handle_starttag(tag, attrs)


class Fetcher(base.SafeFetcher):
    def page(self, url):
        if not self.allowed(url):
            raise base.FetchError(self.robots_errors.get(base.origin(url), "robots_disallowed"))
        status, mime, data, final = self.raw(url)
        if status != 200:
            raise base.FetchError(f"http_{status}")
        if "html" not in mime.lower():
            raise base.FetchError("not_html")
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
            raise base.FetchError("challenge_or_denied")
        return SitePage(html, final)


# ---------------------------------------------------------------- registry


def load_registry():
    import psycopg

    registry = {}
    with psycopg.connect(psycopg_url()) as db:
        rows = db.execute(
            "select registration_number, name, address, coalesce(data->>'type_text', '') "
            "from companies where status = 'active'"
        )
        for number, name, address, form in rows:
            registry[number] = {
                "registration_number": number,
                "name": name,
                "address": address or "",
                "natural_person": form.strip().lower() in NATURAL_PERSON_FORMS,
            }
    return registry


# ---------------------------------------------------------------- page rules


def owner_matches(page, registry):
    """Registry numbers this page names as a legal owner, with the passage that shows it."""
    found = {}
    text = page.text
    for m in NUMBER.finditer(text):
        number = m.group(1)
        company = registry.get(number)
        if not company or number in found or not base.tokens(company["name"]):
            continue
        before = text[max(0, m.start() - 100) : m.start()]
        context = text[max(0, m.start() - 220) : m.end() + 180]
        if not base.LEGAL.search(base.normalized(before)):
            continue
        if not base.name_matches(company["name"], context):
            continue
        near = base.normalized(text[max(0, m.start() - 160) : m.start()])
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
            if at >= 0 and PERSON.search(base.normalized(text[max(0, at - 140) : at])):
                continue
            votes[number] += 2
            sources.setdefault(number, page.url)
        for m in base.PHONE.finditer(text):
            before = base.normalized(text[max(0, m.start() - 40) : m.start()])
            if not PHONE_LABEL.search(before) or re.search(r"(?:fax|fakss?)\s*[:.]?\s*$", before):
                continue
            if PERSON.search(base.normalized(text[max(0, m.start() - 140) : m.start()])):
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


def icon_candidates(home):
    def size(rel, sizes):
        if "apple-touch-icon" in rel:
            return 180
        values = [int(x) for x in re.findall(r"(\d+)x\d+", sizes)]
        return max(values) if values else (0 if "any" not in sizes else 64)

    ranked = sorted(
        {
            url: size(rel, sizes)
            for url, rel, sizes in home.icon_links
            if not url.lower().endswith(".svg")
        }.items(),
        key=lambda item: -item[1],
    )
    origin = base.origin(home.url)
    urls = [u for u, _ in ranked] + [origin + "/apple-touch-icon.png", origin + "/favicon.ico"]
    return list(dict.fromkeys(urls))


def best_icon(fetcher, home, output):
    """Largest decodable icon among the declared ones (stop once one is 96px or larger)."""
    from PIL import Image

    best = None
    for url in icon_candidates(home)[:5]:
        try:
            if not fetcher.allowed(url):
                continue
            status, _, data, final = fetcher.raw(url)
            if status != 200 or len(data) > 1_000_000:
                continue
            with Image.open(io.BytesIO(data)) as im:
                if im.width * im.height > 4_000_000:
                    continue
                im.load()
                width = min(im.width, im.height)
                if best and width <= best[0]:
                    continue
                im = im.convert("RGBA")
                im.thumbnail((128, 128))
                buf = io.BytesIO()
                im.save(buf, format="PNG")
            best = (width, buf.getvalue(), final)
            if width >= 96:
                break
        except (
            OSError,
            ValueError,
            base.FetchError,
            http.client.HTTPException,
            Image.DecompressionBombError,
        ):
            continue
    if not best:
        return None
    width, png, final = best
    digest = hashlib.sha256(png).hexdigest()
    path = output / "icons" / (digest + ".png")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)
    return {
        "source_url": final,
        "path": "icons/" + path.name,
        "sha256": digest,
        "source_width": width,
    }


# ---------------------------------------------------------------- one site


def address_pattern(address):
    """Street and house number of a UR address as a regex over normalized page text.

    "Rīga, Brīvības iela 40 - 27" matches "Brīvības ielā 40" or "brivibas 40"; the flat
    number is ignored. Addresses without a house number (farmsteads) give no pattern."""
    for part in reversed([p.strip() for p in (address or "").split(",")]):
        m = re.match(r"^\s*([^\d]*?)\s*(\d+)([a-z])?\b", base.normalized(part))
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
    """base.normalized(text) plus, for each of its characters, the index of the original one."""
    out, origin = [], []
    for i, char in enumerate(text):
        for c in base.normalized(char):
            out.append(c)
            origin.append(i)
    return "".join(out), origin


def name_proof(pages, company, registry=None):
    """Evidence that a site whose domain is the company's name belongs to it: one page shows
    the company's name tokens and its registered street address. None when not shown."""
    pattern = address_pattern(company.get("address"))
    if pattern is None:
        return None
    for page in pages:
        text, origin = _normalized_with_positions(page.text)
        m = pattern.search(text)
        if m and base.name_matches(company["name"], page.text):
            # Cut the excerpt from the original text around the address that matched.
            start, end = origin[m.start()], origin[m.end() - 1] + 1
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


_FETCH_ERRORS = (OSError, ValueError, base.FetchError, http.client.HTTPException)


def _home_page(fetcher, host, errors):
    """The site's home page over https, else http; None (errors noted) when neither answers."""
    for scheme in ("https", "http"):
        try:
            return fetcher.page(f"{scheme}://{host}/")
        except _FETCH_ERRORS as exc:
            errors.append(f"{scheme}: {str(exc)[:120]}")
    return None


def _priority_links(home, site):
    """One same-site link per PRIORITY pattern (contacts, about…), in priority order, without fragments."""
    links = [u for u, label in home.links if site_key(u) == site and base.permitted_candidate(u)]
    chosen = []
    for pattern in PRIORITY:
        for u in links:
            if pattern.search(urlsplit(u).path) and u.split("#")[0] not in chosen:
                chosen.append(u.split("#")[0])
                break
    return chosen


def _same_site_pages(fetcher, urls, site, started, errors):
    """Fetch ``urls`` until the site deadline; keep pages that did not leave the site."""
    pages = []
    for u in urls:
        if time.monotonic() - started > SITE_DEADLINE:
            errors.append("site_deadline")
            break
        try:
            page = fetcher.page(u)
            if site_key(page.url) == site:
                pages.append(page)
        except _FETCH_ERRORS as exc:
            errors.append(f"{u}: {str(exc)[:120]}")
    return pages


def _printed_owners(pages, registry, owners):
    """Add registry numbers the pages name as owner; the first page's evidence wins."""
    for page in pages:
        for number, evidence in owner_matches(page, registry).items():
            owners.setdefault(number, evidence)


def _name_proven(candidates, pages, registry):
    """Candidate legal entities whose name and registered address a page shows."""
    proven = {}
    for number in candidates:
        company = registry.get(number)
        if company and not company["natural_person"]:
            evidence = name_proof(pages, company, registry)
            if evidence:
                proven[number] = evidence
    return proven


def _apply_name_proof(result, candidates, pages, registry):
    """Attribute the site by NAME_PROOF_RULE only when exactly one candidate qualifies."""
    proven = _name_proven(candidates, pages, registry)
    # Group companies often share a name and an address: then the site names no single owner.
    if len(proven) == 1:
        result["owners"] = proven
    elif proven:
        result["ambiguous_name_proof"] = sorted(proven)


def scan_site(job, fetcher, registry, output):
    """Fetch up to MAX_PAGES public pages of one site and report owners, main phone and icon."""
    started = time.monotonic()
    host = job["host"]
    result = {
        "host": host,
        "checked_at": now(),
        "job": job,
        "pages": [],
        "errors": [],
        "owners": {},
    }
    home = _home_page(fetcher, host, result["errors"])
    if home is None:
        result["status"] = "unreachable"
        return result
    site = site_key(home.url)
    result["final_origin"] = base.origin(home.url)
    extra = _priority_links(home, site)[: MAX_PAGES - 1]
    pages = [home, *_same_site_pages(fetcher, extra, site, started, result["errors"])]
    result["pages"] = [p.url for p in pages]
    _printed_owners(pages, registry, result["owners"])
    if not result["owners"] and job.get("candidates"):
        _apply_name_proof(result, job["candidates"], pages, registry)
    result["phone"] = main_phone(pages)
    if time.monotonic() - started < SITE_DEADLINE:
        result["icon"] = best_icon(fetcher, home, output)
    result["status"] = "scanned"
    return result


# ---------------------------------------------------------------- jobs


def lv_hosts_from_crawl(crawl, cache):
    """Registrable .lv domains in one Common Crawl index, from the .lv index blocks only."""
    from . import commoncrawl as cc

    directory = cache / crawl / "cluster.idx"
    rows = cc.lv_blocks(
        cc.download(f"cc-index/collections/{crawl}/indexes/cluster.idx", directory).decode()
    )
    hosts = set()
    for file, offset, length in cc.groups(rows):
        block = cache / crawl / "blocks" / f"{Path(file).name}-{offset}.gz"
        data = cc.download(f"cc-index/collections/{crawl}/indexes/{file}", block, offset, length)
        while data:
            d = zlib.decompressobj(16 + zlib.MAX_WBITS)
            out = d.decompress(data)
            data = d.unused_data
            for line in out.split(b"\n"):
                if line.startswith(b"lv,"):
                    surt = line.split(b")", 1)[0].decode("ascii", "replace")
                    host = ".".join(reversed(surt.split(",")))
                    hosts.add(".".join(site_key(host).split(".")[-2:]))
    return hosts


def pvd_jobs():
    """PVD food-business registrations that name a distance-selling website."""
    import psycopg

    jobs = []
    with psycopg.connect(psycopg_url()) as db:
        rows = db.execute(
            "select holder_identifier, details::text from licences where register = 'pvd' "
            "and holder_identifier ~ '^[0-9]{11}$' and details::text ~* 'www\\.|https?://'"
        )
        for number, details in rows:
            for domain in re.findall(
                r"(?:https?://)?(?:www\.)?([a-z0-9][a-z0-9-]*(?:\.[a-z0-9-]+)*\.[a-z]{2,})",
                details,
                re.IGNORECASE,
            ):
                if re.search(r"\.(?:lv|com|eu|net|org|shop|store)$", domain, re.IGNORECASE):
                    jobs.append({"host": site_key(domain), "expected": number, "source": "pvd"})
    return jobs


def published_jobs():
    path = ROOT / "published/companies.json"
    rows = json.loads(path.read_text()) if path.exists() else {}
    return [
        {"host": site_key(r["website"]), "expected": number, "source": "published"}
        for number, r in rows.items()
        if r.get("website")
    ]


def build_jobs(args):
    jobs = {}

    def add(job):
        if not job["host"] or "." not in job["host"]:
            return
        current = jobs.get(job["host"])
        if current is None or (job.get("expected") and not current.get("expected")):
            jobs[job["host"]] = job

    for job in published_jobs():
        add(job)
    for job in pvd_jobs():
        add(job)
    for path in args.seed or []:
        for host in Path(path).read_text().split():
            add({"host": site_key(host), "source": Path(path).name})
    for crawl in args.crawl or []:
        for host in sorted(lv_hosts_from_crawl(crawl, OUT / "commoncrawl")):
            add({"host": host, "source": crawl})
    OUT.mkdir(parents=True, exist_ok=True)
    base.save_json(
        OUT / "jobs.json", sorted(jobs.values(), key=lambda j: (not j.get("expected"), j["host"]))
    )
    counts = collections.Counter(j["source"] for j in jobs.values())
    return {"jobs": len(jobs), "by_source": dict(counts)}


# ---------------------------------------------------------------- run


# Unreachable sites worth one more try: an HTML page at /robots.txt (now read as no rules),
# timeouts, refused connections and server errors. Dead domains, certificate failures,
# bot challenges and 403s are not retried.
RETRYABLE = re.compile(
    r"robots_invalid_html|timed out|Timeout|refused|http_5\d\d|robots_http_5\d\d|Connection reset"
)
NOT_RETRYABLE = re.compile(
    r"gaierror|nodename|SSL|CERTIFICATE|challenge_or_denied|http_403|robots_http_4"
)


def name_index(registry):
    """Whole normalized company names -> registration numbers, for legal entities only."""
    index = collections.defaultdict(list)
    for number, company in registry.items():
        if company["natural_person"]:
            continue
        whole = "".join(t for t in base.tokens(company["name"]) if len(t) >= 2)
        if len(whole) >= 4:
            index[whole].append(number)
    return index


def proof_jobs(registry=None):
    """One-off second pass: sites without an owner whose domain is a company's whole name
    (re-read for name + address), and retryable unreachable sites."""
    registry = registry or load_registry()
    index = name_index(registry)
    published = json.loads((ROOT / "published/companies.json").read_text())
    jobs, stats = [], collections.Counter()
    for path in sorted((OUT / "sites").glob("*.json")):
        r = json.loads(path.read_text())
        if r.get("owners"):
            continue
        host = r["host"].lower().removeprefix("www.")
        candidates = (
            []
            if host.count(".") > 1
            else [n for n in index.get(_registrable_label(host), []) if n not in published]
        )
        # Each scheme's attempt is judged on its own: a broken https certificate does not
        # stop a retry over http that only failed on an HTML robots.txt.
        retry = r.get("status") == "unreachable" and any(
            RETRYABLE.search(e) and not NOT_RETRYABLE.search(e) for e in r.get("errors", [])
        )
        if r.get("status") == "scanned" and candidates:
            stats["name_candidates"] += 1
        elif retry:
            stats["retry_unreachable"] += 1
        else:
            continue
        job = {**r["job"], "host": r["host"], "pass": "proof-2026-10-12"}
        if candidates:
            job["candidates"] = candidates
        jobs.append(job)
    base.save_json(OUT / "jobs-proof.json", jobs)
    return dict(stats, jobs=len(jobs))


def result_path(host):
    return OUT / "sites" / (hashlib.sha256(host.encode()).hexdigest() + ".json")


def scan(args):
    jobs = json.loads((OUT / (args.jobs or "jobs.json")).read_text())
    done = set()
    if args.jobs:
        # A second pass re-reads sites that already have a result; resume by its pass marker.
        for job in jobs:
            path = result_path(job["host"])
            if path.exists() and json.loads(path.read_text()).get("job", {}).get("pass") == job.get(
                "pass"
            ):
                done.add(job["host"])
    else:
        done = {j["host"] for j in jobs if result_path(j["host"]).exists()}
    pending = [j for j in jobs if j["host"] not in done]
    if args.limit:
        pending = pending[: args.limit]
    (OUT / "sites").mkdir(parents=True, exist_ok=True)
    registry = load_registry()
    fetcher = Fetcher()
    lock = threading.Lock()
    stats = collections.Counter()
    started = time.time()

    def run(job):
        result = scan_site(job, fetcher, registry, OUT)
        base.save_json(result_path(job["host"]), result)
        return result

    with ThreadPoolExecutor(args.workers) as pool:
        futures = [pool.submit(run, job) for job in pending]
        for i, future in enumerate(as_completed(futures), 1):
            try:
                r = future.result()
                with lock:
                    stats[r["status"]] += 1
                    stats["with_owner"] += bool(r["owners"])
                    stats["with_phone"] += bool(r.get("phone"))
                    stats["with_icon"] += bool(r.get("icon"))
            except Exception as exc:  # noqa: BLE001 - one broken site must not stop the run
                stats["worker_error"] += 1
                print(json.dumps({"error": repr(exc)[:200]}), flush=True)
            if i % 200 == 0 or i == len(futures):
                rate = i / max(1, time.time() - started) * 60
                summary = {
                    "done": i,
                    "pending": len(futures),
                    "per_minute": round(rate, 1),
                    **stats,
                }
                base.save_json(OUT / "scan-summary.json", summary)
                print(json.dumps(summary), flush=True)


def _registrable_label(host):
    labels = host.lower().removeprefix("www.").split(".")
    return re.sub(r"[^a-z0-9]", "", labels[-2] if len(labels) > 1 else labels[0])


def host_name_score(host, name):
    """How plainly the domain carries the company's own name: 3 for exactly the name
    ("parotests.lv" for PAROTESTS), 2 for the name inside a longer domain ("testex.lv" for
    Testex, "parotestsmajas.lv" for PAROTESTS), 1 for one distinctive word, 0 for a brand it
    sells. Only the registered domain counts, so "fonds.testvieta.lv" does not match "fonds"."""
    label = _registrable_label(host)
    words = [t for t in base.tokens(name) if len(t) >= 4]
    whole = "".join(t for t in base.tokens(name) if len(t) >= 2)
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


def _site_owner(r, owner_sites, published, stats):
    """The registration number a site result is attributed to, or None (counted in ``stats``)."""
    owners = r.get("owners", {})
    expected = r["job"].get("expected")
    if expected and expected in owners:
        return expected
    if expected and r["job"].get("source") == "published":
        return expected  # already verified by the strict pipeline; refresh contacts only
    if len(owners) == 1:
        number = next(iter(owners))
        if owner_sites[number] > 2 and number not in published:
            stats["multi_site_owner_dropped"] += 1
            return None
        return number
    if owners:  # several owners named; a site naming none is not counted
        stats["ambiguous_owners"] += 1
    return None


def _choose_sites(results, registry, published, stats):
    """Best-ranked site result per registered company: {number: (rank, result)}."""
    # How many sites name each number as owner (web studios and parked domains name many).
    owner_sites = collections.Counter(n for r in results for n in r.get("owners", {}))
    chosen = {}
    for r in results:
        number = _site_owner(r, owner_sites, published, stats)
        if number is None or number not in registry:
            continue
        previous = chosen.get(number)
        current = urlsplit(published.get(number, {}).get("website") or "").hostname or ""
        rank = site_rank(r, number, registry[number]["name"], current.lower().removeprefix("www."))
        if previous and previous[0] >= rank:
            continue
        chosen[number] = (rank, r)
    return chosen


def _company_phones(r, company, phone_owners, stats):
    """The site's main phone as the company's phone list; none for shared, template or personal numbers."""
    phone = r.get("phone")
    if phone and (phone_owners[phone["number"]] > 2 or placeholder(phone["number"][4:])):
        stats["shared_or_template_phone_dropped"] += 1
        phone = None
    if not phone or company["natural_person"]:
        return []
    return [{"number": phone["number"], "source_url": phone["source_url"], "rule": phone["rule"]}]


def _company_website(r, number, evidence, published):
    website = {
        "url": r.get("final_origin") or base.origin("https://" + r["host"]),
        "evidence": evidence,
    }
    if r.get("icon"):
        website["favicon"] = r["icon"]
    elif number in published:
        website["favicon"] = _published_icon(number)
    return website


def consolidate(args):
    """Turn site results into publishable company records under sites-v2/companies."""
    registry = load_registry()
    published = json.loads((ROOT / "published/companies.json").read_text())
    results = [json.loads(p.read_text()) for p in (OUT / "sites").glob("*.json")]
    stats = collections.Counter()
    chosen = _choose_sites(results, registry, published, stats)
    # A number on more than two companies' sites is a web studio's, a group switchboard or a template.
    phone_owners = collections.Counter(
        r["phone"]["number"] for _, r in chosen.values() if r.get("phone")
    )
    companies = OUT / "companies"
    companies.mkdir(parents=True, exist_ok=True)
    for number, (_, r) in chosen.items():
        company = registry[number]
        evidence = r["owners"].get(number)
        if evidence is None:
            evidence = _published_evidence(number)
        if evidence is None:
            continue
        phones = _company_phones(r, company, phone_owners, stats)
        website = _company_website(r, number, evidence, published)
        base.save_json(
            companies / (number + ".json"),
            {
                "registration_number": number,
                "name": company["name"],
                "checked_at": r["checked_at"],
                "status": "verified",
                "decision": "accepted",
                "automatic_rules_version": RULES_VERSION,
                "websites": [website],
                "phones": phones,
            },
        )
        stats["companies"] += 1
        stats["new"] += number not in published
        stats["with_phone"] += bool(phones)
        stats["with_icon"] += bool(website.get("favicon"))
    base.save_json(OUT / "consolidate-summary.json", dict(stats))
    return dict(stats)


_SOURCES = None


def _source_records(number):
    """Strict-pipeline records for a published company (all source directories)."""
    global _SOURCES
    if _SOURCES is None:
        _SOURCES = [p for p in ROOT.glob("*/companies") if p.parent.name != "sites-v2"]
        _SOURCES += [p for p in ROOT.glob("*/verified/companies")]
    for directory in _SOURCES:
        path = directory / (number + ".json")
        if path.exists():
            with suppress(ValueError, OSError):
                record = json.loads(path.read_text())
                if record.get("decision") == "accepted" and record.get("websites"):
                    yield directory.parent, record


def _published_evidence(number):
    for _, record in _source_records(number):
        evidence = record["websites"][0].get("evidence")
        if evidence and evidence.get("registration_number") == number:
            return evidence
    return None


def _published_icon(number):
    """Carry an existing cached icon into this output directory."""
    for source, record in _source_records(number):
        icon = record["websites"][0].get("favicon")
        if icon and (source / icon["path"]).is_file():
            target = OUT / icon["path"]
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((source / icon["path"]).read_bytes())
            return icon
    return None


# Strict-pipeline outputs published before this pass; sites-v2 goes last so its fresher records win.
PRIOR_SOURCES = (
    "autonomous-next100",
    "autonomous-all",
    "retry-audit-v3",
    "commoncrawl-2026-39/verified",
    "remote-bulk",
    "timeout-retry-mac",
    "timeout-retry-remote",
)


def publish_all():
    """Republish every source plus sites-v2; never a phone for a natural person's business."""
    from .publication import ROOT as PUBLISHED
    from .publication import publish

    sources = [ROOT / s for s in PRIOR_SOURCES if (ROOT / s / "companies").is_dir()] + [OUT]
    result = publish(sources)
    registry = load_registry()
    path = PUBLISHED / "companies.json"
    rows = json.loads(path.read_text())
    stripped = 0
    for number, row in rows.items():
        if row.get("phones") and registry.get(number, {}).get("natural_person"):
            row["phones"] = []
            stripped += 1
    base.save_json(path, rows)
    return {
        **result,
        "with_phone": sum(bool(r["phones"]) for r in rows.values()),
        "natural_person_phones_removed": stripped,
    }


def main(argv=None):
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = p.add_subparsers(dest="command", required=True)
    h = sub.add_parser("hosts", help="build the job list")
    h.add_argument("--crawl", action="append", help="Common Crawl id; .lv hosts are added")
    h.add_argument("--seed", action="append", help="text file of extra hosts")
    s = sub.add_parser("scan", help="scan pending sites")
    s.add_argument("--workers", type=int, default=32)
    s.add_argument("--limit", type=int)
    s.add_argument("--jobs", help="job file in sites-v2 instead of jobs.json (re-scans its hosts)")
    sub.add_parser(
        "proof-jobs", help="second pass: name-domain proof and retryable unreachable sites"
    )
    sub.add_parser("consolidate", help="write publishable records")
    sub.add_parser("publish", help="republish all sources with sites-v2")
    args = p.parse_args(argv)
    if args.command == "hosts":
        print(json.dumps(build_jobs(args)))
    elif args.command == "scan":
        scan(args)
    elif args.command == "proof-jobs":
        print(json.dumps(proof_jobs()))
    elif args.command == "consolidate":
        print(json.dumps(consolidate(args)))
    else:
        print(json.dumps(publish_all()))


if __name__ == "__main__":
    sys.exit(main())
