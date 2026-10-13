"""BIS construction cases and construction-merchant register: parsing, privacy and API."""

import os
from unittest.mock import patch

import pytest
from fastapi import HTTPException

from atlas import bis_construction as bis
from atlas import construction_activity, map_construction_cases
from atlas import import_bis_construction as importer

REG = "40003900019"


def case(number="BIS-5-3", stage="Būvdarbi", **changes):
    row = {
        "Atbildigas_iestades_nosaukums": "Ādažu novada būvvalde",
        "Buvniecibas_lietas_numurs": number,
        "Buvniecibas_iesnieguma_veids": "Būvniecības iesniegums ēkai",
        "Objekta_nosaukums": "Dzīvojamā  māja",
        "Aktuala_stadija": stage,
        "Buvniecibas_veids": "Jauna būvniecība",
        "Lietas_izveidosanas_datums": "2015-08-17",
    }
    row.update(changes)
    return row


def builder_row(
    reg=REG,
    country="LV",
    status="Aktīvs",
    klass="2. klase",
    given="2018-02-05",
    **changes,
):
    row = {
        "Mitnes_valsts": country,
        "Registracijas_numurs_mitnes_valsti": reg,
        "Registra_numurs": "9999-R",
        "Registrets": "2010-01-04",
        "Aktualais_statuss": status,
        "Aktuala_kvalifikacijas_klase": klass,
        "Aktualas_kvalifikacijas_klases_pieskirsanas_datums": given,
        "Darbibas_sferas": "Ceļu būvdarbi;Tiltu būvdarbi; ",
        "Kontaktu_talrunis": "20000000",
        "Kontaktu_e_pasta_adrese": "x@example.lv",
    }
    row.update(changes)
    return row


def activity_row(
    year,
    submitted,
    *,
    works="1000",
    own="400",
    revenue="1100",
    staff="12",
    reg=REG,
    country="LV",
):
    return {
        "Mitnes_valsts": country,
        "Registracijas_numurs_mitnes_valsti": reg,
        "Kalendarais_gads_par_kuru_sniegti_dati": year,
        "Datu_iesniegsanas_datums": submitted,
        "Kopejais_sniegto_buvdarbu_apjoms_latvija_eur": works,
        "Kopejais_sniegto_buvdarbu_apjoms_arpus_latvijas_eur": "0" if works else "",
        "Pasu_spekiem_sniegto_buvdarbu_apjoms_latvija_eur": own,
        "Pasu_spekiem_sniegto_buvdarbu_apjoms_arpus_latvijas_eur": "0" if own else "",
        "Kopejie_ienemumi_par_sniegtajiem_buvniecibas_pakalpojumiem_eur": revenue,
        "Kopa_buvnieciba_nodarbinato_skaits": staff,
    }


def test_cases_accept_every_published_number_format_and_normalise_text():
    rows = [
        case("BIS-5-3"),
        case("BIS-BL-20091-1142"),
        case("TMP-63037-31"),
        case("XYZ-1-1"),
        case("BIS-6-4", stage=""),
    ]
    parsed = bis.cases(rows)
    assert set(parsed) == {"BIS-5-3", "BIS-BL-20091-1142", "TMP-63037-31"}
    assert parsed["BIS-5-3"]["object_name"] == "Dzīvojamā māja"
    assert parsed["BIS-5-3"]["created_on"] == "2015-08-17"
    assert "applicant" not in repr(parsed) and set(parsed["BIS-5-3"]) == {
        "case_number", "authority", "application_type", "object_name", "stage", "construction_kind", "created_on",
    }  # fmt: skip


def test_building_and_parcel_designations_come_from_the_first_14_and_11_digits():
    known = {"BIS-5-3": {}, "BIS-7-5": {}}
    objects = [
        {
            "Buvniecibas_lietas_numurs": "BIS-5-3",
            "Buves_kadastra_apzimejums": "80440040335001",
        },
        {
            "Buvniecibas_lietas_numurs": "BIS-5-3",
            "Buves_kadastra_apzimejums": "80440040335001",
        },
        {
            "Buvniecibas_lietas_numurs": "BIS-7-5",
            "Buves_kadastra_apzimejums": "80440020096001012",
        },
        {"Buvniecibas_lietas_numurs": "BIS-7-5", "Buves_kadastra_apzimejums": ""},
        {
            "Buvniecibas_lietas_numurs": "BIS-7-5",
            "Buves_kadastra_apzimejums": "8044002",
        },
        {
            "Buvniecibas_lietas_numurs": "BIS-9-9",
            "Buves_kadastra_apzimejums": "80440040335002",
        },
    ]
    assert bis.case_objects(objects, known) == [
        ("BIS-5-3", "80440040335001", "80440040335"),
        ("BIS-7-5", "80440020096001", "80440020096"),
    ]


