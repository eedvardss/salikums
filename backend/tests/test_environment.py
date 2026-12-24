import copy
import csv
import io
import json
import os
from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from atlas.api import app
from atlas.registers import (
    env_emissions,
    environment,
    environment_match,
    vvd_permit_parsing,
    vvd_permits,
)
from atlas.registers.environment import (
    EnvironmentSnapshotError,
    publish_group,
    validate_snapshot,
)

NOW = datetime(2026, 10, 10, 12, tzinfo=UTC)
client = TestClient(app)

HEADERS = {
    "ab": "Atlaujas_numurs,Atlaujas_kategorija,Statuss,Iekartas_nosaukums,Darbibas_vietas_adrese,Atlaujas_izsniegsanas_datums,"
    "Atlaujas_deriguma_termins,Apturesanas_datums,LKS92_x_koordinata,LKS92_y_koordinata,Operatora_nosaukums/vards_uzvards,"
    "Operatora_registracijas_numurs,Piesarnojoso_darbibas_kods,Piesarnojoso_darbibas_veids,Piesarnojoso_darbibas_kategorija",
    "c": "Registracijas_numurs,Statuss,Iekartas_nosaukums,Darbibas_vietas_adrese,Registracijas_datums,LKS92_x_koordinata,"
    "LKS92_y_koordinata,Operatora_nosaukums/vards_uzvards,Operatora_registracijas_numurs,Piesarnojoso_darbibas_kods,"
    "Piesarnojoso_darbibas_veids,Piesarnojoso_darbibas_kategorija",
    "plants": "Operatora_nosaukums/vards_uzvards,Operatora_registracijas_numurs,C_registracijas_numurs,Registracijas_datums,"
    "Iekartas_adrese,Emisijas_avots,Iekartas_veids,Izmantosanas_merkis,Iekartas_nosaukums,Iekartas_kods,Kurinama_veids,"
    "Kurinama_paterins,Darbiba_uzsakta,Nominala_ievadita_siltuma_jauda,Maksimalais_pielaujamais_darba_stundu_skaits_gada,"
    "Videja_slodze_darbibas_laika",
    "waste": "Atlaujas_numurs,Atkritumu_apsaimniekotajs,Atkritumu_apsaimniekotaja_registracijas_nr,Statuss,Deriga_no,Deriga_lidz,"
    "Apturesanas_datums,Savaksana_vai_Savaksana_un_parvadasana,Parvadasana,Parkrausana_un_uzglabasana,"
    "Skirosana_un_uzglabasana,Uzglabasana,Atraksana",
    "waste_trade": "Lemuma_numurs,Operatora_nosaukums,Operatora_registracijas_numurs,Statuss,Registracijas_datums,Izslegsanas_datums,"
    "Finansu_nodrosinajums,Atkritumu_tirdznieciba,Atkritumu_apsaimniekosanas_starpnieciba,Atkritumu_saņemsana_turejuma,"
    "Atkritumu_klases_kods,Atkritumu_klases_nosaukums",
    "subsoil": "Licences_numurs,Statuss,Zemes_dzilu_izmantosanas_veids,Zemes_dzilu_izmantotajs,Zemes_dzilu_izmantotaja_registracijas_nr,"
    "Licences_sanemsanas_datums,Licence_deriga_no,Licence_deriga_lidz,Licences_atcelsanas_datums,Atcelsanas_lemuma_nr,"
    "Licences_objekta_adrese,Piezimes",
    "minerals": "Atlaujas_numurs,Statuss,Zemes_dzilu_izmantotajs,Zemes_dzilu_izmantotaja_registracijas_nr,Adrese,"
    "Atradnes_objekta_nosaukums,Atlauja_deriga_no,Atlauja_deriga_lidz,Atlaujas_atcelsanas_datums,Izsniedzejs,"
    "Derigo_izraktenu_veids",
    "water": "Atļaujas numurs,Statuss,Operators,Operatora reģistrācijas numurs,Atļauja derīga no,Derīga līdz,"
    'Paredzētās darbības raksturojums,"Plānotais īpatnējais ūdens patēriņš, kubikmetros",HES',
    "nature": "Atlaujas_numurs,Statuss,Dabas_resursu_lietotajs,Registracijas_numurs,Dabas_resursu_atrasanas_vieta,"
    "Saimnieciska_darbiba,Dabas_resursa_veids,Limits,Saimnieciskas_darbibas_parametri,Atlaujas_izsniegsanas_datums,"
    "Darbibas_uzsaksanas_datums,Darbibas_termins",
    "refrigerants": "Licences_numurs,Licenciats,Licenciata_registracijas_nr,Izsniegsanas_datums,Licence_deriga_lidz,"
    "Licenciata_juridiska_adrese,Darbibas_veids",
}


def table(kind, *rows):
    """CSV bytes (with BOM, like the VVD exports) for the named header; rows are dicts."""
    header = next(csv.reader([HEADERS[kind]]))
    out = io.StringIO()
    writer = csv.DictWriter(out, header)
    writer.writeheader()
    for row in rows:
        writer.writerow({column: row.get(column, "") for column in header})
    return ("﻿" + out.getvalue()).encode()


