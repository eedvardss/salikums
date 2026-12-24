"""One CSP vacancy row turned into a stored record: each portal publishes its own fields and formats."""

import json
import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from ..core.registration_numbers import legal_entity_number_from

SOURCE_KEY = "csp:vacancies"
# Portal numbers of vacancies_raw_all.src.
PORTALS = {1: "nva.gov.lv", 2: "cv.lv", 3: "visidarbi.lv", 4: "ss.lv"}

_SPACED_DIGITS = re.compile(r"(?<=\d)[\s\xa0](?=\d{3}(?!\d))")
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
_REG = re.compile(r"(?<![0-9])([0-9]{11})(?![0-9])")
_ALLCAPS_KEEP = {
    "IT",
    "IKT",
    "HR",
    "BIM",
    "CNC",
    "PR",
    "SEO",
    "CAD",
    "ERP",
    "CRM",
    "SQL",
    "VAS",
    "LV",
    "ES",
}
_PORTAL_URLS = {
    "nva.gov.lv": "https://cvvp.nva.gov.lv/",
    "visidarbi.lv": "https://www.visidarbi.lv/",
    "ss.lv": "https://www.ss.lv/",
}
_REMOTE = {"FULLY_REMOTE": "remote", "REMOTE": "remote", "HYBRID": "hybrid"}
MONTHLY = (Decimal(100), Decimal(50000))
HOURLY = (Decimal(1), Decimal(500))


def text(value, limit=200):
    if value is None:
        return None
    value = " ".join(str(value).split())
    return value[:limit] or None


