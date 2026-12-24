from atlas.persons.enrichment import ownership_percentages, role_dates


def holding(id, shares, nominal=1, currency="EUR", entity="NATURAL_PERSON"):
    return {
        "id": id,
        "number_of_shares": shares,
        "share_nominal_value": nominal,
        "share_currency": currency,
        "entity_type": entity,
    }


def dataset(*holdings, capital=100):
    return {
        "members": list(holdings),
        "equity_capitals": [
            {"equity_capital_type": "PAID_UP_EQUITY", "amount": capital, "currency": "EUR"}
        ],
    }


def test_percentage_uses_all_owners_and_nominal_capital_not_name_or_share_count():
    rows = dataset(holding("one", 30, 2), holding("two", 40, entity="LEGAL_ENTITY"))
    assert ownership_percentages(rows) == {"one": 60.0, "two": 40.0}
    assert ownership_percentages(dataset(holding("single", 100))) == {"single": 100.0}


def test_uncertain_denominators_never_produce_a_percentage():
    for rows in [
        dataset(holding("one", 70)),
        dataset(holding("one", None)),
        dataset(holding("one", float("nan"))),
        dataset(holding("one", 100, 0)),
        dataset(holding("one", 50), holding("one", 50)),
        dataset(holding("one", 50), holding("two", 50, currency="LVL")),
        dataset(holding("one", 100, entity="JOINT_OWNERSHIP")),
        {"members": [holding("one", 100)]},
    ]:
        assert ownership_percentages(rows) == {}
    for key in ("stockholders", "members_joint_owners"):
        rows = dataset(holding("one", 100))
        rows[key] = [{"id": "joint"}]
        assert ownership_percentages(rows) == {}
    rows = dataset(holding("one", 100))
    rows["equity_capitals"].append(
        {"equity_capital_type": "SUBSCRIBED_EQUITY", "amount": 200, "currency": "EUR"}
    )
    assert ownership_percentages(rows) == {}


def test_role_dates_keep_effective_and_registration_dates_distinct():
    assert role_dates({"date_from": "2018-04-01", "registered_on": "2018-04-05"}) == {
        "effective_from": "2018-04-01",
        "registered_on": "2018-04-05",
    }
    assert role_dates({"registered_on": "2018-04-05"}) == {
        "effective_from": None,
        "registered_on": "2018-04-05",
    }