AB = {
    "Atlaujas_numurs": "RI16IB0021",
    "Atlaujas_kategorija": "B atļauja",
    "Statuss": "Izsniegta",
    "Iekartas_nosaukums": "Osta",
    "Darbibas_vietas_adrese": "Kalpaka bulvaris 1, Liepāja",
    "Atlaujas_izsniegsanas_datums": "2016-07-22",
    "Atlaujas_deriguma_termins": "beztermiņa",
    "LKS92_x_koordinata": "322725.86",
    "LKS92_y_koordinata": "447652.15",
    "Operatora_nosaukums/vards_uzvards": 'SIA "Uzņēmums"',
    "Operatora_registracijas_numurs": "40003900008",
    "Piesarnojoso_darbibas_kods": "8.5.",
    "Piesarnojoso_darbibas_veids": "ostu piestātnes",
    "Piesarnojoso_darbibas_kategorija": "B kategorija",
}


def test_permit_is_one_parent_with_child_activities_and_converted_coordinates():
    body = table(
        "ab",
        AB,
        {
            **AB,
            "Piesarnojoso_darbibas_kods": "1.1.1.",
            "Piesarnojoso_darbibas_veids": "katli",
            "Piesarnojoso_darbibas_kategorija": "C kategorija",
        },
    )
    parents, items, counts = vvd_permit_parsing.parse_family("ab", body)
    assert len(parents) == 1 and len(items) == 2 and counts == {}
    permit = parents[0]
    assert permit["id"] == "vvd:ab:RI16IB0021" and permit["office_code"] == "RI"
    assert permit["status"] == "active" and permit["status_label"] == "Izsniegta"
    assert permit["term_label"] == "beztermiņa" and permit["valid_until"] is None
    assert permit["issued_on"] == date(2016, 7, 22)
    # LKS-92: x is the northing, y the easting (Tukums area).
    assert (permit["latitude"], permit["longitude"]) == (57.045, 23.137222)
    assert permit["register_url"].endswith("a-un-b-atlaujas/?perm_number=RI16IB0021&s=1")
    assert [(i["code"], i["category"]) for i in items] == [
        ("8.5.", "B kategorija"),
        ("1.1.1.", "C kategorija"),
    ]
    assert all(i["permit_id"] == permit["id"] and i["source_key"] == "vvd:ab" for i in items)


def test_operators_without_a_legal_entity_number_are_dropped_not_stored():
    body = table(
        "ab",
        AB,
        {
            **AB,
            "Atlaujas_numurs": "RI16IB0022",
            "Operatora_registracijas_numurs": "",
            "Operatora_nosaukums/vards_uzvards": "JĀNIS PRIVĀTS",
        },
        {**AB, "Atlaujas_numurs": "RI16IB0023", "Operatora_registracijas_numurs": "01019012345"},
    )
    parents, _, counts = vvd_permit_parsing.parse_family("ab", body)
    assert [p["record_number"] for p in parents] == ["RI16IB0021"]
    assert counts["dropped_without_legal_entity_number"] == 2
    assert "PRIVĀTS" not in json.dumps(parents, default=str)


def test_coordinates_outside_latvia_are_not_published():
    body = table("ab", {**AB, "LKS92_x_koordinata": "99.99", "LKS92_y_koordinata": "12.34"})
    parents, _, counts = vvd_permit_parsing.parse_family("ab", body)
    assert parents[0]["latitude"] is None and parents[0]["lks_x"] is None
    assert counts["coordinates_outside_latvia"] == 1


def test_a_register_in_the_new_coordinate_system_lands_on_the_same_place():
    old_body = table("ab", AB)
    (old,), _, _ = vvd_permit_parsing.parse_family("ab", old_body)
    # LKS-2020 differs from LKS-92 by centimetres, so the same site keeps its place on the map.
    (new,), _, _ = vvd_permit_parsing.parse_family("ab", old_body.replace(b"LKS92_", b"LKS2020_"))
    assert new["latitude"] == pytest.approx(old["latitude"], abs=2e-6)
    assert new["longitude"] == pytest.approx(old["longitude"], abs=2e-6)
    with pytest.raises(ValueError, match="coordinate columns changed"):
        vvd_permit_parsing.parse_family("ab", old_body.replace(b"LKS92_", b"LKS2050_"))


def test_repeated_permit_numbers_get_distinct_stable_ids():
    other = {
        **AB,
        "Operatora_registracijas_numurs": "40003900024",
        "Operatora_nosaukums/vards_uzvards": 'SIA "Cits"',
    }
    parents, _, _ = vvd_permit_parsing.parse_family("ab", table("ab", AB, other))
    assert sorted(p["id"] for p in parents) == [
        "vvd:ab:RI16IB0021|40003900008",
        "vvd:ab:RI16IB0021|40003900024",
    ]


def test_unexpected_status_and_schema_changes_fail_closed():
    with pytest.raises(ValueError, match="status"):
        vvd_permit_parsing.parse_family("ab", table("ab", {**AB, "Statuss": "Jauns statuss"}))
    with pytest.raises(ValueError, match="schema changed"):
        vvd_permit_parsing.parse_family("ab", b"Atlaujas_numurs,Statuss\nX,Izsniegta\n")
    with pytest.raises(ValueError, match="Empty"):
        vvd_permit_parsing.parse_family("ab", table("ab"))


