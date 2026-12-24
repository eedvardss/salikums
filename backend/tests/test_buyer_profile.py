import os
from datetime import date

import pytest

from atlas.procurement import buyer_profile as bp


def test_years_sum_eur_only_and_count_other_currencies_apart():
    rows = [
        {"signed": date(2025, 3, 1), "amount": 100, "currency": "EUR"},
        {"signed": date(2025, 5, 1), "amount": 50, "currency": ""},
        {"signed": date(2025, 6, 1), "amount": 999, "currency": "USD"},
        {"signed": date(2019, 6, 1), "amount": 5, "currency": "EUR"},
    ]
    assert bp._years(rows, 2021) == [
        {"year": 2025, "contracts": 3, "amount": 150.0, "other_currency": 1}
    ]


def _row(contract, supplier, amount, currency="EUR", signed=date(2025, 3, 1)):
    return {
        "contract": contract,
        "supplier": supplier,
        "amount": amount,
        "currency": currency,
        "signed": signed,
    }


def test_a_contract_counts_once_and_a_shared_contract_is_credited_to_no_single_supplier():
    # One row per contract and supplier, each at that supplier's current document value.
    rows = [
        _row("A", "40000000001", 1400000),
        _row("A", "40000000002", 1400000),  # framework, two suppliers
        _row("F", "40000000001", 0),
        _row("F", "40000000003", 450000),  # one supplier's part ended
        _row("B", "40000000001", 50),
    ]
    contracts = {c["contract"]: c for c in bp._contracts(rows)}
    assert (contracts["A"]["amount"], contracts["F"]["amount"], contracts["B"]["amount"]) == (
        1400000,
        450000,
        50,
    )
    assert contracts["A"]["suppliers"] == {"40000000001", "40000000002"}
    totals, counts, shared = bp._split(contracts.values())
    assert totals == {"40000000001": 50} and counts == {"40000000001": 1}
    assert shared == {"contracts": 2, "amount": 1850000, "suppliers": 3}
    assert bp._years(bp._contracts(rows), 2021) == [
        {"year": 2025, "contracts": 3, "amount": 1850050.0, "other_currency": 0}
    ]


def test_suppliers_with_different_currencies_never_merge_into_one_eur_amount():
    (contract,) = bp._contracts(
        [_row("A", "40000000001", 100), _row("A", "40000000002", 900, "USD")]
    )
    assert contract["currency"] is None and contract["mixed_currency"]
    assert bp._years([contract], 2021)[0]["other_currency"] == 1


@pytest.mark.skipif(
    os.getenv("ATLAS_INTEGRATION") != "1", reason="requires local imported EIS snapshot"
)
def test_live_framework_of_many_suppliers_is_shared_and_its_latest_value_is_deterministic():
    """A recent amended framework with many suppliers, picked at run time from the EIS snapshot."""
    import random
    from datetime import datetime

    from sqlalchemy import text

    from atlas.core.db import engine
    from atlas.procurement.documents import source_field as field

    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        picked = (
            conn.execute(
                text("""
            SELECT company_number AS buyer, coalesce(nullif(data->>'Saistita_liguma_ID', ''), data->>'Noslegta_liguma_dok_ID')
                AS contract
            FROM source_records WHERE table_name = 'eis_contracts' AND data->>'role' = 'Pasūtītājs'
              AND data->>'Liguma_dok_veids' IN ('Līgums', 'Līguma grozījumi')
              AND data->>'Liguma_dok_noslegsanas_datums' ~ '20(2[4-9])$'
            GROUP BY 1, 2
            HAVING count(DISTINCT data->>'Uzvaretaja_registracijas_numurs') >= 5
               AND count(DISTINCT data->>'Noslegta_liguma_dok_ID') >= 2
            ORDER BY count(DISTINCT data->>'Uzvaretaja_registracijas_numurs') DESC, 1, 2 LIMIT 1""")
            )
            .mappings()
            .one_or_none()
        )
        if picked is None:
            pytest.skip("no amended multi-supplier framework in the EIS snapshot")
        buyer, framework = picked["buyer"], picked["contract"]
        rows = list(conn.execute(text(bp._CONTRACTS), {"reg": buyer}).mappings())
        documents = (
            conn.execute(
                text(f"""
            SELECT {field("Uzvaretaja_registracijas_numurs")} AS supplier, {field("Noslegta_liguma_dok_ID")} AS document,
                   {field("Liguma_dok_noslegsanas_datums")} AS signed, {field("Liguma_dok_publicesanas_datums")} AS published,
                   replace({field("Aktuala_liguma_summa")}, ',', '.')::numeric AS amount
            FROM source_records r
            WHERE r.company_number = :reg AND r.table_name = 'eis_contracts' AND r.data->>'role' = 'Pasūtītājs'
              AND {field("Liguma_dok_veids")} IN ('Līgums', 'Līguma grozījumi')
              AND {field("Aktuala_liguma_summa")} ~ '^[0-9]+([.,][0-9]+)?$'
              AND coalesce(nullif({field("Saistita_liguma_ID")}, ''), {field("Noslegta_liguma_dok_ID")}) = :contract"""),
                {"reg": buyer, "contract": framework},
            )
            .mappings()
            .all()
        )
    # One row per contract and supplier.
    assert len({(r["contract"], r["supplier"]) for r in rows}) == len(rows)
    contracts = {c["contract"]: c for c in bp._contracts(rows)}
    # Whatever the row order, every contract keeps the same value and suppliers.
    shuffled = rows[:]
    random.Random(7).shuffle(shuffled)
    assert {c["contract"]: (c["amount"], c["suppliers"]) for c in bp._contracts(shuffled)} == {
        k: (c["amount"], c["suppliers"]) for k, c in contracts.items()
    }

    # Independently: each supplier's latest document (signing day, then publication day, then newer
    # document ID, then amount); the framework's value is the largest of those.
    def day(value):
        return datetime.strptime(value, "%d.%m.%Y").date() if value else date.min

    latest = {}
    for doc in documents:
        key = (
            day(doc["signed"]),
            day(doc["published"]),
            len(doc["document"] or ""),
            doc["document"] or "",
            doc["amount"],
        )
        if doc["supplier"] not in latest or key > latest[doc["supplier"]][0]:
            latest[doc["supplier"]] = (key, doc["amount"])
    shared = contracts[framework]
    assert len(shared["suppliers"]) >= 5 and shared["suppliers"] == set(latest)
    assert shared["amount"] == max(amount for _, amount in latest.values())
    profile = bp._profile(buyer, date(2026, 12, 1))
    shared = profile["shared_contracts"]
    assert shared["contracts"] > 0 and shared["suppliers"] > 1
    named = sum(s["amount"] for s in profile["suppliers"])
    assert (
        named + profile["unnamed_suppliers"]["amount"] + shared["amount"]
        <= profile["recent_amount"] + 0.01
    )
