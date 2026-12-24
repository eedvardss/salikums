"""Parse official EIS and IUB procurement notices into open tenders and bids.

Pure functions only; ``atlas.procurement.import_notices`` downloads, verifies
and publishes. Sources (all CC0-1.0, daily):

* EIS announced procurements (``izsludinato-iepirkumu-datu-grupa``) and their
  amendments (``iepirkumu-grozijumu-datu-grupa``): status, submission deadline,
  CPV, procedure, planned value. The newest amendment's deadline replaces the
  originally announced one.
* EIS offer openings (``iepirkumu-piedavajumu-atversanu-datu-grupa``): one row
  per bidder and lot. Only Latvian legal-entity numbers are kept; personal codes,
  foreign identifiers and every bidder name are discarded during parsing.
* IUB eForms notices (``open.iub.gov.lv/data/notice``): competition notices of
  buyers outside EIS and BT-760 (offers received) from result notices. The newest
  ``clonedFrom`` version is authoritative and any result notice closes the
  competition. EIS stays authoritative for procedures it publishes.

A tender is open only when its source status is announced and its deadline,
interpreted in Europe/Riga, is still ahead. Nothing here infers eligibility.
"""

import hashlib
import re
from collections import defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from ..core.domain import clean, search_text
from ..funding.projects import ORGANISATION_ID
from .documents import IUB_PUBLICATION_HOSTS, official_url

RIGA = ZoneInfo("Europe/Riga")
EIS_HOSTS = {"eis.gov.lv", "www.eis.gov.lv"}
EIS_PROCUREMENT = re.compile(
    r"https://www\.eis\.gov\.lv/EKEIS/Supplier/Procurement/([0-9]{1,9})(?:[/?#]|$)"
)
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
CPV = re.compile(r"([0-9]{8}-[0-9])(?:\s+(.*))?", re.DOTALL)
OPEN_STATUS = "Izsludināts"
OPEN_LOT_STATUS = "Publicēta"

ANNOUNCED_COLUMNS = {
    "Iepirkuma_ID", "Iepirkuma_nosaukums", "Iepirkuma_identifikacijas_numurs", "Pasutitaja_nosaukums",
    "Pasutitaja_registracijas_numurs", "Iepirkuma_prieksmeta_veids", "CPV_kods_galvenais_prieksmets",
    "CPV_kodi_papildus_prieksmeti", "Iepirkuma_statuss", "Iepirkuma_izsludinasanas_datums",
    "Piedavajumu_iesniegsanas_datums", "Piedavajumu_iesniegsanas_laiks", "Ligumcenas_veids",
    "Planota_ligumcena", "Planota_ligumcena_no", "Planota_ligumcena_lidz", "Ligumcenas_valuta",
    "Regulejosais_tiesibu_akts", "Proceduras_veids", "Hipersaite_EIS_kura_pieejams_zinojums",
    "Hipersaite_uz_IUB_publikaciju", "Ir_dalijums_dalas", "Iepirkuma_dalas_nr", "Iepirkuma_dalas_statuss",
    "Dalas_ligumcenas_veids", "Dalas_planota_ligumcena", "Dalas_ligumcenas_valuta",
}  # fmt: skip
AMENDMENT_COLUMNS = {
    "Iepirkuma_ID", "Grozijumu_datums", "Piedavajumu_iesniegsanas_datumlaiks", "Hipersaite_uz_IUB_publikaciju",
}  # fmt: skip
OPENING_COLUMNS = {
    "Iepirkuma_ID", "Iepirkuma_nosaukums", "Iepirkuma_identifikacijas_numurs", "Pasutitaja_nosaukums",
    "Pasutitaja_registracijas_numurs", "Proceduras_veids", "DIS_piemerosana", "Iepirkuma_dalas_numurs", "Piedavajumu_atversanas_datums",
    "Pretendenta_nosaukums", "Pretendenta_registracijas_numurs", "Pretendenta_valsts",
    "Hipersaite_EIS_kura_pieejams_zinojums",
}  # fmt: skip

