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


def company_enrichment(conn, company_numbers):
    if not company_numbers:
        return {}
    records = defaultdict(lambda: defaultdict(list))
    # All member rows are needed to validate the denominator, never just the
    # queried person's holdings. The request's company page bounds this read.
    tables = [
        "members",
        "members_joint_owners",
        "stockholders",
        "equity_capitals",
        "register_name_history",
        "reorganizations",
    ]
    rows = conn.execute(
        text("""SELECT company_number,table_name,data FROM source_records
        WHERE company_number=ANY(:companies) AND table_name=ANY(:tables)
        ORDER BY company_number,table_name,source_id"""),
        {"companies": company_numbers, "tables": tables},
    ).mappings()
    for row in rows:
        records[row["company_number"]][row["table_name"]].append(row["data"])
    output = {}
    for reg in company_numbers:
        data = records[reg]
        names = sorted(
            {
                (clean(r.get("date_to")) or "", clean(r.get("name")) or "")
                for r in data["register_name_history"]
                if clean(r.get("name"))
            },
            reverse=True,
        )
        events = {}
        for row in data["reorganizations"]:
            before, after = (
                clean(row.get("source_entity_regcode")),
                clean(row.get("final_entity_regcode")),
            )
            if reg not in (before, after) or not before or not after:
                continue
            key = (
                before,
                after,
                clean(row.get("registered")),
                clean(row.get("reorganization_type")),
            )
            events[key] = {
                "source_company_number": before,
                "target_company_number": after,
                "registered_on": clean(row.get("registered")),
                "type": clean(row.get("reorganization_type_text")),
            }
        events = sorted(
            events.values(),
            key=lambda r: (
                r["registered_on"] or "",
                r["source_company_number"],
                r["target_company_number"],
            ),
            reverse=True,
        )
        output[reg] = {
            "ownership": ownership_percentages(data),
            "history": {
                "former_names": [{"name": n, "until": d or None} for d, n in names[:10]],
                "former_name_count": len(names),
                "reorganizations": events[:10],
                "reorganization_count": len(events),
            },
        }
    return output
