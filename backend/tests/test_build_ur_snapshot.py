import json
import sqlite3

import pytest

from atlas.companies import build_ur_snapshot as snapshot


def write(path, text):
    path.write_text(text, encoding="utf-8-sig")
    return path


def test_identifiers_stay_text_and_numbers_become_numeric(tmp_path):
    csv = write(
        tmp_path / "register.csv",
        "regcode;name;addressid;atvk;employees;sepa\n"
        '40003900001;"SIA ""A; B""";123;0010000;12;\n'
        "010900292;1000;124;0020000;;LV01\n"
        "broken;row\n",
    )
    db = sqlite3.connect(":memory:")
    assert snapshot.load_csv(db, csv) == (2, 1)
    types = {row[1]: row[2] for row in db.execute('PRAGMA table_info("register")')}
    assert types == {
        "regcode": "TEXT", "name": "TEXT", "addressid": "TEXT",
        "atvk": "TEXT", "employees": "NUMERIC", "sepa": "TEXT",
    }  # fmt: skip
    rows = db.execute("SELECT * FROM register ORDER BY rowid").fetchall()
    assert rows == [
        ("40003900001", 'SIA "A; B"', "123", "0010000", 12, None),
        ("010900292", "1000", "124", "0020000", None, "LV01"),
    ]


def test_comma_files_and_leading_zero_values(tmp_path):
    csv = write(
        tmp_path / "reitings_uznemumi.csv",
        '"Registracijas_kods","Kods","Summa"\n"40001","020304","1.50"\n',
    )
    db = sqlite3.connect(":memory:")
    snapshot.load_csv(db, csv)
    assert db.execute("SELECT * FROM reitings_uznemumi").fetchone() == ("40001", "020304", 1.5)


def test_code_columns_stay_text_even_when_every_value_is_a_plain_number(tmp_path):
    csv = write(tmp_path / "register.csv", "regcode;index;addressid;region;city;uri;Pamatdarbibas_NACE_kods;employees\n"
                "40003900001;1019;103045133;100015821;0;;6201;12\n")  # fmt: skip
    db = sqlite3.connect(":memory:")
    snapshot.load_csv(db, csv)
    types = {row[1]: row[2] for row in db.execute('PRAGMA table_info("register")')}
    assert {name for name, kind in types.items() if kind == "NUMERIC"} == {"employees"}
    assert db.execute("SELECT addressid, Pamatdarbibas_NACE_kods FROM register").fetchone() == (
        "103045133",
        "6201",
    )


def report_db(series):
    db = sqlite3.connect(":memory:")
    db.execute(
        "CREATE TABLE financial_statements (id, legal_entity_registration_number, year, source_type, rounded_to_nearest)"
    )
    db.execute("CREATE TABLE income_statements (statement_id, net_turnover)")
    for i, (company, year, kind, flag, turnover) in enumerate(series):
        db.execute(
            "INSERT INTO financial_statements VALUES (?,?,?,?,?)",
            (str(i), company, year, kind, flag),
        )
        db.execute("INSERT INTO income_statements VALUES (?,?)", (str(i), turnover))
    return db


def test_unit_flag_switched_between_two_agreeing_neighbours():
    db = report_db([
        ("1", 2017, "UGP", "ONES", 8_400_000),
        ("1", 2018, "UGP", "THOUSANDS", 8_800_000),
        ("1", 2019, "UGP", "ONES", 9_500_000),
    ])  # fmt: skip
    assert snapshot.fix_unit_flags(db) == [("1", "THOUSANDS", "ONES")]
    assert db.execute(
        "SELECT rounded_to_nearest FROM financial_statements WHERE id='1'"
    ).fetchone() == ("ONES",)