# eForms BT-105 procedure codes and Latvian notice subtypes, as EIS names them.
IUB_PROCEDURES = {
    "open": "Atklāts konkurss",
    "restricted": "Slēgts konkurss",
    "neg-w-call": "Konkursa procedūra ar sarunām",
    "neg-wo-call": "Sarunu procedūra",
    "comp-dial": "Konkursa dialogs",
    "innovation": "Inovācijas partnerība",
}
IUB_NOTICE_PROCEDURES = {
    "pil-planned-contract": "Mazie iepirkumi",
    "pil-contract-social": "2.pielikumā minēto pakalpojumu iepirkumi",
    "pil-design": "Metu konkurss",
}
IUB_LEGAL_BASIS = {
    "pil-over": "Publisko iepirkumu likums",
    "pil-under": "Publisko iepirkumu likums",
    "law-9": "Publisko iepirkumu likums",
    "spsil-over": "Sabiedrisko pakalpojumu sniedzēju iepirkumu likums",
    "spsil-under": "Sabiedrisko pakalpojumu sniedzēju iepirkumu likums",
    "adjil-over": "Aizsardzības un drošības jomas iepirkumu likums",
    "adjil-under": "Aizsardzības un drošības jomas iepirkumu likums",
    "mk_104": "MK noteikumi Nr. 104 (finansējuma saņēmēju iepirkumi)",
}


def unwrap(value):
    """EIS files up to 2023 wrap every value as a spreadsheet formula: ="9100"."""
    if value and value.startswith('="') and value.endswith('"'):
        return value[2:-1].replace('""', '"')
    return value


def text(value):
    """Clean source text; EIS escapes a double quote as two single quotes."""
    value = clean(value)
    return " ".join(value.replace("''", '"').split()) if value else None


def organisation(value):
    """A Latvian legal-entity number, or None (personal codes are never kept)."""
    value = clean(value)
    return value if value and ORGANISATION_ID.fullmatch(value) else None


def lot_key(value):
    value = clean(value)
    return value.lstrip("0") or "0" if value and value.isdigit() else (value or "")


def amount(value):
    value = clean(value)
    if not value:
        return None
    try:
        number = Decimal(value.replace(" ", "").replace(" ", "").replace(",", "."))
    except InvalidOperation:
        return None
    return number if number.is_finite() and number >= 0 else None


def day(value, fmt="%d.%m.%Y"):
    value = clean(value)
    if not value:
        return None
    try:
        return datetime.strptime(value, fmt).date()
    except ValueError:
        return None


def riga_time(date_value, time_value, fmt="%d.%m.%Y"):
    """An aware deadline: the published wall-clock time in Europe/Riga."""
    date_value, time_value = clean(date_value), clean(time_value) or "23:59"
    if not date_value:
        return None
    try:
        naive = datetime.strptime(f"{date_value} {time_value[:5]}", f"{fmt} %H:%M")
    except ValueError:
        return None
    return naive.replace(tzinfo=RIGA)


def cpv(value):
    """(code, label) from "71200000-0 Arhitektūras ...", or None."""
    match = CPV.fullmatch(text(value) or "")
    return (match[1], (text(match[2]) or "").rstrip(".") or None) if match else None


def cpv_list(value):
    # Labels may contain commas; split only before the next code.
    parts = re.split(r",\s*(?=[0-9]{8}-[0-9])", text(value) or "")
    return [item for item in map(cpv, parts) if item]


def eis_id(url):
    match = EIS_PROCUREMENT.match(clean(url) or "")
    return match[1] if match else None


def eis_url(procurement_id):
    return f"https://www.eis.gov.lv/EKEIS/Supplier/Procurement/{procurement_id}"


def iub_url(notice_id):
    return (
        f"https://eformsb.pvs.iub.gov.lv/show/{notice_id}"
        if UUID.fullmatch(notice_id or "")
        else None
    )