def test_c_registration_joins_combustion_plants_by_number_and_operator():
    row = {
        "Registracijas_numurs": "DA21IC0007",
        "Statuss": "Darbība reģistrēta",
        "Registracijas_datums": "2021-03-23",
        "Operatora_nosaukums/vards_uzvards": "Novada pašvaldība",
        "Operatora_registracijas_numurs": "90000024205",
        "Piesarnojoso_darbibas_kods": "1.1.1.",
        "Piesarnojoso_darbibas_veids": "katli",
    }
    plant = {
        "C_registracijas_numurs": "DA21IC0007",
        "Operatora_registracijas_numurs": "90000024205",
        "Emisijas_avots": "A1",
        "Iekartas_kods": "S2",
        "Iekartas_nosaukums": "Katls",
        "Kurinama_veids": "Kūdra",
        "Nominala_ievadita_siltuma_jauda": "0.1",
        "Darbiba_uzsakta": "2007-05-21",
    }
    orphan = {**plant, "C_registracijas_numurs": "ZZ", "Kurinama_veids": "Malka"}
    parents, items, counts = vvd_permit_parsing.parse_family(
        "c", table("c", row), table("plants", plant, orphan)
    )
    assert parents[0]["status"] == "registered" and parents[0]["category"] == "C kategorija"
    kinds = {i["kind"] for i in items}
    assert kinds == {"activity", "combustion_plant"}
    boiler = next(i for i in items if i["kind"] == "combustion_plant")
    assert boiler["label"] == "Katls"
    assert {
        "label": "Nominālā ievadītā siltuma jauda, MW",
        "value": 0.1,
        "type": "number",
    } in boiler["details"]
    assert {"label": "Darbība uzsākta", "value": "2007-05-21", "type": "date"} in boiler["details"]
    assert counts["combustion_plant_rows_without_registration"] == 1


def test_municipal_mineral_numbers_repeat_across_issuers_and_extra_sites_are_children():
    base = {
        "Atlaujas_numurs": "1/2017",
        "Statuss": "Izsniegta",
        "Zemes_dzilu_izmantotajs": 'SIA "Paraugkarjers"',
        "Zemes_dzilu_izmantotaja_registracijas_nr": "50003900003",
        "Adrese": "Puzes pag.",
        "Atradnes_objekta_nosaukums": "Liepnieki",
        "Izsniedzejs": "Ventspils novada pašvaldība",
        "Atlauja_deriga_lidz": "2034-01-25",
        "Derigo_izraktenu_veids": "Smilts",
    }
    other = {
        **base,
        "Zemes_dzilu_izmantotajs": 'SIA "Testrobs"',
        "Zemes_dzilu_izmantotaja_registracijas_nr": "48503900001",
        "Izsniedzejs": "Kuldīgas novada pašvaldība",
    }
    twin = {
        **base,
        "Atradnes_objekta_nosaukums": "Liepnieki II",
        "Derigo_izraktenu_veids": "Smilts-grants",
    }
    parents, items, _ = vvd_permit_parsing.parse_family(
        "minerals", table("minerals", base, twin, other)
    )
    assert len(parents) == 2 and len({p["id"] for p in parents}) == 2
    quarry = next(p for p in parents if p["operator_identifier"] == "50003900003")
    assert quarry["issuer"] == "Ventspils novada pašvaldība" and quarry["valid_until"] == date(
        2034, 1, 25
    )
    assert sorted((i["kind"], i["label"]) for i in items if i["permit_id"] == quarry["id"]) == [
        ("mineral", "Smilts"),
        ("mineral", "Smilts-grants"),
        ("site", "Liepnieki II"),
    ]


def test_ghg_workbook_rows_split_operator_and_read_decimal_or_dms_coordinates():
    book = Workbook()
    sheet = book.active
    sheet.append(list(vvd_permit_parsing.GHG_COLUMNS))
    base = [
        'Akciju sabiedrība "Testa siers" 50003900002',
        "DA21SG0001",
        datetime(2021, 1, 27),
        datetime(2030, 12, 31),
        "Izsniegta",
        "katli Preiļi",
        "56 16 38",
        "26 43 25",
        "0042200",
    ]
    sheet.append(base)
    sheet.append([*base[:1], "DA20SG0005", *base[2:6], "56.490692", "25.895398", "0031010"])
    out = io.BytesIO()
    book.save(out)
    parents, _, _ = vvd_permit_parsing.parse_family("ghg", out.getvalue())
    first, second = parents
    assert (
        first["operator_identifier"] == "50003900002"
        and first["operator_name"] == 'Akciju sabiedrība "Testa siers"'
    )
    assert (first["latitude"], first["longitude"]) == (56.277222, 26.723611)
    assert (second["latitude"], second["longitude"]) == (56.490692, 25.895398)
    assert first["valid_until"] == date(2030, 12, 31)


def catalogue(**override):
    families = vvd_permits.FAMILIES
    resources = [
        {"id": f"id-{family}", "format": "CSV", "url": vvd_permits.OPENDATA + path, "name": title}
        if path
        else {
            "id": "id-ghg",
            "format": "XLSX",
            "url": "https://data.gov.lv/x/seg.xlsx",
            "name": title,
            "last_modified": "2024-04-05T11:19:05",
        }
        for family, (path, title, *_rest) in families.items()
    ]
    package = {
        "organization": {"name": "vvd"},
        "license_id": "CC0-1.0",
        "metadata_modified": "2026-07-28T13:32:24.590994",
        "resources": resources,
    }
    package.update(override)
    return json.dumps({"success": True, "result": package}).encode()