def test_unit_flag_at_series_end_needs_a_second_report_type():
    witnessed = report_db([
        ("1", 2024, "UGP", "THOUSANDS", 91_000),
        ("1", 2025, "UGP", "ONES", 70_700),
        ("1", 2025, "UKGP", "THOUSANDS", 70_700),
    ])  # fmt: skip
    assert snapshot.fix_unit_flags(witnessed) == [("1", "ONES", "THOUSANDS")]
    # A small first year before fast growth is real, not a wrong unit.
    startup = report_db([
        ("2", 2013, "", "ONES", 5_125),
        ("2", 2014, "", "ONES", 1_350_000),
        ("2", 2015, "", "THOUSANDS", 4_956),
    ])  # fmt: skip
    assert snapshot.fix_unit_flags(startup) == []


def test_unit_flag_never_judges_a_report_by_a_neighbour_that_is_itself_suspect():
    # About 100,000 EUR every year; 2019 and 2021 carry a wrong THOUSANDS flag. Judged against
    # the published flags, the correct 2020 report sits 1000x off both neighbours too.
    alternating = report_db([
        ("1", 2018, "UGP", "ONES", 100_000),
        ("1", 2019, "UGP", "THOUSANDS", 100_000),
        ("1", 2020, "UGP", "ONES", 100_000),
        ("1", 2021, "UGP", "THOUSANDS", 100_000),
        ("1", 2022, "UGP", "ONES", 100_000),
    ])  # fmt: skip
    assert snapshot.fix_unit_flags(alternating) == []
    # Two-year series whose witnesses are suspects themselves: nothing is swapped.
    swapped = report_db([
        ("1", 2018, "UGP", "THOUSANDS", 100),
        ("1", 2019, "UGP", "ONES", 100),
        ("1", 2018, "UKGP", "ONES", 100),
        ("1", 2019, "UKGP", "THOUSANDS", 100),
    ])  # fmt: skip
    assert snapshot.fix_unit_flags(swapped) == []


def test_unit_flag_ignores_companies_using_one_unit():
    db = report_db([("1", 2017, "UGP", "ONES", 8_400_000), ("1", 2018, "UGP", "ONES", 8_800)])
    assert snapshot.fix_unit_flags(db) == []


def test_previous_quarters_are_kept_ahead_of_the_new_one(tmp_path):
    previous = tmp_path / "previous.db"
    with sqlite3.connect(previous) as old:
        old.execute(
            f"CREATE TABLE {snapshot.QUARTERLY_TAX} (Registracijas_kods, {snapshot.QUARTER}, Summa)"
        )
        old.executemany(
            f"INSERT INTO {snapshot.QUARTERLY_TAX} VALUES (?,?,?)",
            [("1", "2026. gada 1. ceturksnis", "0.10"), ("1", "2026. gada 2. ceturksnis", "0.20")],
        )
    csv = write(
        tmp_path / f"{snapshot.QUARTERLY_TAX}.csv",
        f'"Registracijas_kods","{snapshot.QUARTER}","Summa"\n"1","2026. gada 2. ceturksnis","0.30"\n',
    )
    db = sqlite3.connect(":memory:")
    snapshot.load_csv(db, csv)
    assert snapshot.keep_quarter_history(db, previous) == 1
    assert db.execute(f"SELECT * FROM {snapshot.QUARTERLY_TAX} ORDER BY rowid").fetchall() == [
        ("1", "2026. gada 1. ceturksnis", "0.10"),
        ("1", "2026. gada 2. ceturksnis", "0.30"),
    ]