def _value(kind, single, low, high, currency):
    currency = clean(currency)
    if kind == "Paredzamā līgumcena" and amount(single) is not None:
        return {"value_kind": "estimated", "value": amount(single), "value_min": None, "value_max": None,
                "currency": currency}  # fmt: skip
    if kind == "Līgumcenas diapazons" and (amount(low) is not None or amount(high) is not None):
        return {"value_kind": "range", "value": None, "value_min": amount(low), "value_max": amount(high),
                "currency": currency}  # fmt: skip
    return None


def _no_value():
    return {
        "value_kind": None,
        "value": None,
        "value_min": None,
        "value_max": None,
        "currency": None,
    }


def require_columns(fieldnames, required, label):
    missing = sorted(required - set(fieldnames or []))
    if missing:
        raise ValueError(f"{label} schema changed; missing {missing}")


def announced(rows):
    """EIS announced procurements by ID; a later row (newer file) replaces earlier ones."""
    grouped = defaultdict(list)
    for row in rows:
        procurement_id = clean(row.get("Iepirkuma_ID"))
        if procurement_id and procurement_id.isdigit():
            grouped[procurement_id].append(row)
    result = {}
    for procurement_id, lots in grouped.items():
        # A procurement's rows all come from one yearly file; keep the newest file's rows.
        newest = lots[-1].get("_file")
        lots = [row for row in lots if row.get("_file") == newest]
        head = lots[0]
        divided = clean(head.get("Ir_dalijums_dalas")) == "Jā" and any(
            clean(r.get("Iepirkuma_dalas_nr")) for r in lots
        )
        open_lots = [r for r in lots if clean(r.get("Iepirkuma_dalas_statuss")) == OPEN_LOT_STATUS]
        value = _value(*(head.get(k) for k in ("Ligumcenas_veids", "Planota_ligumcena", "Planota_ligumcena_no",
                                              "Planota_ligumcena_lidz", "Ligumcenas_valuta")))  # fmt: skip
        if value is None and divided and open_lots:
            # Only a complete set of published lot estimates in one currency is summed.
            parts = [_value(r.get("Dalas_ligumcenas_veids"), r.get("Dalas_planota_ligumcena"), None, None,
                            r.get("Dalas_ligumcenas_valuta")) for r in open_lots]  # fmt: skip
            currencies = {p["currency"] for p in parts if p}
            if all(parts) and len(currencies) == 1:
                value = {**_no_value(), "value_kind": "lots_sum", "value": sum(p["value"] for p in parts),
                         "currency": currencies.pop()}  # fmt: skip
        main = cpv(head.get("CPV_kods_galvenais_prieksmets"))
        result[procurement_id] = {
            "procurement_id": procurement_id,
            "status": clean(head.get("Iepirkuma_statuss")),
            "divided": divided,
            "open_lots": len(open_lots),
            "title": text(head.get("Iepirkuma_nosaukums")),
            "reference": text(head.get("Iepirkuma_identifikacijas_numurs")),
            "buyer_number": clean(head.get("Pasutitaja_registracijas_numurs")),
            "buyer_name": text(head.get("Pasutitaja_nosaukums")),
            "cpv_code": main[0] if main else None,
            "cpv_label": main[1] if main else None,
            "cpv_additional": [{"code": c, "label": label} for c, label in cpv_list(head.get("CPV_kodi_papildus_prieksmeti"))],
            "subject_type": text(head.get("Iepirkuma_prieksmeta_veids")),
            "procedure": text(head.get("Proceduras_veids")),
            "legal_framework": text(head.get("Regulejosais_tiesibu_akts")),
            "published_on": day(head.get("Iepirkuma_izsludinasanas_datums")),
            "deadline_at": riga_time(head.get("Piedavajumu_iesniegsanas_datums"), head.get("Piedavajumu_iesniegsanas_laiks")),
            "eis_url": official_url(head.get("Hipersaite_EIS_kura_pieejams_zinojums"), EIS_HOSTS) or eis_url(procurement_id),
            "iub_url": official_url(head.get("Hipersaite_uz_IUB_publikaciju"), IUB_PUBLICATION_HOSTS),
            **(value or _no_value()),
        }  # fmt: skip
    return result


