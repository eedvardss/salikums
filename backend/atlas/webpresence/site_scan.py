"""Reading one site: up to four public pages, its owner, main phone and largest icon."""

import hashlib
import io
import re
import time
from contextlib import suppress
from urllib.parse import urljoin, urlsplit

from .enrichment import now
from .fetching import FETCH_ERRORS, SafeFetcher
from .page_evidence import Page, origin, permitted_candidate
from .site_rules import main_phone, name_proof, owner_matches, site_key

MAX_PAGES = 4
SITE_DEADLINE = 60
PRIORITY = (
    re.compile(r"kontakt|contact|rekviz|sazin", re.IGNORECASE),
    re.compile(
        r"privat|privacy|sikdat|cookie|noteikum|terms|legal|impressum|datu-aizsardz", re.IGNORECASE
    ),
    re.compile(r"par-mums|par_mums|about|uznemum|company", re.IGNORECASE),
)


class SitePage(Page):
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


class Fetcher(SafeFetcher):
    page_class = SitePage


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
    site = origin(home.url)
    urls = [u for u, _ in ranked] + [site + "/apple-touch-icon.png", site + "/favicon.ico"]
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
        except (*FETCH_ERRORS, Image.DecompressionBombError):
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


def _home_page(fetcher, host, errors):
    """The site's home page over https, else http; None (errors noted) when neither answers."""
    for scheme in ("https", "http"):
        try:
            return fetcher.page(f"{scheme}://{host}/")
        except FETCH_ERRORS as exc:
            errors.append(f"{scheme}: {str(exc)[:120]}")
    return None


def _priority_links(home, site):
    """One same-site link per PRIORITY pattern (contacts, about…), in priority order, without fragments."""
    links = [u for u, label in home.links if site_key(u) == site and permitted_candidate(u)]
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
        except FETCH_ERRORS as exc:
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
    result["final_origin"] = origin(home.url)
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
