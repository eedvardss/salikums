"""Link emission installations to companies, recording how each link was established.

Methods, strongest first (the method is stored with the link and shown):

* ``registry_number``: the source itself publishes the operator's registration number
  (EU ETS operator list) and a company with that exact number exists.
* ``permit_number``: the installation's permit number equals a VVD permit number whose
  operator has exactly one registration number.
* ``permit_site_name``: an E-PRTR facility lies within ``SITE_RADIUS_M`` of a VVD permit
  site whose operator's name is contained in the facility name; the number comes from
  the permit.
* ``exact_name``: the company name inside the installation's name equals exactly one
  company name after case, accent, quote and legal-form normalisation, and the legal
  forms do not contradict each other. Several companies with the same name: no link.

An unmatched installation stays stored without a company. Nothing is guessed from
partial or similar names.
"""

import math
import re
import unicodedata
from collections import defaultdict

from ..core.registration_numbers import legal_entity_number_from

SITE_RADIUS_M = 400
MIN_KEY = 5  # shorter name cores are too generic to compare inside a longer name

LEGAL_FORMS = {"sia": "sia", "as": "as", "ik": "ik", "zs": "zs"}
FORM_PHRASES = (
    (("sabiedriba", "ar", "ierobezotu", "atbildibu"), "sia"),
    (("akciju", "sabiedriba"), "as"),
    (("individualais", "komersants"), "ik"),
    (("zemnieku", "saimnieciba"), "zs"),
)
QUOTES = "\"„“”«»'‘’`´"
_FORM = r"(?:SIA|AS|A/S|Akciju sabiedrība|Sabiedrība ar ierobežotu atbildību)"
_QUOTED = rf"[{QUOTES}]+([^{QUOTES}]{{2,80}}?)[{QUOTES}]+"
QUOTED_NAME = re.compile(
    rf"(?:(?<!\w)({_FORM})\s*)?{_QUOTED}(?:\s*,?\s*({_FORM})(?!\w))?", re.IGNORECASE
)


def fold(text):
    text = unicodedata.normalize("NFKD", text or "").casefold().replace("a/s", "as")
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^0-9a-z]+", " ", text).split()


def split_name(text):
    """(legal form or None, name core without spaces) of a company name."""
    tokens, core, form = fold(text), [], None
    i = 0
    while i < len(tokens):
        for phrase, short in FORM_PHRASES:
            if tuple(tokens[i : i + len(phrase)]) == phrase:
                form, i = form or short, i + len(phrase)
                break
        else:
            if tokens[i] in LEGAL_FORMS:
                form = form or LEGAL_FORMS[tokens[i]]
            else:
                core.append(tokens[i])
            i += 1
    return form, "".join(core)


def name_candidates(text, *, whole=False):
    """Company names found in an installation's name: quoted names next to a legal form,
    and, for names that are known to be company names, the whole text."""
    found = []
    for match in QUOTED_NAME.finditer(text or ""):
        before, name, after = match.groups()
        if before or after:
            form, key = split_name(f"{before or after} {name}")
            if key:
                found.append((form, key))
    if whole and not found:
        form, key = split_name(text)
        if key:
            found.append((form, key))
    return found


def registration_number(value):
    """A Latvian legal-entity number from a published value such as 'LV40003900024'."""
    return legal_entity_number_from(value)


def distance_m(a_lat, a_lon, b_lat, b_lon):
    dy = (a_lat - b_lat) * 111_320
    dx = (a_lon - b_lon) * 111_320 * math.cos(math.radians((a_lat + b_lat) / 2))
    return math.hypot(dx, dy)


def company_index(conn, keys):
    """{name core: [(registration number, form, name, status)]} for the wanted cores."""
    index = defaultdict(list)
    with conn.cursor(name="env_company_names") as cursor:
        cursor.execute("SELECT registration_number, name, status FROM companies")
        for number, name, status in cursor:
            form, key = split_name(name)
            if key in keys:
                index[key].append((number, form, name, status))
    return index


def link_installations(conn, installations, permits):
    """Fill company_number/match_method/match_evidence on each installation dict.

    ``permits`` are dicts with record_number, family, operator_identifier,
    operator_name, latitude and longitude (the published VVD permits).
    """
    candidates = {}
    for item in installations:
        names = name_candidates(item["name"], whole=False)
        if item.get("holder_name"):
            names += name_candidates(item["holder_name"], whole=item["kind"] != "eprtr_facility")
        candidates[item["id"]] = names
    index = company_index(conn, {key for names in candidates.values() for _, key in names})
    declared = {registration_number(i.get("holder_identifier")) for i in installations} - {None}
    known = {
        row[0]
        for row in conn.execute(
            "SELECT registration_number FROM companies WHERE registration_number = ANY(%s)",
            (sorted(declared),),
        )
    }
    by_number = defaultdict(set)
    sites = []
    for permit in permits:
        by_number[permit["record_number"]].add(permit["operator_identifier"])
        if permit["latitude"] is not None:
            sites.append((permit, split_name(permit["operator_name"])[1]))
    for item in installations:
        link = _link(item, candidates[item["id"]], index, known, by_number, sites)
        item["company_number"], item["match_method"], item["match_evidence"] = link or (
            None,
            None,
            None,
        )
    return installations


def _link(item, names, index, known, by_number, sites):
    number = registration_number(item.get("holder_identifier"))
    if number in known:
        return number, "registry_number", item.get("holder_name")
    owners = by_number.get(item.get("permit_number") or "", set())
    if len(owners) == 1:
        return next(iter(owners)), "permit_number", item["permit_number"]
    if item["kind"] == "eprtr_facility" and item["latitude"] is not None:
        text = "".join(fold(item["name"]))
        near = {
            (p["operator_identifier"], p["record_number"])
            for p, key in sites
            if len(key) >= MIN_KEY
            and key in text
            and distance_m(item["latitude"], item["longitude"], p["latitude"], p["longitude"])
            <= SITE_RADIUS_M
        }
        if len({reg for reg, _ in near}) == 1:
            reg, record = min(near)
            return reg, "permit_site_name", record
    for form, key in names:
        found = [c for c in index.get(key, ()) if form is None or c[1] is None or c[1] == form]
        if len(found) == 1:
            return found[0][0], "exact_name", found[0][2]
        if found:
            return None  # the first name found is ambiguous: no link rather than a guess
    return None