def amendments(rows):
    """The newest amendment per procurement: (amended_on, deadline_at, iub_url)."""
    latest = {}
    for position, row in enumerate(rows):
        procurement_id = clean(row.get("Iepirkuma_ID"))
        changed = day(row.get("Grozijumu_datums"))
        deadline = clean(row.get("Piedavajumu_iesniegsanas_datumlaiks")) or ""
        deadline_at = riga_time(*(deadline.split(" ", 1) + [""])[:2])
        if not procurement_id or not changed or not deadline_at:
            continue
        key = (changed, position)
        if procurement_id not in latest or key >= latest[procurement_id][0]:
            url = official_url(row.get("Hipersaite_uz_IUB_publikaciju"), IUB_PUBLICATION_HOSTS)
            latest[procurement_id] = (
                key,
                {"amended_on": changed, "deadline_at": deadline_at, "iub_url": url},
            )
    return {procurement_id: value for procurement_id, (_, value) in latest.items()}


def bidder(number, country):
    """(kind, stored number). Only Latvian legal-entity numbers are retained."""
    number, country = clean(number), clean(country)
    if number and ORGANISATION_ID.fullmatch(number):
        return "company", number
    if number and re.fullmatch(r"[0-3][0-9]{5}-?[0-9]{5}", number):
        return "person", None
    if country and country != "LATVIJA":
        return "foreign", None
    return ("unknown", None) if number else (None, None)


def openings(rows):
    """Bids and per-lot offer counts from EIS opening rows (names never retained)."""
    bids, lots = {}, {}
    for row in rows:
        procurement_id = clean(row.get("Iepirkuma_ID"))
        if not procurement_id or not procurement_id.isdigit():
            continue
        lot = lot_key(row.get("Iepirkuma_dalas_numurs"))
        dps = clean(row.get("DIS_piemerosana")) == "Jā"
        kind, number = bidder(
            row.get("Pretendenta_registracijas_numurs"), row.get("Pretendenta_valsts")
        )
        name = text(row.get("Pretendenta_nosaukums"))
        lot_entry = lots.setdefault(
            (procurement_id, lot),
            {
                "procurement_id": procurement_id,
                "lot": lot,
                "buyer_number": organisation(row.get("Pasutitaja_registracijas_numurs")),
                "dps": dps,
                "opened_on": day(row.get("Piedavajumu_atversanas_datums")),
                "year": row.get("_year"),
                "bidders": set(),
            },
        )
        if kind is None and not name:
            continue  # A lot opened without offers.
        # Distinct offers per lot; an unnamed identifier is hashed only for counting.
        identity = (
            number
            or hashlib.sha256(
                f"{kind}:{clean(row.get('Pretendenta_registracijas_numurs'))}:{name}".encode()
            ).hexdigest()
        )
        lot_entry["bidders"].add(identity)
        bids[(procurement_id, lot, identity)] = {
            "procurement_id": procurement_id,
            "lot": lot,
            "buyer_number": lot_entry["buyer_number"],
            "buyer_name": text(row.get("Pasutitaja_nosaukums")),
            "bidder_kind": kind or "unknown",
            "bidder_number": number,
            "dps": dps,
            "title": text(row.get("Iepirkuma_nosaukums")),
            "reference": text(row.get("Iepirkuma_identifikacijas_numurs")),
            "procedure": text(row.get("Proceduras_veids")),
            "opened_on": lot_entry["opened_on"],
            "year": row.get("_year"),
        }  # fmt: skip
    offers = [
        {
            **{k: v for k, v in lot.items() if k != "bidders"},
            "offers": len(lot["bidders"]),
            "source": "eis",
        }
        for lot in lots.values()
        if not lot["dps"]
    ]
    return list(bids.values()), offers


def _iub_day(name):
    match = re.search(r"([0-9]{2})-([0-9]{2})-([0-9]{4})\.json", name or "")
    return datetime(int(match[3]), int(match[2]), int(match[1])).date() if match else None


