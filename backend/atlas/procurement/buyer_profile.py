"""What a public buyer buys: contracts per year, main suppliers and main CPV classes.

Sources stay separate and are never added together:

* EIS contract documents where the company is the buyer. A contract and its amendments share the
  original contract ID; each contract counts once, in the year it was concluded. EIS repeats a
  multi-supplier contract (a framework) per supplier, each with that supplier's latest document, so a
  contract's value is the largest current value among its suppliers; the latest document is chosen by
  signing date, then publication date, then document ID. Only EUR amounts are summed. A contract with
  one supplier is credited to it; a shared contract is reported apart and credited to no single
  supplier. Suppliers are named only when the UR company copy has their registration number; the rest
  are counted together.
* IUB result notices where the company is the buyer, for CPV classes (EIS documents have no CPV code).

A contract value is the published document amount, not a payment.
"""

import time
from datetime import date

from sqlalchemy import text

from ..core.db import engine
from ..core.domain import public_name_sql
from ..core.publication import require_publication
from .documents import source_field

YEARS = 3
CACHE_SECONDS = 600
_CACHE = {}  # registration number -> (expires, result); the largest buyers take seconds to aggregate
NOTE = (
    "Līgumi: EIS līgumu dokumenti, kuros uzņēmums ir pasūtītājs. Līgums un tā grozījumi ir viens līgums; "
    "summa ir jaunākā dokumenta aktuālā līgumcena, gads — līguma noslēgšanas gads. Saskaitītas tikai EUR "
    "summas. Tā ir publicētā līgumcena, nevis samaksātā summa. Līgums ar vairākiem piegādātājiem "
    "(vispārīgā vienošanās) skaitīts vienreiz un nav pieskaitīts nevienam piegādātājam. Piegādātāji "
    "nosaukti tikai, ja tie ir UR kopijā. Jomas: IUB rezultātu paziņojumu CPV klases (EIS dokumentos CPV "
    "koda nav)."
)

_CONTRACTS = f"""
    WITH docs AS (
        SELECT coalesce(nullif({source_field("Saistita_liguma_ID")}, ''), {source_field("Noslegta_liguma_dok_ID")})
                   AS contract,
               {source_field("Liguma_dok_veids")} AS kind,
               to_date(nullif({source_field("Liguma_dok_noslegsanas_datums")}, ''), 'DD.MM.YYYY') AS signed,
               to_date(nullif({source_field("Liguma_dok_publicesanas_datums")}, ''), 'DD.MM.YYYY') AS published,
               {source_field("Noslegta_liguma_dok_ID")} AS document,
               nullif(replace({source_field("Aktuala_liguma_summa")}, ',', '.'), '')::numeric AS amount,
               {source_field("Aktuala_liguma_summas_valuta")} AS currency,
               {source_field("Uzvaretaja_registracijas_numurs")} AS supplier
        FROM source_records r
        WHERE r.company_number = :reg AND r.table_name = 'eis_contracts' AND r.data->>'role' = 'Pasūtītājs'
          AND {source_field("Liguma_dok_veids")} IN ('Līgums', 'Līguma grozījumi')
          AND {source_field("Aktuala_liguma_summa")} ~ '^[0-9]+([.,][0-9]+)?$'
    ), latest AS (
        -- Each supplier's latest document; equal days fall back to publication, then the newer document ID.
        SELECT DISTINCT ON (contract, supplier) contract, amount, currency, supplier
        FROM docs WHERE contract IS NOT NULL
        ORDER BY contract, supplier, signed DESC NULLS LAST, published DESC NULLS LAST,
                 length(document) DESC NULLS LAST, document DESC NULLS LAST, amount DESC
    ), concluded AS (
        SELECT contract, min(signed) FILTER (WHERE kind = 'Līgums') AS signed FROM docs GROUP BY contract
    )
    SELECT l.contract, l.amount, l.currency, l.supplier, c.signed
    FROM latest l JOIN concluded c USING (contract) WHERE c.signed IS NOT NULL
    ORDER BY l.contract, l.supplier
"""


def _contracts(rows):
    """One entry per contract from its per-supplier rows: suppliers, signing date and current value.

    The value is the largest current value among the suppliers (a framework repeats one ceiling per
    supplier); suppliers in different currencies leave the contract without a summable currency.
    """
    contracts = {}
    for row in rows:
        entry = contracts.setdefault(
            row["contract"],
            {"contract": row["contract"], "signed": row["signed"], "amount": row["amount"],
             "currency": row["currency"], "mixed_currency": False, "suppliers": set()},
        )  # fmt: skip
        entry["suppliers"].add(row["supplier"])
        if (row["currency"] or "EUR") != (entry["currency"] or "EUR"):
            entry["mixed_currency"] = True
        elif row["amount"] > entry["amount"]:
            entry["amount"] = row["amount"]
    for entry in contracts.values():
        if entry["mixed_currency"]:
            entry["currency"] = None
    return list(contracts.values())