def valid_bodies():
    bodies = {
        "ab": table("ab", AB),
        "c": table(
            "c",
            {
                "Registracijas_numurs": "C1",
                "Statuss": "Darbība reģistrēta",
                "Operatora_registracijas_numurs": "40003900008",
                "Piesarnojoso_darbibas_kods": "1.",
                "Piesarnojoso_darbibas_veids": "x",
            },
        ),
        "waste": table(
            "waste",
            {
                "Atlaujas_numurs": "AP26AA0020",
                "Atkritumu_apsaimniekotajs": "SIA A",
                "Atkritumu_apsaimniekotaja_registracijas_nr": "40103900021",
                "Statuss": "Izsniegta",
                "Deriga_no": "2026-09-10",
                "Parvadasana": "Jā",
                "Savaksana_vai_Savaksana_un_parvadasana": "Nē",
            },
        ),
        "waste_trade": table(
            "waste_trade",
            {
                "Lemuma_numurs": "LI18TS0002",
                "Operatora_nosaukums": "Pārvalde",
                "Operatora_registracijas_numurs": "90000329402",
                "Statuss": "Izsniegta",
                "Registracijas_datums": "2018-09-13",
                "Atkritumu_apsaimniekosanas_starpnieciba": "Ir",
                "Atkritumu_klases_kods": "150101",
                "Atkritumu_klases_nosaukums": "Papīrs",
            },
        ),
        "subsoil": table(
            "subsoil",
            {
                "Licences_numurs": "CS14ZD0083",
                "Statuss": "Izsniegta",
                "Zemes_dzilu_izmantotajs": "SIA B",
                "Zemes_dzilu_izmantotaja_registracijas_nr": "49503900001",
                "Licence_deriga_lidz": "2027-12-01",
            },
        ),
        "minerals": table(
            "minerals",
            {
                "Atlaujas_numurs": "1/1",
                "Statuss": "Izsniegta",
                "Zemes_dzilu_izmantotajs": "SIA C",
                "Zemes_dzilu_izmantotaja_registracijas_nr": "40003900042",
                "Izsniedzejs": "Novads",
            },
        ),
        "water": table(
            "water",
            {
                "Atļaujas numurs": "JE14DU0011",
                "Statuss": "Izsniegta",
                "Operators": "SIA D",
                "Operatora reģistrācijas numurs": "43603900001",
                "Atļauja derīga no": "2014-06-18",
            },
        ),
        "nature": table(
            "nature",
            {
                "Atlaujas_numurs": "AP22DI0012",
                "Statuss": "Izsniegta",
                "Dabas_resursu_lietotajs": "SIA E",
                "Registracijas_numurs": "43603900002",
                "Dabas_resursa_veids": "Smilts",
                "Limits": "7960",
            },
        ),
        "refrigerants": table(
            "refrigerants",
            {
                "Licences_numurs": "AP26OF0038",
                "Licenciats": "SIA F",
                "Licenciata_registracijas_nr": "42103900003",
                "Licence_deriga_lidz": "2031-09-29",
            },
        ),
    }
    book = Workbook()
    book.active.append(list(vvd_permit_parsing.GHG_COLUMNS))
    book.active.append(
        [
            "SIA G 40003900002",
            "DA20SG0005",
            datetime(2021, 1, 22),
            datetime(2030, 12, 31),
            "Izsniegta",
            "katli",
            "56.49",
            "25.89",
            "x",
        ]
    )
    out = io.BytesIO()
    book.save(out)
    bodies["ghg"] = out.getvalue()
    return bodies


def vvd_reader(package=None, bodies=None):
    bodies = bodies or valid_bodies()
    calls = []

    def read(url, maximum=0):
        calls.append(url)
        if url.startswith(vvd_permits.CATALOG):
            return package or catalogue()
        if url.endswith(vvd_permits.PLANTS):
            return table("plants")
        for family, (path, *_rest) in vvd_permits.FAMILIES.items():
            if (path and url.endswith(path)) or (not path and url.endswith("seg.xlsx")):
                return bodies[family]
        raise AssertionError(url)

    return read, calls


def test_vvd_snapshot_records_provenance_for_every_source(tmp_path):
    read, _ = vvd_reader()
    snapshot = vvd_permits.fetch_snapshot(read, NOW, tmp_path)
    assert [s["source_key"] for s in snapshot["sources"]] == [
        f"vvd:{f}" for f in vvd_permits.FAMILIES
    ]
    assert all(
        s["licence_id"] == "CC0-1.0" and len(s["sha256"]) == 64 and s["row_count"] == 1
        for s in snapshot["sources"]
    )
    assert snapshot["sources"][-1]["source_modified_at"] == datetime(
        2024, 4, 5, 11, 19, 5, tzinfo=UTC
    )
    assert snapshot["sources"][0]["dataset_url"].endswith("/izsniegtas-atlaujas-un-licences")
    assert len(list(tmp_path.rglob("*.csv"))) == 9 and len(list(tmp_path.rglob("*.xlsx"))) == 1
    assert validate_snapshot("vvd", snapshot)["vvd:ab"] == 1


@pytest.mark.parametrize(
    "override",
    [{"license_id": "CC-BY-4.0"}, {"organization": {"name": "other"}}, {"resources": []}],
)
def test_changed_catalogue_stops_before_any_family_is_parsed(tmp_path, override):
    read, calls = vvd_reader(package=catalogue(**override))
    with pytest.raises(ValueError):
        vvd_permits.fetch_snapshot(read, NOW, tmp_path)
    assert not any(url.endswith(".csv") for url in calls)


def test_download_hosts_are_allowlisted():
    with pytest.raises(ValueError, match="host"):
        vvd_permits.read_url("https://example.com/permits.csv")
    with pytest.raises(ValueError, match="host"):
        env_emissions.read_url("http://climate.ec.europa.eu/x", env_emissions.EC_HOSTS, 10)