def dict_entries(value):
    """The dict entries of a JSON list; some notices publish an object or nothing instead."""
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def iub_eis_id(notice):
    process = notice.get("tenderingProcess") or {}
    terms = notice.get("tenderingTerms") or {}
    urls = [process.get("documentsURL"), terms.get("submissionURL")]
    urls += [
        c.get("url")
        for lot in dict_entries(notice.get("lots"))
        for c in dict_entries(lot.get("contracts"))
    ]
    return next((found for found in map(eis_id, urls) if found), None)


def pick_fields(value, shape):
    """The allowlisted part of a JSON value: shape maps keys to None (keep) or a sub-shape."""
    if isinstance(value, list):
        return [pick_fields(item, shape) for item in value if isinstance(item, dict)]
    if not isinstance(value, dict):
        return None
    return {
        key: value.get(key) if sub is None else pick_fields(value.get(key), sub)
        for key, sub in shape.items()
    }


# Every IUB field the import reads. Contact points, e-mails, phones, addresses
# and winner details are never cached or stored.
IUB_FIELDS = {
    "identifier": None, "procurementProcedureIdentifier": None, "clonedFrom": {"identifier": None},
    "formType": None, "noticeType": None, "name": None, "cpvType": None, "additionalCpvType": None,
    "procedureLegalBasis": None, "organizationData": {"identifier": None, "name": None},
    "procurementProject": {"procurementIdentifier": None, "mainNatureType": None},
    "tenderingProcess": {"procedureType": None, "documentsURL": None},
    "tenderingTerms": {"submissionURL": None},
    "lots": {
        "sequenceNumber": None,
        "additionalInformation": {"estimatedValue": None},
        "result": {"decisionDate": None},
        "contracts": {"url": None},
        "tenderingProcess": {
            "deadlineReceiptTendersEndDate": None, "deadlineReceiptTendersEndTime": None,
            "deadlineReceiptRequests": None, "deadlineReceiptRequestsTime": None,
            "receivedSubmissionsCount": None, "receivedSubmissionsStatistics": {"receivedNumberOfOffers": None},
        },
    },
}  # fmt: skip


def iub_projection(notice):
    return pick_fields(notice, IUB_FIELDS)


def iub_notices(notices):
    """Compact IUB notice versions: only the fields used for tenders and BT-760."""
    result = []
    for position, notice in enumerate(notices):
        identifier, procedure = (
            notice.get("identifier"),
            notice.get("procurementProcedureIdentifier"),
        )
        if not UUID.fullmatch(identifier or "") or not UUID.fullmatch(procedure or ""):
            continue
        organization = notice.get("organizationData") or {}
        lots = []
        for lot in dict_entries(notice.get("lots")):
            process = lot.get("tenderingProcess") or {}
            statistics = process.get("receivedSubmissionsStatistics") or {}
            offers = (
                statistics.get("receivedNumberOfOffers") if isinstance(statistics, dict) else None
            )
            offers = offers if offers is not None else process.get("receivedSubmissionsCount")
            deadline = riga_time(
                process.get("deadlineReceiptTendersEndDate"),
                process.get("deadlineReceiptTendersEndTime"),
                "%d/%m/%Y",
            )
            deadline = deadline or riga_time(
                process.get("deadlineReceiptRequests"),
                process.get("deadlineReceiptRequestsTime"),
                "%d/%m/%Y",
            )
            info = lot.get("additionalInformation") or {}
            result_info = lot.get("result") if isinstance(lot.get("result"), dict) else {}
            lots.append({
                "lot": lot_key(str(lot.get("sequenceNumber") or "")),
                "deadline_at": deadline,
                "estimated": amount(str(info.get("estimatedValue") or "")),
                "offers": int(offers) if str(offers).isdigit() else None,
                "decided_on": day(result_info.get("decisionDate"), "%d/%m/%Y"),
            })  # fmt: skip
        process = notice.get("tenderingProcess") or {}
        main = notice.get("cpvType")
        result.append({
            "identifier": identifier,
            "procedure_id": procedure,
            "cloned_from": (notice.get("clonedFrom") or {}).get("identifier"),
            "form": notice.get("formType"),
            "notice_type": notice.get("noticeType"),
            "day": notice.get("_day") or _iub_day(notice.get("_file")),
            "position": position,
            "eis_id": iub_eis_id(notice),
            "buyer_number": clean(str(organization.get("identifier") or "")),
            "buyer_name": text(organization.get("name")),
            "title": text(notice.get("name")),
            "reference": text((notice.get("procurementProject") or {}).get("procurementIdentifier")),
            "cpv_code": main if isinstance(main, str) and re.fullmatch(r"[0-9]{8}-[0-9]", main) else None,
            "cpv_additional": [c for c in notice.get("additionalCpvType") or [] if isinstance(c, str) and re.fullmatch(r"[0-9]{8}-[0-9]", c)],
            "procedure": IUB_PROCEDURES.get(process.get("procedureType")) or IUB_NOTICE_PROCEDURES.get(notice.get("noticeType")),
            "legal_framework": IUB_LEGAL_BASIS.get(notice.get("procedureLegalBasis")),
            "subject_type": {"supplies": "Piegāde", "services": "Pakalpojums", "works": "Būvdarbi"}.get(
                (notice.get("procurementProject") or {}).get("mainNatureType")),
            "lots": lots,
        })  # fmt: skip
    return result