@pytest.mark.parametrize("label", ["", "2026Q1"])
def test_quarter_history_refuses_blank_or_reworded_quarters(tmp_path, label):
    # A blank label made "NOT IN (... NULL)" drop all history; a reworded one kept a quarter twice.
    previous = tmp_path / "previous.db"
    with sqlite3.connect(previous) as old:
        old.execute(
            f"CREATE TABLE {snapshot.QUARTERLY_TAX} (Registracijas_kods, {snapshot.QUARTER}, Summa)"
        )
        old.execute(
            f"INSERT INTO {snapshot.QUARTERLY_TAX} VALUES ('1', '2026. gada 1. ceturksnis', '0.10')"
        )
    csv = write(
        tmp_path / f"{snapshot.QUARTERLY_TAX}.csv",
        f'"Registracijas_kods","{snapshot.QUARTER}","Summa"\n"1","2026. gada 2. ceturksnis","0.30"\n"2","{label}","0.50"\n',
    )
    db = sqlite3.connect(":memory:")
    snapshot.load_csv(db, csv)
    with pytest.raises(ValueError, match="unrecognised quarters"):
        snapshot.keep_quarter_history(db, previous)


def package(name, licence, *files):
    resources = [
        {"url": f"https://data.gov.lv/dati/dataset/{name}/resource/x/download/{f}"} for f in files
    ]
    return {
        "name": name,
        "license_id": licence,
        "license_title": licence,
        "organization": {"title": "P"},
        "resources": resources,
    }


def fake_catalogue(monkeypatch, register_packages, licence="CC0-1.0"):
    eis = package(
        "eis", "CC0-1.0", "eis_e_iepirkumi_rezultati_2025.csv", "eis_e_iepirkumi_atversana_2025.csv"
    )
    funds = package("fondi", licence, *snapshot.EU_FUND_FILES.values())

    def ckan(action, **query):
        if action == "package_show":
            return funds
        return {
            "results": register_packages
            if query["fq"] == "organization:ur"
            else [eis]
            if "vdaa" in query["fq"]
            else []
        }

    monkeypatch.setattr(snapshot, "ckan", ckan)


def test_plan_finds_every_file_in_the_publisher_catalogue(monkeypatch):
    files = [f"{t}.csv" for t in snapshot.REGISTER_TABLES]
    fake_catalogue(monkeypatch, [package("ur-all", "CC0-1.0", *files)])
    plan = snapshot.plan_downloads()
    assert set(plan) == {*files, "eis_e_iepirkumi_rezultati_2025.csv"} | {
        f"es_fondi_{kind}_{period}.csv"
        for kind in snapshot.EU_FUND_FILES
        for period in ("1420", "2127", "af")
    }
    assert plan["register.csv"]["dataset"] == "https://data.gov.lv/dati/dataset/ur-all"
    json.dumps(plan)


def test_plan_refuses_missing_duplicate_or_unlicensed_files(monkeypatch):
    files = [f"{t}.csv" for t in snapshot.REGISTER_TABLES]
    fake_catalogue(monkeypatch, [package("ur-all", "CC0-1.0", *files[1:])])
    with pytest.raises(ValueError, match="register.csv is published 0 times"):
        snapshot.plan_downloads()
    fake_catalogue(
        monkeypatch, [package("a", "CC0-1.0", *files), package("b", "CC0-1.0", "register.csv")]
    )
    with pytest.raises(ValueError, match="published 2 times"):
        snapshot.plan_downloads()
    fake_catalogue(monkeypatch, [package("ur-all", "other-closed", *files)])
    with pytest.raises(ValueError, match="not on the reuse list"):
        snapshot.plan_downloads()


def test_plan_refuses_an_eis_file_published_twice(monkeypatch):
    files = [f"{t}.csv" for t in snapshot.REGISTER_TABLES]
    fake_catalogue(monkeypatch, [package("ur-all", "CC0-1.0", *files)])
    closed = package("eis-copy", "other-closed", "eis_e_iepirkumi_rezultati_2025.csv")
    search = snapshot.ckan

    def ckan(action, **query):
        result = search(action, **query)
        if action == "package_search" and "vdaa" in query["fq"]:
            return {"results": [*result["results"], closed]}
        return result

    monkeypatch.setattr(snapshot, "ckan", ckan)
    with pytest.raises(
        ValueError, match="eis_e_iepirkumi_rezultati_2025.csv published more than once"
    ):
        snapshot.plan_downloads()
