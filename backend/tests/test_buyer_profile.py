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
    assert bp._years(rows, 2021) == [{"year": 2025, "contracts": 3, "amount": 150.0, "other_currency": 1}]


def _row(contract, supplier, amount, currency="EUR", signed=date(2025, 3, 1)):
    return {"contract": contract, "supplier": supplier, "amount": amount, "currency": currency, "signed": signed}


def test_a_contract_counts_once_and_a_shared_contract_is_credited_to_no_single_supplier():
    # One row per contract and supplier, each at that supplier's current document value.
    rows = [
        _row("A", "40000000001", 1400000), _row("A", "40000000002", 1400000),  # framework, two suppliers
        _row("F", "40000000001", 0), _row("F", "40000000003", 450000),  # one supplier's part ended
        _row("B", "40000000001", 50),
    ]
    contracts = {c["contract"]: c for c in bp._contracts(rows)}
    assert (contracts["A"]["amount"], contracts["F"]["amount"], contracts["B"]["amount"]) == (1400000, 450000, 50)
    assert contracts["A"]["suppliers"] == {"40000000001", "40000000002"}
    totals, counts, shared = bp._split(contracts.values())
    assert totals == {"40000000001": 50} and counts == {"40000000001": 1}
    assert shared == {"contracts": 2, "amount": 1850000, "suppliers": 3}
    assert bp._years(bp._contracts(rows), 2021) == [{"year": 2025, "contracts": 3, "amount": 1850050.0, "other_currency": 0}]


def test_suppliers_with_different_currencies_never_merge_into_one_eur_amount():
    (contract,) = bp._contracts([_row("A", "40000000001", 100), _row("A", "40000000002", 900, "USD")])
    assert contract["currency"] is None and contract["mixed_currency"]
    assert bp._years([contract], 2021)[0]["other_currency"] == 1


@pytest.mark.skipif(os.getenv("ATLAS_INTEGRATION") != "1", reason="requires local imported EIS snapshot")
def test_live_framework_of_many_suppliers_is_shared_and_its_latest_value_is_deterministic():
    from sqlalchemy import text

    from atlas.core.db import engine

    with engine().connect() as conn:
        rows = list(conn.execute(text(bp._CONTRACTS), {"reg": "40003900033"}).mappings())
    contracts = {c["contract"]: c for c in bp._contracts(rows)}
    # 5896366: 15 suppliers. On 16.05.2025 amendment 6946437 (450 000) and the newer 6946657 (0) were
    # signed and published together; the newer document wins for every supplier, whatever the row order.
    assert contracts["5896366"]["amount"] == 0 and len(contracts["5896366"]["suppliers"]) == 15
    # 8167489: the contract and its amendment share a signing day; the amendment (newer document) wins.
    assert contracts["8167489"]["amount"] == 1400000 and len(contracts["8167489"]["suppliers"]) == 9
    profile = bp._profile("40003900033", date(2026, 12, 1))
    shared = profile["shared_contracts"]
    assert shared["contracts"] > 0 and shared["suppliers"] > 1
    named = sum(s["amount"] for s in profile["suppliers"])
    assert named + profile["unnamed_suppliers"]["amount"] + shared["amount"] <= profile["recent_amount"] + 0.01