def _newest(versions):
    """The authoritative version: not superseded by a clone, then the latest published."""
    superseded = {v["cloned_from"] for v in versions if v["cloned_from"]}
    heads = [v for v in versions if v["identifier"] not in superseded] or versions
    return max(heads, key=lambda v: (v["day"] or datetime.min.date(), v["position"]))


def _eis_tender(procurement_id, item, change, now):
    """An open EIS tender (deadline possibly moved by an amendment), or None when closed or unnamed."""
    deadline = change["deadline_at"] if change else item["deadline_at"]
    if item["status"] != OPEN_STATUS or not deadline or deadline <= now:
        return None
    if item["divided"] and not item["open_lots"]:
        return None
    buyer = organisation(item["buyer_number"])
    if not buyer or not item["title"] or not item["buyer_name"]:
        return None
    return {
        **{
            k: v
            for k, v in item.items()
            if k not in ("status", "divided", "open_lots", "procurement_id")
        },
        "id": f"eis:{procurement_id}",
        "source": "eis",
        "eis_procurement_id": procurement_id,
        "iub_notice_id": None,
        "buyer_number": buyer,
        "lot_count": item["open_lots"] if item["divided"] else None,
        "deadline_at": deadline,
        "deadline_changed_on": change["amended_on"] if change else None,
        "iub_url": (change or {}).get("iub_url") or item["iub_url"],
    }


def _by_procedure(iub):
    by_procedure = defaultdict(list)
    for notice in iub:
        by_procedure[notice["procedure_id"]].append(notice)
    return by_procedure


def _iub_value(notice):
    """Estimated value fields: the single estimate or the lots' sum, only when every lot has one."""
    estimates = [lot["estimated"] for lot in notice["lots"]]
    value = _no_value()
    if estimates and all(e is not None for e in estimates):
        # eForms BT-27 values in Latvian notices are published in euro.
        kind = "estimated" if len(estimates) == 1 else "lots_sum"
        value = {**value, "value_kind": kind, "value": sum(estimates), "currency": "EUR"}
    return value


def _first_published(competition):
    days = [v["day"] for v in competition if v["day"]]
    return min(days) if days else None


def _open_competition(versions, eis):
    """(newest competition notice, all competition versions, linked EIS ID) for an IUB-only open procedure.

    None when the procedure has a result notice, no competition notice, or EIS publishes it."""
    if any(v["form"] == "result" for v in versions):
        return None  # Awarded, cancelled or closed without a winner.
    competition = [v for v in versions if v["form"] == "competition"]
    if not competition:
        return None
    notice = _newest(competition)
    linked = notice["eis_id"] or next((v["eis_id"] for v in versions if v["eis_id"]), None)
    if linked and linked in eis:
        return None  # EIS publishes this procedure and its status.
    return notice, competition, linked


