"""Parse IUB eForms result notices into contract awards (winners per lot).

Pure functions only; ``atlas.procurement.import_awards`` downloads and publishes.
The source is the same CC0-1.0 IUB notice feed as the open tenders
(``open.iub.gov.lv/data/notice``). Only result notices (award and concluded
contract notices) are read. For every lot and winner the newest non-superseded
version is kept, so a correction replaces the original and an award notice and a
later concluded-contract notice of the same contract count once. A separate notice
whose contract differs in reference, conclusion date and value is another contract
of that winner and is kept beside the first.

Only winners with a Latvian or foreign legal-entity number are kept: natural
persons, winner names, addresses and contact points are dropped on read.
"""

import hashlib
import re
from collections import defaultdict
from datetime import datetime

from . import notices

# Every IUB field the awards read. Winner names, addresses and contact points are not cached.
AWARD_FIELDS = {
    "identifier": None, "procurementProcedureIdentifier": None, "clonedFrom": {"identifier": None},
    "formType": None, "noticeType": None, "name": None, "cpvType": None, "procedureLegalBasis": None,
    "organizationData": {"identifier": None, "name": None, "personType": None},
    "procurementProject": {"procurementIdentifier": None, "mainNatureType": None},
    "tenderingProcess": {"documentsURL": None}, "tenderingTerms": {"submissionURL": None},
    "lots": {
        "sequenceNumber": None, "result": {"decisionDate": None, "winnerSelectionStatus": None},
        "contracts": {
            "identifier": None, "conclusionDate": None, "url": None, "durationEndDate": None,
            "frameworkAgreement": None, "frameworkMaximumValue": None,
            "winners": {"tenderValue": None,
                        "winnerBusinessParties": {"companyId": None, "countryCode": None, "isNaturalPerson": None}},
        },
    },
}  # fmt: skip


def award_projection(notice):
    """The allowlisted part of a result notice, or None for any other form."""
    return notices.pick_fields(notice, AWARD_FIELDS) if notice.get("formType") == "result" else None


def _winner_number(party):
    """A Latvian legal-entity number, or None: natural persons and foreign winners are never kept."""
    if party.get("isNaturalPerson") is not False or party.get("countryCode") != "LVA":
        return None
    return notices.organisation(str(party.get("companyId") or ""))


def _money(value):
    return notices.amount(str(value)) if value is not None else None


def _another_contract(row, reference, concluded, value):
    """True when ``row`` (from an earlier notice) is a different contract than the one now read.

    Only when reference, conclusion date and value are all published on both sides and all
    differ (a reference that ends with the other, e.g. "SIA PR 2024/6" and "PR 2024/6", is the
    same one); anything less is treated as a new version of the same contract.
    """
    pairs = ((row["concluded_on"], concluded), (row["amount"], value))
    old_ref, new_ref = (
        re.sub(r"[\W_]+", "", (r or "").casefold()) for r in (row["contract_reference"], reference)
    )
    return (
        bool(old_ref and new_ref)
        and not old_ref.endswith(new_ref)
        and not new_ref.endswith(old_ref)
        and all(old is not None and new is not None and old != new for old, new in pairs)
    )


SUBJECT_TYPES = {"supplies": "Piegāde", "services": "Pakalpojums", "works": "Būvdarbi"}


def _result_notices(raw):
    """Result notices with valid identifiers, grouped by procedure as (position, notice)."""
    by_procedure = defaultdict(list)
    for position, notice in enumerate(raw):
        identifier, procedure = (
            notice.get("identifier"),
            notice.get("procurementProcedureIdentifier"),
        )
        if (
            notice.get("formType") == "result"
            and notices.UUID.fullmatch(identifier or "")
            and notices.UUID.fullmatch(procedure or "")
        ):
            by_procedure[procedure].append((position, notice))
    return by_procedure


def _live_in_order(versions):
    """Notices not superseded by a clone, oldest published first."""
    superseded = {(n.get("clonedFrom") or {}).get("identifier") for _, n in versions}
    live = [(p, n) for p, n in versions if n["identifier"] not in superseded]
    return [
        n for _, n in sorted(live, key=lambda v: (v[1].get("_day") or datetime.min.date(), v[0]))
    ]


def _notice_buyer(notice):
    """The buyer's legal-entity number, or None for a natural person, an unknown buyer or an unnamed notice."""
    organization = notice.get("organizationData") or {}
    buyer = notices.organisation(str(organization.get("identifier") or ""))
    if organization.get("personType") not in (None, "legal") or not buyer or not notice.get("name"):
        return None
    return buyer


def _notice_fields(procedure, ids, notice, buyer):
    """What every award row of one notice shares."""
    organization = notice.get("organizationData") or {}
    project = notice.get("procurementProject") or {}
    cpv = notice.get("cpvType")
    return {
        "procedure": procedure,
        "notice_ids": ids,
        "linked": notices.iub_eis_id(notice),
        "notice_type": notice.get("noticeType"),
        "title": notices.text(notice.get("name")),
        "reference": notices.text(project.get("procurementIdentifier")),
        "buyer_number": buyer,
        "buyer_name": notices.text(organization.get("name")),
        "cpv_code": cpv if isinstance(cpv, str) and re.fullmatch(r"[0-9]{8}-[0-9]", cpv) else None,
        "legal_framework": notices.IUB_LEGAL_BASIS.get(notice.get("procedureLegalBasis")),
        "subject_type": SUBJECT_TYPES.get(project.get("mainNatureType")),
    }