def test_partial_duplicate_or_orphan_snapshots_are_refused(tmp_path):
    snapshot = vvd_permits.fetch_snapshot(vvd_reader()[0], NOW, tmp_path)
    partial = copy.deepcopy(snapshot)
    partial["sources"].pop()
    with pytest.raises(EnvironmentSnapshotError, match="every source"):
        validate_snapshot("vvd", partial)
    duplicate = copy.deepcopy(snapshot)
    duplicate["permits"].append(dict(duplicate["permits"][0]))
    with pytest.raises(EnvironmentSnapshotError):
        validate_snapshot("vvd", duplicate)
    orphan = copy.deepcopy(snapshot)
    orphan["items"][0]["permit_id"] = "vvd:ab:missing"
    with pytest.raises(EnvironmentSnapshotError, match="Orphan"):
        validate_snapshot("vvd", orphan)
    wrong_status = copy.deepcopy(snapshot)
    wrong_status["permits"][0]["status"] = "weird"
    with pytest.raises(EnvironmentSnapshotError, match="status"):
        validate_snapshot("vvd", wrong_status)
    miscounted = copy.deepcopy(snapshot)
    miscounted["sources"][0]["row_count"] = 5
    with pytest.raises(EnvironmentSnapshotError, match="count"):
        validate_snapshot("vvd", miscounted)


# --- EU ETS / E-PRTR ---------------------------------------------------------------

VERIFIED_HEADER = [
    "REGISTRY_CODE", "IDENTIFIER_IN_REG", "INSTALLATION_NAME", "INSTALLATION_IDENTIFIER", "PERMIT_IDENTIFIER",
    "MAIN_ACTIVITY_TYPE_CODE", "ALLOCATION_2024", "VERIFIED_EMISSIONS_2024", "ALLOCATION_2023", "VERIFIED_EMISSIONS_2023",
    "ALLOCATION_RESERVE_2024", "CH_VERIFIED_EMISSIONS_2024", "ALLOCATION2008", "VERIFIED_EMISSIONS_2008",
    "ACCOUNT_CLOSURE", "IMO_NUMBER", "ACCOUNT_TYPE",
]  # fmt: skip
OPERATOR_HEADER = [
    "Account Holder Name", "Company Registration Nr of Account Holder", "LEI", "MS Registry", "Installation ID",
    "Installation Name", "Activity Type", "Permit ID", "PERMIT_REVOCATION_DATE", "Permit Expiry/Revocation Date ",
]  # fmt: skip


def workbook(rows, header, *, skip=0):
    book = Workbook()
    sheet = book.active
    sheet.title = "data"
    for _ in range(skip):
        sheet.append(["Please see Read Me"])
    sheet.append(header)
    for row in rows:
        sheet.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def ets_files():
    verified = workbook(
        [
            [
                "LV",
                "Operator Account:LV12",
                "Installation 7",
                "7",
                "LV-RIT-R-II-SEG-07",
                1,
                36000,
                546285,
                36500,
                582945,
                0,
                5,
                "n/a",
                "n/a",
                "OPEN",
                None,
                "OPERATOR HOLDING ACCOUNT",
            ],
            [
                "LV",
                "Testlynx",
                "21470",
                "200040",
                "ART",
                10,
                7683,
                "n/a",
                8600,
                "Excluded",
                "n/a",
                "n/a",
                "n/a",
                "n/a",
                "OPEN",
                None,
                "AIRCRAFT OPERATOR HOLDING ACCOUNT",
            ],
            [
                "LV",
                "Acct",
                "Installation 9",
                "9",
                "X",
                20,
                "n/a",
                "n/a",
                "n/a",
                "n/a",
                "n/a",
                "n/a",
                "n/a",
                "n/a",
                "OPEN",
                None,
                "OPERATOR HOLDING ACCOUNT",
            ],
            [
                "LT",
                "Foreign",
                "Foreign plant",
                "1",
                "L",
                20,
                1,
                1,
                1,
                1,
                0,
                0,
                "n/a",
                "n/a",
                "OPEN",
                None,
                "OPERATOR HOLDING ACCOUNT",
            ],
        ],
        VERIFIED_HEADER,
        skip=2,
    )
    operators = workbook(
        [
            [
                "AS „Paraugenergo” TEC-2",
                "40003900008",
                None,
                "LV",
                7,
                "Installation 7",
                "Combustion of fuels",
                "LV-RIT-R-II-SEG-07",
                "12/01/16",
                "REVOKED",
            ],
            [
                "Testlynx Airlines",
                "LV40003900013",
                None,
                "LV",
                200040,
                "21470",
                "Aircraft operator",
                "ART",
                None,
                "ACTIVE",
            ],
        ],
        OPERATOR_HEADER,
    )
    return verified, operators


def test_ets_installations_keep_registry_numbers_series_and_skip_empty_or_foreign_rows():
    installations, emissions, diagnostics = env_emissions.parse_ets(*ets_files())
    assert [i["id"] for i in installations] == ["ets:7", "ets:200040"]
    tec, airline = installations
    assert tec["kind"] == "ets_stationary" and tec["holder_identifier"] == "40003900008"
    assert (
        tec["name"] is None and tec["holder_name"] == "AS „Paraugenergo” TEC-2"
    )  # anonymised "Installation 7"
    assert tec["permit_status"] == "REVOKED" and tec["permit_ended_on"] == date(2016, 1, 12)
    assert (tec["first_year"], tec["last_year"]) == (2023, 2024)
    assert airline["kind"] == "ets_aircraft" and airline["sector"] == "Aircraft operator"
    assert (airline["first_year"], airline["last_year"]) == (
        None,
        None,
    )  # only allocations published
    values = {(e["installation_id"], e["year"], e["metric"]): e["value"] for e in emissions}
    assert values[("ets:7", 2024, "verified_emissions")] == 546285
    assert values[("ets:7", 2024, "free_allocation")] == 36000
    assert ("ets:200040", 2023, "verified_emissions") not in values  # "Excluded" is not a number
    assert all(e["unit"] in ("tCO2e", "EUA") for e in emissions)
    # Reserve, Swiss and other-medium columns are not mixed into the series.
    assert {e["metric"] for e in emissions} == {"verified_emissions", "free_allocation"}
    assert diagnostics["without_numeric_values"] == 1 and diagnostics["rows"] == 3


