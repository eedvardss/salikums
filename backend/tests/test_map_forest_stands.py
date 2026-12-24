import json
import sqlite3
from datetime import date

import pytest
from fastapi import HTTPException

from atlas.maps.realestate import forest_stands as forest
from atlas.maps.realestate.import_forest_stands import SCHEMA

TODAY = date(2026, 10, 9)


def row(objectid, trees, *, stand="1", area=2.0, category="10", year=2016, restriction=None):
    return (
        objectid,
        "3",
        stand,
        area,
        area,
        category,
        "1",
        year,
        restriction,
        0,
        json.dumps(trees),
    )


def test_form_factor_uses_height_table_and_birch_for_other_species():
    assert forest.form_factor("1", 11) == 0.5583
    assert forest.form_factor("1", 40) == 0.4449  # clamped to the 29 m+ row
    assert forest.form_factor("3", 20) == 0.5100
    assert forest.form_factor("8", 20) == forest.form_factor("4", 20) == 0.4543
    assert forest.form_factor("1", 5) == 0.5583  # below the table: first row


def test_volume_is_basal_area_times_height_times_form_factor():
    pine = ["1", 80, 20, 24, 25, 0]
    assert forest.stand_volume([pine]) == pytest.approx(25 * 20 * 0.4748)
    assert forest.stand_volume([["1", 80, 0, 24, 25, 0]]) == 0


@pytest.mark.parametrize(
    ("code", "age", "status", "limits"),
    [
        ("1", 100, "not", (101, 121)),
        ("1", 101, "depends", (101, 121)),
        ("1", 121, "reached", (101, 121)),
        ("3", 81, "reached", (81, 81)),
        ("3", 80, "not", (81, 81)),
        ("4", 55, "depends", (51, 71)),
        ("4", 71, "reached", (51, 71)),
        ("8", 41, "reached", (41, 41)),
        ("10", 102, "depends", (101, 121)),
    ],
)
def test_felling_age_follows_the_forest_law_table(code, age, status, limits):
    assert forest.felling(code, age) == (status, limits)


def test_species_outside_the_law_table_has_no_felling_verdict():
    assert forest.felling("9", 90) == (None, None)  # grey alder is not listed
    assert forest.felling("1", 0) == (None, None)


def test_stand_age_is_projected_from_inventory_year_and_flagged():
    trees = [["3", 70, 22, 24, 30, 0], ["4", 70, 22, 22, 6, 0]]
    stand = forest.describe(row("1", trees, year=2016), TODAY)
    assert stand["isStand"] and stand["mainSpecies"] == "Egle"
    assert stand["ageNow"] == 80  # 70 in 2016, projected to 2026
    assert stand["fellingStatus"] == "not"
    assert stand["species"][0]["share"] == pytest.approx(30 / 36)
    old = forest.describe(row("2", [["3", 75, 22, 24, 30, 0]], year=2016), TODAY)
    assert old["ageNow"] == 85 and old["fellingStatus"] == "reached"
    assert old["m3Total"] == pytest.approx(old["m3PerHa"] * 2.0)


def test_non_stand_land_has_no_volume_or_felling():
    cutover = forest.describe(row("3", [], category="14", area=1.5), TODAY)
    assert cutover["isStand"] is False
    assert cutover["category"] == "Izcirtums"
    assert "m3PerHa" not in cutover


def test_parcel_summary_totals_shares_and_age_classes(tmp_path, monkeypatch):
    path = tmp_path / "stands.sqlite"
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    rows = [
        row("10", [["1", 95, 22, 28, 28, 0]], stand="1", area=3.0),
        row("11", [["4", 30, 15, 14, 18, 0]], stand="2", area=1.0),
        row("12", [], category="14", stand="3", area=0.5),
    ]
    db.executemany(
        "INSERT INTO stands(objectid,block,stand,area_ha,forest_ha,category,origin,inventory_year,restriction,"
        "plantation,trees,parcel) VALUES(?,?,?,?,?,?,?,?,?,?,?,'70900060069')",
        rows,
    )
    db.execute(
        "INSERT INTO metadata VALUES('meta',?)", (json.dumps({"sourceUpdated": "2026-07-08"}),)
    )
    db.commit()
    db.close()
    monkeypatch.setattr(forest, "PATH", path)
    result = forest.parcel_forest("70900060069", TODAY)
    summary = result["summary"]
    assert result["covered"] and result["recordCount"] == 3
    assert summary["standCount"] == 2 and summary["forestHa"] == 4.0
    assert summary["otherLand"] == [{"name": "Izcirtums", "ha": 0.5}]
    assert sum(s["share"] for s in summary["species"]) == pytest.approx(1)
    assert summary["species"][0]["name"] == "Priede"
    classes = {c["label"]: c["ha"] for c in summary["ageClasses"]}
    assert classes["virs 100"] == 3.0 and classes["21–40"] == 1.0
    # Pine 95 + 10 years = 105: past the best-site limit (101), short of the poorest (121).
    assert summary["readyHa"] == 0 and summary["dependsHa"] == 3.0
    assert "_volume" not in json.dumps(result)
    assert forest.parcel_forest("70900060070", TODAY)["covered"] is False


def test_endpoint_rejects_invalid_reference():
    with pytest.raises(HTTPException) as error:
        forest.get_parcel_forest("123")
    assert error.value.status_code == 400