def test_builders_keep_latvian_legal_entities_latest_class_and_no_contact_fields():
    register = [
        builder_row(klass="4. klase", given="2019-08-12"),
        builder_row(klass="5. klase", given="2020-10-27"),
        builder_row(reg="12345678901"),  # Personal-code shape.
        builder_row(reg="B1234", country="DE"),
        builder_row(reg="40003000001", status='{:A=>"Aktīvs"}'),
    ]
    history = [
        {"Mitnes_valsts": "LV", "Registracijas_numurs_mitnes_valsti": REG, "Statusa_uzstadisanas_datums": "2010-01-04", "Statuss": "Aktīvs", "Pamatojums": "Vārds Uzvārds"},
        {"Mitnes_valsts": "LV", "Registracijas_numurs_mitnes_valsti": REG, "Statusa_uzstadisanas_datums": "2026-05-01", "Statuss": "Informatīvs"},
    ]  # fmt: skip
    result = bis.builders(register, history)
    assert list(result) == [REG]
    record = result[REG]
    assert (
        record["class"],
        record["class_since"],
        record["status"],
        record["status_since"],
    ) == ("5. klase", "2020-10-27", "Aktīvs", "2010-01-04")
    assert (record["areas"], record["registered_on"]) == (2, "2010-01-04")
    for private in ("20000000", "example.lv", "Uzvārds"):
        assert private not in repr(result)


def test_activity_uses_the_newest_submission_and_hides_placeholder_headcount():
    rows = [
        activity_row("2022", "2023-08-14", works="900", own="300"),
        activity_row("2022", "2023-09-01", works="1000", own="400"),
        activity_row("2022", "2023-08-20", works="1", own="1"),
        activity_row(
            "2025", "2026-06-04", works="", own="", revenue="144380389", staff="0"
        ),
        activity_row("2024", "2025-07-24", reg="40009999999"),
        activity_row("2024", "2025-07-24", country="LT"),
    ]
    result = {r["year"]: r for r in bis.activity(rows, {REG: {}})}
    assert set(result) == {2022, 2025}
    assert (float(result[2022]["works_lv"]), result[2022]["staff"]) == (1000.0, 12)
    assert result[2025]["staff"] is None and result[2025]["works_lv"] is None
    assert float(result[2025]["revenue"]) == 144380389.0


def test_subcontracted_share_is_derived_only_from_building_work_volumes():
    row = dict.fromkeys(
        (
            "works_lv",
            "works_abroad",
            "own_works_lv",
            "own_works_abroad",
            "services_lv",
            "services_abroad",
            "revenue",
        )
    )
    row.update(
        year=2022,
        submitted_on=None,
        staff=3,
        works_lv=1000,
        works_abroad=0,
        own_works_lv=400,
        own_works_abroad=0,
    )
    assert construction_activity._year(row)["subcontracted_share"] == 0.6
    assert (
        construction_activity._year({**row, "own_works_lv": 1500})[
            "subcontracted_share"
        ]
        == 0.0
    )  # Never negative.
    assert (
        construction_activity._year(
            {**row, "own_works_lv": None, "own_works_abroad": None}
        )["subcontracted_share"]
        is None
    )
    assert (
        construction_activity._year({**row, "works_lv": 0})["subcontracted_share"]
        is None
    )


def test_stage_groups_and_catalogue_checks():
    assert (
        "Būvdarbi" in bis.ACTIVE_STAGES
        and "Ekspluatācija" not in bis.ACTIVE_STAGES
        and "Izbeigta" not in bis.ACTIVE_STAGES
    )
    package = {
        "resources": [
            {
                "format": "CSV",
                "url": "https://example.com/a.csv",
                "last_modified": "2026-10-09T00:00:00",
            }
        ]
    }
    with pytest.raises(ValueError):
        importer.resource(package, "cases")
    good = {"resources": [
        {"format": "CSV", "url": "https://data.gov.lv/dati/dataset/x/resource/1/download/old.csv", "last_modified": "2026-10-08T00:00:00"},
        {"format": "CSV", "url": "https://data.gov.lv/dati/dataset/x/resource/2/download/new.csv", "last_modified": "2026-10-09T00:00:00"},
        {"format": "XLSX", "url": "https://data.gov.lv/dati/dataset/x/resource/3/download/new.xlsx"},
    ]}  # fmt: skip
    assert importer.resource(good, "cases")["url"].endswith("new.csv")
    assert importer.PUBLISHER == "buvniecibas-valsts-kontroles-birojs"


def test_map_endpoint_validates_designations_before_the_database():
    with patch.object(map_construction_cases, "engine") as database:
        for kind, reference in [
            ("building", "8044004033"),
            ("parcel", "80440040335001"),
            ("parcel", "abcdefghijk"),
            ("street", "80440040335"),
        ]:
            with pytest.raises(HTTPException) as error:
                map_construction_cases.cases_for(kind, reference)
            assert error.value.status_code == 422
        database.assert_not_called()


def test_company_validation_precedes_database():
    with patch.object(construction_activity, "engine") as database:
        with pytest.raises(ValueError):
            construction_activity.company_construction("400")
        database.assert_not_called()


@pytest.mark.skipif(
    os.getenv("ATLAS_INTEGRATION") != "1",
    reason="requires imported BIS construction data",
)
def test_live_cases_and_builder_register():
    from sqlalchemy import text

    from atlas.db import engine

    with engine().connect() as conn:
        building, parcel = conn.execute(
            text(
                "SELECT b.building, b.parcel FROM bis_case_buildings b JOIN bis_construction_cases c USING (case_number) WHERE c.stage = 'Būvdarbi' LIMIT 1"
            )
        ).one()
    by_building = map_construction_cases.cases_for("building", building)
    assert (
        by_building["available"]
        and by_building["active"] >= 1
        and by_building["items"][0]["active"]
    )
    assert (
        map_construction_cases.cases_for("parcel", parcel)["count"]
        >= by_building["count"]
    )
    builder = construction_activity.company_construction(REG)
    assert builder["register"]["status"] == "Aktīvs" and builder["specialists"] > 0
    assert any(year["revenue"] for year in builder["years"])