def test_ets_schema_change_fails_closed():
    verified, _ = ets_files()
    with pytest.raises(ValueError, match="schema changed"):
        env_emissions.parse_ets(verified, workbook([], ["Account Holder Name", "MS Registry"]))


EEA_HEADER = (
    "PublicationDate,countryName,reportingYear,EPRTR_SectorCode,EPRTR_SectorName,EPRTRAnnexIMainActivity,FacilityInspireId,"
    "facilityName,city,Longitude,Latitude,addressConfidentialityReason,TargetRelease,Pollutant,Releases,confidentialityReason"
)


def eea_lines(*rows):
    return [EEA_HEADER, *rows]


def test_eprtr_keeps_latvia_only_units_and_latest_facility_attributes():
    lines = eea_lines(
        "2024/12/16,Latvia,2021,1,Energy sector,1(c),LV.1,Old name,Rīga,24.1,56.9,,AIR,Carbon dioxide (CO2),1000000,",
        '2024/12/16,Latvia,2023,1,Energy sector,1(c),LV.1,"AS ""Paraugenergo"", TEC",Rīga,24.1,56.9,,AIR,Carbon dioxide (CO2),2000000,',
        "2024/12/16,Latvia,2023,1,Energy sector,1(c),LV.1,x,Rīga,24.1,56.9,,AIR,Ammonia (NH3),,CONFIDENTIAL",
        "2024/12/16,Estonia,2023,1,Energy sector,1(c),EE.1,Eesti,Tallinn,24.7,59.4,,AIR,Carbon dioxide (CO2),5,",
    )
    # The water/air parser reads the Releases column; blanks (confidential) are skipped and counted.
    facilities, rows, diagnostics, latvian = env_emissions.parse_eprtr("air", lines)
    assert list(facilities) == ["eprtr:LV.1"] and len(latvian) == 3
    facility = facilities["eprtr:LV.1"]
    assert facility["name"] == 'AS "Paraugenergo", TEC' and (
        facility["first_year"],
        facility["last_year"],
    ) == (
        2021,
        2023,
    )
    assert (
        facility["sector"] == "Energy sector"
        and facility["activity_code"] == "1(c)"
        and facility["site"] == "Rīga"
    )
    assert sorted((r["year"], r["value"], r["unit"]) for r in rows) == [
        (2021, 1000000.0, "kg"),
        (2023, 2000000.0, "kg"),
    ]
    assert diagnostics == {"rows": 3, "confidential_or_blank": 1}


def test_eprtr_rejects_duplicate_values_and_coordinates_outside_latvia():
    row = (
        "2024/12/16,Latvia,2023,1,Energy sector,1(c),LV.1,N,Rīga,{lon},{lat},,AIR,Methane (CH4),5,"
    )
    with pytest.raises(ValueError, match="Duplicate"):
        env_emissions.parse_eprtr(
            "air", eea_lines(row.format(lon=24, lat=56), row.format(lon=24, lat=56))
        )
    facilities, _, _, _ = env_emissions.parse_eprtr("air", eea_lines(row.format(lon=0, lat=0)))
    assert facilities["eprtr:LV.1"]["latitude"] is None


def test_eprtr_waste_transfers_are_tonnes_by_classification_and_treatment():
    header = EEA_HEADER.replace(
        "TargetRelease,Pollutant,Releases", "wasteTreatment,wasteClassification,wasteTransfers"
    )
    line = "2024/12/16,Latvia,2022,5,Waste,5(d),LV.2,Poligons,Olaine,24,56.8,,Disposal,HW,12.5,"
    _, rows, _, _ = env_emissions.parse_eprtr("waste", [header, line])
    assert (
        rows[0]["medium"] == "waste" and rows[0]["unit"] == "t" and rows[0]["metric"] == "transfer"
    )
    assert (rows[0]["substance"], rows[0]["qualifier"], rows[0]["value"]) == (
        "HW",
        "Disposal",
        12.5,
    )


# --- Company linking -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('Akciju sabiedrība "Paraugenergo"', ("as", "paraugenergo")),
        ("Testa Avio Corporation AS", ("as", "testaaviocorporation")),
        ('SIA "Paraugu EKO"', ("sia", "paraugueko")),
        ("Sabiedrība ar ierobežotu atbildību TESTA 1", ("sia", "testa1")),
        ("Testwerk Latvija SIA", ("sia", "testwerklatvija")),
        ("TestaAvio Corporation", (None, "testaaviocorporation")),
        ('SIA "Pārbaudes Ēka"', ("sia", "parbaudeseka")),
    ],
)
def test_company_names_are_compared_without_case_accents_quotes_or_legal_form(text, expected):
    assert environment_match.split_name(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("AS “Paraugenergo” Rīgas TEC-2", [("as", "paraugenergo")]),
        ("'RĪGAS ŪDENS' SIA, NAI", [("sia", "rigasudens")]),
        ('SIA "Testwerk Latvija", Brocēnu cementa rūpnīca', [("sia", "testwerklatvija")]),
        ("SLOKAS NOTEKŪDEŅU ATTĪRĪŠANAS KOMPLEKSS", []),
        ('Kontrabas "Pasaule"', []),  # "as" ending another word is not a legal form
    ],
)
def test_company_name_is_found_only_next_to_a_legal_form(text, expected):
    assert environment_match.name_candidates(text) == expected