def _eur(contract):
    return not contract.get("mixed_currency") and contract["currency"] in (None, "", "EUR")


def _split(contracts):
    """(amount per sole supplier, contracts per sole supplier, shared contracts) of EUR contracts."""
    totals, counts = {}, {}
    shared = {"contracts": 0, "amount": 0, "suppliers": set()}
    for contract in contracts:
        if len(contract["suppliers"]) == 1:
            (supplier,) = contract["suppliers"]
            totals[supplier] = totals.get(supplier, 0) + contract["amount"]
            counts[supplier] = counts.get(supplier, 0) + 1
        else:
            shared["contracts"] += 1
            shared["amount"] += contract["amount"]
            shared["suppliers"] |= contract["suppliers"]
    return totals, counts, {**shared, "suppliers": len(shared["suppliers"])}


def _years(rows, first):
    years = {}
    for row in rows:
        year = row["signed"].year
        if year < first:
            continue
        entry = years.setdefault(
            year, {"year": year, "contracts": 0, "amount": 0.0, "other_currency": 0}
        )
        entry["contracts"] += 1
        if _eur(row):
            entry["amount"] += float(row["amount"])
        else:
            entry["other_currency"] += 1
    return [{**v, "amount": round(v["amount"], 2)} for _, v in sorted(years.items())]


def profile(registration_number, *, today=None):
    require_publication()
    cached = _CACHE.get(registration_number)
    if cached and cached[0] > time.monotonic() and today is None:
        return cached[1]
    result = _profile(registration_number, today or date.today())
    if len(_CACHE) > 256:
        _CACHE.clear()
    _CACHE[registration_number] = (time.monotonic() + CACHE_SECONDS, result)
    return result


def _public_names(conn, numbers):
    if not numbers:
        return {}
    return dict(
        conn.execute(
            text(
                f"SELECT registration_number, {public_name_sql()} FROM companies "
                "WHERE registration_number = ANY(:numbers)"
            ),
            {"numbers": numbers},
        ).all()
    )


def _bought_categories(conn, registration_number, since):
    rows = conn.execute(
        text("""SELECT left(a.cpv_code, 4) AS code, min(l.label) AS label, count(*) AS awards
            FROM procurement_awards a
            LEFT JOIN procurement_cpv_labels l ON left(l.code, 8) = rpad(left(a.cpv_code, 4), 8, '0')
            WHERE a.buyer_number = :reg AND a.year >= :since AND a.cpv_code IS NOT NULL
            GROUP BY 1 ORDER BY 3 DESC, 1 LIMIT 6"""),
        {"reg": registration_number, "since": since},
    ).mappings()
    return [dict(row) for row in rows]


def _supplier_views(recent, names):
    """The recent contracts' totals: the largest named suppliers, and the rest only as sums."""
    totals, counts, shared = _split(recent)
    totals = {number: float(amount) for number, amount in totals.items()}
    named = sorted((n for n in totals if n in names), key=lambda n: -totals[n])
    others = [n for n in totals if n not in names]
    all_amount = sum(totals.values()) + float(shared["amount"])
    return {
        "suppliers": [
            {
                "registration_number": number,
                "name": names[number],
                "contracts": counts[number],
                "amount": round(totals[number], 2),
                "share": round(totals[number] / all_amount, 3) if all_amount else None,
            }
            for number in named[:8]
        ],
        "supplier_count": len(
            set(totals) | {n for r in recent if len(r["suppliers"]) > 1 for n in r["suppliers"]}
        ),
        "unnamed_suppliers": {
            "suppliers": len(others),
            "contracts": sum(counts[n] for n in others),
            "amount": round(sum(totals[n] for n in others), 2),
        },
        # Multi-supplier contracts (frameworks): counted once, credited to no single supplier.
        "shared_contracts": {**shared, "amount": round(float(shared["amount"]), 2)},
        "recent_amount": round(all_amount, 2),
        "recent_contracts": len(recent),
    }


def _profile(registration_number, today):
    since = today.year - YEARS + 1
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout='8s'"))
        rows = _contracts(conn.execute(text(_CONTRACTS), {"reg": registration_number}).mappings())
        if not rows:
            return {"available": False}
        recent = [r for r in rows if r["signed"].year >= since and _eur(r)]
        names = _public_names(conn, [number for number in _split(recent)[0] if number])
        categories = _bought_categories(conn, registration_number, since)
    return {
        "available": True,
        "years": _years(rows, today.year - 5),
        "since": since,
        **_supplier_views(recent, names),
        "categories": categories,
        "note": NOTE,
    }