def day(value):
    """The ISO date at the start of a string, else None."""
    value = text(value, 40)
    if not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def day_dmy(value):
    match = re.match(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", text(value, 40) or "")
    if not match:
        return None
    try:
        return date(int(match[3]), int(match[2]), int(match[1]))
    except ValueError:
        return None


def deadline_without_year(value, first_seen):
    """visidarbi.lv writes the deadline as «Termiņš 23.10»; the year is the first one that is not in the past."""
    match = re.search(r"(\d{1,2})\.(\d{1,2})", text(value, 40) or "")
    if not match:
        return None
    for year in (first_seen.year, first_seen.year + 1):
        try:
            candidate = date(year, int(match[2]), int(match[1]))
        except ValueError:
            return None
        if candidate >= first_seen - timedelta(days=31):
            return candidate
    return None


def decimal(value):
    """A plain non-negative number from a text field, else None."""
    value = str(value or "").strip()
    return Decimal(value) if re.fullmatch(r"\d+(\.\d+)?", value) else None


def amounts(value):
    value = _SPACED_DIGITS.sub("", str(value or ""))
    found = []
    for number in _NUMBER.findall(value):
        try:
            found.append(Decimal(number.replace(",", ".")))
        except InvalidOperation:
            continue
    return found[:2]


def salary(low, high, unit, basis=None):
    """(from, to, unit, basis); a missing bound stays None. All None when the figures are implausible."""
    low = low if low is not None and low > 0 else None
    high = high if high is not None and high > 0 else None
    figures = [value for value in (low, high) if value is not None]
    if not figures:
        return None, None, None, None
    if unit is None:
        unit = "hour" if max(figures) < 100 else "month"
    bounds = HOURLY if unit == "hour" else MONTHLY
    if min(figures) < bounds[0] or max(figures) > bounds[1]:
        return None, None, None, None
    if low is not None and high is not None and low > high:
        low, high = high, low
    return low, high, unit, basis


def sentence_case(title):
    """NVA writes professions in capitals; other titles are left as published."""
    if not title or title != title.upper() or not any(c.isalpha() for c in title):
        return title
    words = [w if w in _ALLCAPS_KEEP else w.lower() for w in title.split(" ")]
    first = words[0]
    words[0] = first if first in _ALLCAPS_KEEP else first[:1].upper() + first[1:]
    return " ".join(words)


def nva_location(address):
    address = text(address, 300)
    if address and address.upper().startswith("LATVIJA, "):
        address = address[len("LATVIJA, ") :]
    return address


def cv_workload(value):
    try:
        values = json.loads(value or "[]")
    except ValueError:
        return text(value)
    return text(", ".join(str(v) for v in values if v)) if isinstance(values, list) else None


def link_url(portal, value):
    """The portal's own link, only when it stays on that portal's host."""
    value = text(value, 400)
    prefix = _PORTAL_URLS.get(portal)
    return value if value and prefix and value.startswith(prefix) else None


# Portal fields a vacancy record takes from the ad; each portal reader fills those it publishes.
_NO_FIELDS = dict.fromkeys(
    ('title', 'posted', 'until', 'location', 'workload', 'schedule', 'remote', 'url', 'nva_number',
     'low', 'high', 'unit', 'basis')
)  # fmt: skip
_NVA_PAY_KINDS = {"Stundas tarifa likme": "hour", "Laika darba alga": "month"}


def _salary_fields(low, high, unit, basis=None):
    return dict(zip(("low", "high", "unit", "basis"), salary(low, high, unit, basis), strict=True))


def _nva_remote(row):
    if str(row["nva_remote"]).lower() == "true":
        return "remote"
    if str(row["nva_hybrid"]).lower() == "true":
        return "hybrid"
    return None


def _nva_fields(row, first_seen, number):
    fields = {"title": text(row["nva_title"]), "location": nva_location(row["nva_address"])}
    fields["nva_number"] = text(row["nva_nr"], 30)
    fields["workload"], fields["schedule"] = text(row["nva_load"]), text(row["nva_schedule"])
    fields["posted"], fields["until"] = day(row["nva_posted"]), day(row["nva_until"])
    kind = _NVA_PAY_KINDS.get(row["nva_pay_kind"])
    figures = amounts(row["nva_salary"])
    if figures:
        fields |= _salary_fields(figures[0], figures[-1], kind)  # one figure: from = to
    fields["remote"] = _nva_remote(row)
    if re.fullmatch(r"\d{6,12}", row.get("nva_id") or ""):
        fields["url"] = f"{_PORTAL_URLS['nva.gov.lv']}#/pub/vakances/{row['nva_id']}"
    return fields, None


def _cv_fields(row, first_seen, number):
    fields = {"title": text(row["cv_title"]), "workload": cv_workload(row["cv_times"])}
    town, country = text(row["cv_town"]), text(row["cv_country"])
    fields["location"] = (
        f"{town}, {country}" if town and country and country not in ("Latvia", "LV") else town
    )
    fields["posted"], fields["until"] = day(row["cv_posted"]), day(row["cv_until"])
    kind = "hour" if str(row["cv_hourly"]).lower() == "true" else "month"
    fields |= _salary_fields(decimal(row["cv_from"]), decimal(row["cv_to"]), kind)
    fields["remote"] = _REMOTE.get(str(row["cv_remote"]))
    return fields, None


def _visidarbi_basis(raw):
    if re.search(r"neto", raw, re.IGNORECASE):
        return "net"
    if re.search(r"bruto", raw, re.IGNORECASE):
        return "gross"
    return None


def _visidarbi_fields(row, first_seen, number):
    fields = {
        "title": text(row["vd_title"]),
        "location": text(row["vd_location"]),
        "workload": text(row["vd_time"]),
    }
    fields["until"] = deadline_without_year(row["vd_until"], first_seen)
    raw = str(row["vd_salary"] or "")
    figures = amounts(raw)
    if figures:
        kind = "hour" if re.search(r"/\s*st", raw, re.IGNORECASE) else None
        fields |= _salary_fields(figures[0], figures[-1], kind, _visidarbi_basis(raw))
    fields["url"] = link_url("visidarbi.lv", row["vd_link"])
    return fields, None


def _ss_fields(row, first_seen, number):
    """ss.lv ad fields, or a reason: posted by a natural person, or stating another registration number."""
    if text(row["ss_status"]) and "fiziska" in row["ss_status"].lower():
        return None, "natural_person"
    stated = _REG.search(row["ss_reg"] or "")
    if stated and stated[1] != number:
        return None, "registration_conflict"
    fields = {
        "title": text(row["ss_title"]),
        "location": text(row["ss_location"]),
        "schedule": text(row["ss_days"]),
    }
    fields["posted"] = day_dmy(row["ss_posted"])
    fields["url"] = link_url("ss.lv", row["ss_url"])
    return fields, None


_PORTAL_FIELDS = {
    "nva.gov.lv": _nva_fields,
    "cv.lv": _cv_fields,
    "visidarbi.lv": _visidarbi_fields,
    "ss.lv": _ss_fields,
}


def _with_extracted_pay(fields, row, portal):
    """The portal states no pay: fall back to the figure CSP's own extraction found, if it is plausible."""
    no_pay = fields["low"] is None and fields["high"] is None
    llm_pay = no_pay and row["llm_from"] and portal in ("visidarbi.lv", "ss.lv")
    if llm_pay and (row["llm_currency"] or "EUR").strip().upper() == "EUR":
        kind = "hour" if str(row["llm_hourly"] or "").strip().lower() == "true" else "month"
        fields |= _salary_fields(decimal(row["llm_from"]), decimal(row["llm_to"]), kind)
    return fields


def _portal(row):
    return PORTALS.get(int(row["src"])) if row.get("src") not in (None, "") else None


def _vacancy_record(row, number, portal, fields, first_seen, last_seen, as_of):
    record_number = str(row["id"])
    return {
        "id": f"{SOURCE_KEY}:{record_number}",
        "source_key": SOURCE_KEY,
        "record_number": record_number,
        "portal": portal,
        "portal_ad_id": text(row["ad_id"], 300),
        "nva_number": fields["nva_number"],
        "company_number": number,
        "link_method": int(row["link_method"]),
        "title": sentence_case(fields["title"]) or "Vakance",
        "isco_code": text(row.get("isco_code"), 10),
        "salary_from": fields["low"],
        "salary_to": fields["high"],
        "salary_unit": fields["unit"],
        "salary_basis": fields["basis"],
        "workload": fields["workload"],
        "schedule": fields["schedule"],
        "remote": fields["remote"],
        "location": fields["location"],
        "posted_on": fields["posted"],
        "valid_until": fields["until"],
        "url": fields["url"],
        "first_seen_on": first_seen,
        "last_seen_on": last_seen,
        "in_latest": last_seen >= as_of.get(portal, date.max),
    }


def normalise(row, as_of):
    """(record, None) for a vacancy to store, or (None, reason). ``as_of`` maps portal -> newest observation day."""
    number = legal_entity_number_from(row.get("nmk"))
    if not number:
        return None, "not_linked"
    if str(row.get("link_count")) != "1":
        return None, "ambiguous_link"
    portal = _portal(row)
    if portal is None:
        return None, "unknown_portal"
    first_seen, last_seen = day(row["first_seen"]), day(row["last_seen"])
    if first_seen is None or last_seen is None or last_seen < first_seen:
        return None, "bad_dates"
    portal_fields, reason = _PORTAL_FIELDS[portal](row, first_seen, number)
    if reason:
        return None, reason
    fields = _with_extracted_pay(_NO_FIELDS | portal_fields, row, portal)
    fields["location"] = fields["location"] or text(row.get("llm_city"))
    return _vacancy_record(row, number, portal, fields, first_seen, last_seen, as_of), None