def test_whole_text_is_used_only_for_names_known_to_be_company_names():
    assert environment_match.name_candidates("Testlynx Airlines") == []
    assert environment_match.name_candidates("Testlynx Airlines", whole=True) == [
        (None, "testlynxairlines")
    ]


class FakeCursor:
    def __init__(self, rows):
        self.rows = rows

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, query):
        assert "FROM companies" in query

    def __iter__(self):
        return iter(self.rows)


class FakeCompanies:
    def __init__(self, companies):
        self.companies = companies

    def cursor(self, name=None):
        return FakeCursor(self.companies)

    def execute(self, query, params):
        assert "ANY" in query
        return [(number,) for number, _, _ in self.companies if number in params[0]]


COMPANIES = [
    ("40003900008", 'Akciju sabiedrība "Paraugenergo"', "active"),
    ("40003900024", "Testa Avio Corporation AS", "active"),
    ("40003900030", 'SIA "Paraugu EKO"', "active"),
    ("40000000001", 'SIA "Testdubults"', "active"),
    ("40000000002", 'SIA "Testdubults"', "inactive"),
    ("40000000003", 'AS "Testdubults"', "active"),
    ("40000000004", 'SIA "Cits"', "active"),
]


def installation(name, kind="eprtr_facility", **values):
    return {
        "id": f"x:{name}", "kind": kind, "name": name, "holder_name": None, "holder_identifier": None,
        "latitude": None, "longitude": None, "permit_number": None, **values,
    }  # fmt: skip


def test_links_use_the_strongest_evidence_and_record_the_method():
    items = [
        installation(
            None,
            "ets_stationary",
            holder_name="AS „Paraugenergo” TEC-2",
            holder_identifier="40003900008",
        ),
        installation(
            None,
            "ets_aircraft",
            holder_name='A/S "TestaAvio Corporation"',
            holder_identifier="LV40003900024",
        ),
        installation(None, "ets_stationary", holder_name="Anonymous", permit_number="RI13SG0008"),
        installation('SIA "Paraugu Eko"', latitude=56.88, longitude=24.25),
        installation("AS “Paraugenergo” Rīgas TEC-2"),
        installation("TestaAvio Corporation", "ets_aircraft", holder_name="TestaAvio Corporation"),
    ]
    permits = [
        {
            "record_number": "RI13SG0008",
            "operator_identifier": "40003900022",
            "operator_name": 'SIA "TESTA MATERIĀLI"',
            "latitude": None,
            "longitude": None,
            "family": "ghg",
        },
        {
            "record_number": "RI10IA0002",
            "operator_identifier": "40003900030",
            "operator_name": 'SIA "Paraugu EKO"',
            "latitude": 56.8803,
            "longitude": 24.2503,
            "family": "ab",
        },
    ]
    environment_match.link_installations(FakeCompanies(COMPANIES), items, permits)
    got = [(i["company_number"], i["match_method"]) for i in items]
    assert got == [
        ("40003900008", "registry_number"),
        ("40003900024", "registry_number"),
        ("40003900022", "permit_number"),
        ("40003900030", "permit_site_name"),
        ("40003900008", "exact_name"),
        ("40003900024", "exact_name"),
    ]
    assert (
        items[3]["match_evidence"] == "RI10IA0002"
        and items[4]["match_evidence"] == 'Akciju sabiedrība "Paraugenergo"'
    )


def test_ambiguous_distant_or_unknown_names_stay_unlinked():
    items = [
        installation('SIA "Testdubults"'),  # two companies share this exact name and form
        installation('"Testdubults" SIA, katlu māja'),
        installation('AS "Nezināms"'),
        installation(
            'SIA "Rotaļa" filiāle', latitude=57.5, longitude=25.0
        ),  # permit site is far away
        installation(
            "Anonymous", "ets_stationary", holder_name="Anonymous", holder_identifier="40009999999"
        ),  # number not in companies
    ]
    permits = [
        {
            "record_number": "P1",
            "operator_identifier": "40003900030",
            "operator_name": 'SIA "Rotaļa"',
            "latitude": 56.88,
            "longitude": 24.25,
            "family": "ab",
        },
    ]
    environment_match.link_installations(FakeCompanies(COMPANIES), items, permits)
    assert [i["company_number"] for i in items] == [None, None, None, None, None]
    # A different legal form is not the same company name.
    items = [installation('AS "Cits"')]
    environment_match.link_installations(FakeCompanies(COMPANIES), items, [])
    assert items[0]["company_number"] is None
    items = [installation('AS "Testdubults"')]
    environment_match.link_installations(FakeCompanies(COMPANIES), items, [])
    assert items[0]["company_number"] == "40000000003"


def test_site_match_needs_name_and_one_operator():
    permits = [
        {
            "record_number": "P1",
            "operator_identifier": "40000000001",
            "operator_name": 'SIA "Testdubults"',
            "latitude": 56.0,
            "longitude": 24.0,
            "family": "ab",
        },
        {
            "record_number": "P2",
            "operator_identifier": "40000000004",
            "operator_name": 'SIA "Testdubults"',
            "latitude": 56.0,
            "longitude": 24.0,
            "family": "ab",
        },
        {
            "record_number": "P3",
            "operator_identifier": "40000000009",
            "operator_name": 'SIA "Ab"',
            "latitude": 56.0,
            "longitude": 24.0,
            "family": "ab",
        },
    ]
    items = [
        installation('SIA "Testdubults" filiāle', latitude=56.0, longitude=24.0),
        installation("Testa fabrika", latitude=56.0, longitude=24.0),
    ]
    environment_match.link_installations(FakeCompanies(COMPANIES), items, permits)
    # Two operators at one site, and a name core too short to compare: no link.
    assert [i["company_number"] for i in items] == [None, None]