def _lot_decided(lot):
    result = lot.get("result")
    return (
        notices.day((result or {}).get("decisionDate"), "%d/%m/%Y")
        if isinstance(result, dict)
        else None
    )


def _winner_numbers(winner):
    """(Latvian legal-entity numbers of the winning parties, number of listed parties)."""
    parties = notices.dict_entries(winner.get("winnerBusinessParties"))
    numbers = {_winner_number(p) for p in parties}
    numbers.discard(None)
    return numbers, len(parties)


def _free_key(rows, taken, ordinal, prefix, notice_id, contract):
    """Row key for a winner's next contract in a lot.

    The n-th contract of a winner in a lot keeps its key across versions; an earlier
    notice's different contract keeps its row, so this one takes the next ordinal."""
    number = prefix[-1]
    ordinal[number] += 1
    key = (*prefix, str(ordinal[number]))
    while key in taken or (
        key in rows
        and rows[key]["notice_id"] != notice_id
        and _another_contract(
            rows[key], contract["reference"], contract["concluded"], contract["value"]
        )
    ):
        ordinal[number] += 1
        key = (*prefix, str(ordinal[number]))
    return key


def _award_row(key, notice, shared, contract, number, lot_no, decided):
    raw = contract["raw"]
    value = contract["value"]
    maximum = _money(raw.get("frameworkMaximumValue"))
    eis_id = contract["url"] or shared["linked"]
    return {
        "id": hashlib.sha1("|".join(key).encode()).hexdigest()[:20],
        "procedure_id": shared["procedure"],
        "notice_id": notice["identifier"],
        "notice_ids": shared["notice_ids"],
        "eis_procurement_id": eis_id,
        "notice_type": shared["notice_type"],
        "title": shared["title"],
        "reference": shared["reference"],
        "buyer_number": shared["buyer_number"],
        "buyer_name": shared["buyer_name"],
        "supplier_number": number,
        "lot": lot_no,
        "contract_reference": contract["reference"],
        "amount": value if value is not None else maximum,
        "amount_kind": "tender"
        if value is not None
        else ("framework_maximum" if maximum is not None else None),
        "currency": "EUR",
        "framework": (raw.get("frameworkAgreement") or "none") != "none",
        "decided_on": decided,
        "concluded_on": contract["concluded"],
        "published_on": notice.get("_day"),
        "ends_on": notices.day(raw.get("durationEndDate"), "%d/%m/%Y"),
        "cpv_code": shared["cpv_code"],
        "legal_framework": shared["legal_framework"],
        "subject_type": shared["subject_type"],
        "iub_url": notices.iub_url(notice["identifier"]),
        "eis_url": notices.eis_url(eis_id) if eis_id else None,
    }


def _add_lot(rows, discarded, notice, shared, lot):
    """Write one row per winning legal entity of each contract in a lot."""
    lot_no = notices.lot_key(str(lot.get("sequenceNumber") or ""))
    ordinal = defaultdict(int)
    taken = set()  # Keys already written by this notice and lot.
    decided = _lot_decided(lot)
    for raw_contract in notices.dict_entries(lot.get("contracts")):
        contract = {
            "raw": raw_contract,
            "url": notices.eis_id(raw_contract.get("url")),
            "reference": notices.text(raw_contract.get("identifier")),
            "concluded": notices.day(raw_contract.get("conclusionDate"), "%d/%m/%Y"),
        }
        for winner in notices.dict_entries(raw_contract.get("winners")):
            numbers, parties = _winner_numbers(winner)
            if not numbers:
                discarded["winner"] += max(parties, 1)
                continue
            contract["value"] = _money(winner.get("tenderValue"))
            # A joint tender lists several parties: each is shown with the whole value.
            for number in sorted(numbers):
                key = _free_key(
                    rows,
                    taken,
                    ordinal,
                    (shared["procedure"], lot_no, number),
                    notice["identifier"],
                    contract,
                )
                taken.add(key)
                rows[key] = _award_row(key, notice, shared, contract, number, lot_no, decided)


def _award_year(row):
    day = row["concluded_on"] or row["decided_on"] or row["published_on"]
    return day.year if day else None


def awards(raw):
    """Award rows from projected result notices (each carrying ``_day``).

    Returns (rows, discarded) where ``discarded`` counts winners left out and why.
    """
    rows, discarded = {}, defaultdict(int)
    for procedure, versions in _result_notices(raw).items():
        ids = sorted({n["identifier"] for _, n in versions})
        for notice in _live_in_order(versions):
            buyer = _notice_buyer(notice)
            if not buyer:
                discarded["buyer"] += 1
                continue
            shared = _notice_fields(procedure, ids, notice, buyer)
            for lot in notices.dict_entries(notice.get("lots")):
                _add_lot(rows, discarded, notice, shared, lot)
    for row in rows.values():
        row["year"] = _award_year(row)
    return sorted(
        rows.values(), key=lambda r: (r["published_on"] or datetime.min.date(), r["id"])
    ), dict(discarded)
