"""Source-derived role enrichment; no person/company-specific exceptions."""

from collections import defaultdict
from decimal import Decimal, InvalidOperation

from sqlalchemy import text

from ..core.domain import clean


def role_dates(record):
    return {
        "effective_from": clean(record.get("date_from")),
        "registered_on": clean(record.get("registered_on")),
    }


def positive_decimal(value):
    try:
        value = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return value if value.is_finite() and value > 0 else None


def ownership_percentages(records):
    """SIA nominal-capital percentages only when holdings reconcile to capital.

    Include all owners (not only the person being viewed). Missing quantities,
    joint ownership, mixed currencies, duplicate IDs, or capital inconsistencies
    produce no percentage. Stock classes/voting rights require a separate model.
    """
    members = records.get("members", [])
    if not members or records.get("members_joint_owners") or records.get("stockholders"):
        return {}
    amounts = {}
    currencies = set()
    for row in members:
        key = clean(str(row.get("id"))) if row.get("id") is not None else None
        shares = positive_decimal(row.get("number_of_shares"))
        nominal = positive_decimal(row.get("share_nominal_value"))
        currency = clean(row.get("share_currency"))
        if not key or key in amounts or shares is None or nominal is None or not currency:
            return {}
        if row.get("entity_type") not in ("NATURAL_PERSON", "LEGAL_ENTITY"):
            return {}
        amounts[key] = shares * nominal
        currencies.add(currency)
    if len(currencies) != 1:
        return {}
    total = sum(amounts.values())
    capital = [
        r
        for r in records.get("equity_capitals", [])
        if r.get("equity_capital_type") in ("PAID_UP_EQUITY", "SUBSCRIBED_EQUITY")
    ]
    if not capital or any(
        r.get("currency") not in currencies or positive_decimal(r.get("amount")) != total
        for r in capital
    ):
        return {}
    return {
        key: float((amount * 100 / total).quantize(Decimal("0.0001")))
        for key, amount in amounts.items()
    }


# All member rows are needed to validate the ownership denominator, never just the
# queried person's holdings. The request's company page bounds this read.
_ENRICHMENT_TABLES = [
    "members",
    "members_joint_owners",
    "stockholders",
    "equity_capitals",
    "register_name_history",
    "reorganizations",
]


def _former_names(rows):
    """Distinct (date the name ended, name) pairs, most recent first."""
    return sorted(
        {(clean(r.get("date_to")) or "", clean(r["name"])) for r in rows if clean(r.get("name"))},
        reverse=True,
    )


def _reorganizations(registration_number, rows):
    """Distinct mergers and divisions naming this company on either side, newest first."""
    events = {}
    for row in rows:
        before = clean(row.get("source_entity_regcode"))
        after = clean(row.get("final_entity_regcode"))
        if not before or not after or registration_number not in (before, after):
            continue
        registered_on = clean(row.get("registered"))
        events[(before, after, registered_on, clean(row.get("reorganization_type")))] = {
            "source_company_number": before,
            "target_company_number": after,
            "registered_on": registered_on,
            "type": clean(row.get("reorganization_type_text")),
        }
    return sorted(
        events.values(),
        key=lambda r: (
            r["registered_on"] or "",
            r["source_company_number"],
            r["target_company_number"],
        ),
        reverse=True,
    )


def _enrichment_view(registration_number, records):
    names = _former_names(records["register_name_history"])
    reorganizations = _reorganizations(registration_number, records["reorganizations"])
    return {
        "ownership": ownership_percentages(records),
        "history": {
            "former_names": [{"name": name, "until": until or None} for until, name in names[:10]],
            "former_name_count": len(names),
            "reorganizations": reorganizations[:10],
            "reorganization_count": len(reorganizations),
        },
    }


def company_enrichment(conn, company_numbers):
    """{company number: ownership percentages by member and name/reorganisation history}."""
    if not company_numbers:
        return {}
    rows = conn.execute(
        text("""SELECT company_number,table_name,data FROM source_records
        WHERE company_number=ANY(:companies) AND table_name=ANY(:tables)
        ORDER BY company_number,table_name,source_id"""),
        {"companies": company_numbers, "tables": _ENRICHMENT_TABLES},
    ).mappings()
    records = defaultdict(lambda: defaultdict(list))
    for row in rows:
        records[row["company_number"]][row["table_name"]].append(row["data"])
    return {number: _enrichment_view(number, records[number]) for number in company_numbers}
