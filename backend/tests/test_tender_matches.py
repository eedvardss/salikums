from atlas.procurement import tender_matches as tm


def counts(n, won=0):
    return {"procurements": n, "won": won, "last_on": None}


def test_the_most_specific_shared_level_wins():
    categories = {"09310": counts(4)}
    classes = {"0931": counts(4), "4533": counts(9)}
    match = tm.best_match(["45331210-1", "09310000-5"], categories, classes)
    assert match["level"] == 5 and match["code"] == "09310"


def test_a_class_match_needs_the_first_four_digits():
    classes = {"4533": counts(2)}
    assert tm.best_match(["45331210-1"], {}, classes)["code"] == "4533"
    assert tm.best_match(["45200000-9"], {}, classes) is None


def test_tender_codes_include_additional_cpv_codes():
    row = {
        "cpv_code": "09100000-0",
        "cpv_additional": [{"code": "71000000-8", "label": "x"}, {"label": "no code"}],
    }
    assert tm.tender_codes(row) == ["09100000-0", "71000000-8"]
