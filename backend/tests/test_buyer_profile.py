from datetime import date

from atlas import buyer_profile as bp


def test_years_sum_eur_only_and_count_other_currencies_apart():
    rows = [
        {"signed": date(2025, 3, 1), "amount": 100, "currency": "EUR"},
        {"signed": date(2025, 5, 1), "amount": 50, "currency": ""},
        {"signed": date(2025, 6, 1), "amount": 999, "currency": "USD"},
        {"signed": date(2019, 6, 1), "amount": 5, "currency": "EUR"},
    ]
    assert bp._years(rows, 2021) == [{"year": 2025, "contracts": 3, "amount": 150.0, "other_currency": 1}]