# --- API ------------------------------------------------------------------------------


class FakeResult:
    def __init__(self, value):
        self.value = value

    def scalar(self):
        return self.value

    def scalar_one(self):
        return self.value


class FakeConnection:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, statement, params=None):
        assert "to_regclass" in str(statement), "only the availability check runs"
        return FakeResult(False)


def test_endpoint_reports_unavailable_when_tables_do_not_exist(monkeypatch):
    monkeypatch.setattr(
        environment, "engine", lambda: type("E", (), {"connect": lambda self: FakeConnection()})()
    )
    body = client.get("/api/v1/companies/40003900036/environment").json()
    assert (
        body["available"] is False and body["installations"] == [] and body["permits"]["total"] == 0
    )
    assert body["notes"]
    assert environment.environment_count(FakeConnection(), "40003900036") is None


def test_endpoint_validates_number_and_respects_publication_gate(monkeypatch):
    assert client.get("/api/v1/companies/4000390003/environment").status_code == 422
    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "true")
    monkeypatch.delenv("ATLAS_PUBLIC_LAUNCH_APPROVED", raising=False)
    assert client.get("/api/v1/companies/40003900036/environment").status_code == 503


def test_summary_keeps_series_latest_release_per_substance_and_latest_waste_year():
    def point(year, medium, substance, value, metric="release", qualifier=""):
        return {
            "year": year,
            "medium": medium,
            "metric": metric,
            "substance": substance,
            "qualifier": qualifier,
            "value": value,
            "unit": "kg",
            "source_key": "s",
        }

    summary = environment._summarise(
        [
            point(2022, "air", "Carbon dioxide (CO2)", 5),
            point(2023, "air", "Carbon dioxide (CO2)", 6),
            point(2020, "air", "Ammonia (NH3)", 7),
            point(2021, "air", "Ammonia (NH3)", 8),
            point(2023, "water", "Total nitrogen", 9),
            point(2022, "waste", "HW", 1, "transfer", "Disposal"),
            point(2023, "waste", "NONHW", 3, "transfer", "Recovery"),
            point(2023, "ets", "", 100, "verified_emissions"),
        ]
    )
    assert [(p["year"], p["substance"]) for p in summary["series"]] == [
        (2022, "Carbon dioxide (CO2)"),
        (2023, "Carbon dioxide (CO2)"),
        (2023, ""),
    ]
    assert [(p["substance"], p["year"]) for p in summary["releases"]] == [
        ("Ammonia (NH3)", 2021),
        ("Total nitrogen", 2023),
    ]
    assert [(p["substance"], p["year"]) for p in summary["transfers"]] == [("NONHW", 2023)]


# Writes tables: runs only against an explicitly named throwaway database.
THROWAWAY = os.environ.get("ATLAS_LICENCE_TEST_DATABASE_URL")


@pytest.mark.skipif(
    not THROWAWAY, reason="Set ATLAS_LICENCE_TEST_DATABASE_URL to a throwaway PostgreSQL"
)
def test_publication_is_atomic_preserves_previous_snapshot_and_logs_history(tmp_path):
    import psycopg

    snapshot = vvd_permits.fetch_snapshot(vvd_reader()[0], NOW, tmp_path)
    with psycopg.connect(THROWAWAY) as conn:
        conn.execute("DROP SCHEMA IF EXISTS env_test CASCADE")
        conn.execute("CREATE SCHEMA env_test")
        conn.commit()
        try:
            first = publish_group(conn, "vvd", snapshot, schema="env_test")
            assert first["rows"]["vvd:ab"] == 1 and first["child_rows"] == len(snapshot["items"])
            bigger = copy.deepcopy(snapshot)
            for index in range(2, 6):
                permit = dict(
                    bigger["permits"][0], id=f"vvd:ab:NEW{index}", record_number=f"NEW{index}"
                )
                bigger["permits"].append(permit)
            bigger["sources"][0]["row_count"] = 5
            publish_group(conn, "vvd", bigger, schema="env_test")
            # A refresh losing over half of a source keeps the previous rows.
            with pytest.raises(EnvironmentSnapshotError, match="previously published"):
                publish_group(conn, "vvd", snapshot, schema="env_test")
            assert conn.execute(
                "SELECT count(*) FROM env_test.env_permits WHERE source_key='vvd:ab'"
            ).fetchone() == (5,)
            broken = copy.deepcopy(bigger)
            broken["permits"][0]["status"] = "weird"
            with pytest.raises(EnvironmentSnapshotError):
                publish_group(conn, "vvd", broken, schema="env_test")
            publish_group(conn, "vvd", snapshot, schema="env_test", allow_drop=True)
            assert conn.execute(
                "SELECT count(*) FROM env_test.env_permits WHERE source_key='vvd:ab'"
            ).fetchone() == (1,)
            # Children go with their parents; the snapshot log is append-only.
            assert conn.execute("SELECT count(*) FROM env_test.env_permit_items").fetchone() == (
                len(snapshot["items"]),
            )
            assert conn.execute(
                "SELECT count(*) FROM env_test.env_source_snapshots"
            ).fetchone() == (30,)
        finally:
            conn.rollback()