def _iub_tender(procedure_id, versions, eis, now, cpv_labels):
    """An open tender known only from IUB notices, or None."""
    found = _open_competition(versions, eis)
    if found is None:
        return None
    notice, competition, linked = found
    deadlines = [lot["deadline_at"] for lot in notice["lots"] if lot["deadline_at"]]
    buyer = organisation(notice["buyer_number"])
    if (
        not deadlines
        or max(deadlines) <= now
        or not buyer
        or not notice["title"]
        or not notice["buyer_name"]
    ):
        return None
    return {
        "id": f"iub:{procedure_id}",
        "source": "iub",
        "eis_procurement_id": linked,
        "iub_notice_id": notice["identifier"],
        "title": notice["title"],
        "reference": notice["reference"],
        "buyer_number": buyer,
        "buyer_name": notice["buyer_name"],
        "cpv_code": notice["cpv_code"],
        "cpv_label": cpv_labels.get(notice["cpv_code"]),
        "cpv_additional": [
            {"code": c, "label": cpv_labels.get(c)} for c in notice["cpv_additional"]
        ],
        "subject_type": notice["subject_type"],
        "procedure": notice["procedure"],
        "legal_framework": notice["legal_framework"],
        "published_on": _first_published(competition),
        "deadline_at": max(deadlines),
        "deadline_changed_on": notice["day"] if len(competition) > 1 else None,
        "lot_count": len(notice["lots"]) if len(notice["lots"]) > 1 else None,
        "eis_url": eis_url(linked) if linked else None,
        "iub_url": iub_url(notice["identifier"]),
        **_iub_value(notice),
    }


def _tender_search_text(tender):
    return search_text(
        " ".join(
            filter(
                None,
                [
                    tender["title"],
                    tender["reference"],
                    tender["buyer_name"],
                    tender["buyer_number"],
                ],
            )
        )
    )


def open_tenders(eis, changes, iub, now, cpv_labels=None):
    """Open tenders from EIS (authoritative for its procedures) and IUB-only notices."""
    cpv_labels = cpv_labels or {}
    tenders = [
        _eis_tender(procurement_id, item, changes.get(procurement_id), now)
        for procurement_id, item in eis.items()
    ]
    tenders += [
        _iub_tender(procedure_id, versions, eis, now, cpv_labels)
        for procedure_id, versions in _by_procedure(iub).items()
    ]
    tenders = [tender for tender in tenders if tender is not None]
    for tender in tenders:
        tender["search_text"] = _tender_search_text(tender)
    return sorted(tenders, key=lambda t: (t["deadline_at"], t["id"]))


def iub_offers(iub, eis_opened):
    """BT-760 offers per lot from the newest result notice, for procedures EIS openings lack.

    ``eis_opened`` holds every EIS procurement with openings, dynamic purchasing systems included
    (their lots are not counted, here either). Several IUB procedures can link one EIS procurement;
    the row key is the stored procurement ID and lot, so each lot has one row, from the newest notice.
    """
    latest = {}
    by_procedure = defaultdict(list)
    for notice in iub:
        if notice["form"] == "result":
            by_procedure[notice["procedure_id"]].append(notice)
    live = []
    for procedure_id, versions in by_procedure.items():
        superseded = {v["cloned_from"] for v in versions if v["cloned_from"]}
        linked = next((v["eis_id"] for v in versions if v["eis_id"]), None)
        if linked and linked in eis_opened:
            continue
        live += [(procedure_id, linked, v) for v in versions if v["identifier"] not in superseded]
    for procedure_id, linked, notice in sorted(
        live, key=lambda item: (item[2]["day"] or datetime.min.date(), item[2]["position"])
    ):
        buyer = organisation(notice["buyer_number"])
        for lot in notice["lots"]:
            if lot["offers"] is None:
                continue
            decided = lot["decided_on"] or notice["day"]
            latest[(linked or procedure_id, lot["lot"])] = {
                "procurement_id": linked or procedure_id,
                "lot": lot["lot"],
                "buyer_number": buyer,
                "dps": False,
                "opened_on": decided,
                "year": decided.year if decided else None,
                "offers": lot["offers"],
                "source": "iub",
            }
    return list(latest.values())
