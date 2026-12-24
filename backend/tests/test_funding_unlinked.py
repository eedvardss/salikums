"""Source organisations absent from the company-register copy stay unlinked and exact."""

import csv
import os
from urllib.parse import urlparse

import psycopg
import pytest
from sqlalchemy import create_engine

from atlas.funding import projects, published_projects

COMPANY = "40003000001"
MUNICIPALITY = "90000000002"
SCHOOL = "90000000003"
LOOKALIKE = "90000000009"

HEADERS = {
    "saraksts": [
        "ProjektaNumurs",
        "ProjektaNosaukums",
        "IesniedzejaRegNo",
        "IesniedzejaNosaukums",
        "ProjektaIesniedzejaTips",
        "PedejasDatuAtjauninasanasDatums",
    ],
    "partneri": ["ProjektaNumurs", "Nosaukums", "RegNr", "Adrese"],
    "maksajumi": ["ProjektaNumurs", "Datums", "Summa"],
    "ligumi": [
        "ProjektaNumurs",
        "IepirkumaProcedurasIdentifikacijasNr",
        "LemumaPublicesanasDatums",
        "SummaBezPvn",
        "IzpilditajaNosaukums",
        "IzpilditajaRegNo",
    ],
}


def fixture_rows(program):
    if program != "2127":
        # Every programme must be present for an atomic publication.
        return {
            "saraksts": [
                [f"{program}/1", "Other programme", COMPANY, "Fixture SIA", "SIA", "2024-01-01"]
            ],
            "partneri": [[f"{program}/1", "Fixture SIA", COMPANY, ""]],
            "maksajumi": [[f"{program}/1", "2024-01-02", "10"]],
            "ligumi": [[f"{program}/1", "CFLA", "2024-01-05", "5", "Fixture SIA", COMPANY]],
        }
    return {
        "saraksts": [
            ["p/1", "Linked recipient", COMPANY, "Fixture SIA", "SIA", "2024-01-01"],
            [
                "p/2",
                "Municipal project",
                MUNICIPALITY,
                "Fixture novada pašvaldība",
                "Pašvaldība",
                "2024-01-01",
            ],
            ["p/3", "Private person project", "", "Jānis Fixture", "Fiziska persona", "2024-01-01"],
            [
                "p/4",
                "Same name, other ID",
                LOOKALIKE,
                "Fixture SIA",
                "Pašvaldības iestāde",
                "2024-01-01",
            ],
        ],
        "partneri": [
            ["p/1", "Fixture novada pašvaldība", MUNICIPALITY, "Address 1"],
            ["p/1", "FIXTURE NOVADA PAŠVALDĪBA", MUNICIPALITY, "Address 1"],
            ["p/3", "Person partner", "01019912345", "Home address"],
            ["p/3", "Unnamed partner", "", ""],
        ],
        "maksajumi": [["p/1", "2024-02-01", "100,50"], ["p/2", "2024-03-01", "7"]],
        "ligumi": [
            ["p/1", "CFLA 1", "2024-01-05", "50", "Fixture skola", SCHOOL],
            ["p/1", "CFLA 2", "2024-01-06", "20", "Ana Person", ""],
            ["p/1", "CFLA 3", "2024-01-07", "30", "Fixture SIA", COMPANY],
        ],
    }


def write_sources(folder, override=None):
    for program in projects.PROGRAMS:
        rows = fixture_rows(program)
        if override:
            rows = override(program, rows)
        for kind, header in HEADERS.items():
            with (folder / f"es_fondi_{kind}_{program}.csv").open(
                "w", encoding="utf-8", newline=""
            ) as f:
                writer = csv.writer(f)
                writer.writerow(header)
                writer.writerows(rows[kind])


def snapshot(tmp_path):
    write_sources(tmp_path)
    result = projects._Snapshot({COMPANY: "Fixture SIA"})
    for program in projects.PROGRAMS:
        result.add_program(tmp_path, program)
    return result


def test_unlinked_organisations_keep_the_exact_published_identifier_and_names(tmp_path):
    result = snapshot(tmp_path)
    key = {n: projects.project_key("2127", n) for n in ("p/1", "p/2", "p/3", "p/4")}
    assert result.unlinked == {
        (key["p/1"], MUNICIPALITY, "partner", "Fixture novada pašvaldība"),
        (key["p/1"], MUNICIPALITY, "partner", "FIXTURE NOVADA PAŠVALDĪBA"),
        (key["p/1"], SCHOOL, "contractor", "Fixture skola"),
        (key["p/2"], MUNICIPALITY, "recipient", "Fixture novada pašvaldība"),
        (key["p/4"], LOOKALIKE, "recipient", "Fixture SIA"),
    }
    # Linked roles are unchanged and only ever use the exact registration number.
    assert {(k, reg, role) for k, reg, role in result.participants if k in key.values()} == {
        (key["p/1"], COMPANY, "recipient"),
        (key["p/1"], COMPANY, "contractor"),
    }


def test_same_name_never_links_a_different_identifier_to_a_company(tmp_path):
    project = snapshot(tmp_path).projects[projects.project_key("2127", "p/4")]
    assert project["recipient"] is None
    assert project["recipient_source"] == {"identifier": LOOKALIKE, "name": "Fixture SIA"}


def test_natural_persons_and_personal_code_shapes_are_not_retained(tmp_path):
    result = snapshot(tmp_path)
    assert result.projects[projects.project_key("2127", "p/3")]["recipient_source"] is None
    assert not {r for r in result.unlinked if r[0] == projects.project_key("2127", "p/3")}
    assert all(projects.ORGANISATION_ID.fullmatch(r[1]) for r in result.unlinked)
    assert "Ana Person" not in {r[3] for r in result.unlinked}


def test_contract_records_carry_the_unlinked_contractor_without_changing_amounts(tmp_path):
    result = snapshot(tmp_path)
    contracts = {c.obj["reference"]: c.obj for _, _, c in result.contracts}
    assert contracts["CFLA 1"]["contractor"] is None
    assert contracts["CFLA 1"]["contractor_source"] == {
        "identifier": SCHOOL,
        "name": "Fixture skola",
    }
    assert contracts["CFLA 1"]["amount"] == 50
    assert (
        contracts["CFLA 2"]["contractor"] is None
        and contracts["CFLA 2"]["contractor_source"] is None
    )
    assert contracts["CFLA 3"]["contractor"] == {
        "registration_number": COMPANY,
        "name": "Fixture SIA",
    }
    assert contracts["CFLA 3"]["contractor_source"] is None
    # Project payments still come only from payment rows.
    assert result.projects[projects.project_key("2127", "p/1")]["payments_total"] == 100.5


def test_identical_contract_rows_collapse_but_the_project_counts_them(tmp_path):
    def repeat(program, rows):
        if program == "2127":
            rows["ligumi"] = [*rows["ligumi"], rows["ligumi"][0], rows["ligumi"][0]]
        return rows

    write_sources(tmp_path, repeat)
    result = projects._Snapshot({COMPANY: "Fixture SIA"})
    for program in projects.PROGRAMS:
        result.add_program(tmp_path, program)
    key = projects.project_key("2127", "p/1")
    assert sum(1 for k, _, _ in result.contracts if k == key) == 3
    assert result.projects[key]["contract_rows_collapsed"] == 2
    assert result.projects[projects.project_key("2127", "p/2")]["contract_rows_collapsed"] == 0


# A throwaway PostgreSQL (never the shared snapshot) exercises publication and the API.
TEST_URL = os.environ.get("ATLAS_FUNDING_TEST_DATABASE_URL", "")
throwaway = pytest.mark.skipif(not TEST_URL, reason="Throwaway PostgreSQL required")


@pytest.fixture
def database(monkeypatch):
    if urlparse(TEST_URL).port in (None, 5432, 55432):
        pytest.fail("Refusing to use a database that may hold the shared snapshot")
    with psycopg.connect(TEST_URL, autocommit=True) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
        for name in [*projects.TABLES, "companies"]:
            conn.execute(f"DROP TABLE IF EXISTS {name}")
            conn.execute(f"DROP TABLE IF EXISTS {name}_next")
        conn.execute(
            "CREATE TABLE companies(registration_number text PRIMARY KEY, name text, data jsonb, search_name text)"
        )
        conn.execute(
            "INSERT INTO companies VALUES (%s,'Fixture SIA','{}'::jsonb,'fixture sia')",
            (COMPANY,),
        )
    engine = create_engine(TEST_URL.replace("postgresql://", "postgresql+psycopg://"))
    monkeypatch.setattr(projects, "psycopg_url", lambda: TEST_URL)
    monkeypatch.setattr(published_projects, "engine", lambda: engine)
    yield
    engine.dispose()


@throwaway
def test_publication_api_and_atomic_failure(tmp_path, database):
    write_sources(tmp_path)
    counts = projects.import_funding(tmp_path)
    assert counts["projects"] == 5 and counts["unlinked_roles"] == 5
    p1, p2, p3 = (projects.project_key("2127", n) for n in ("p/1", "p/2", "p/3"))

    detail = published_projects.detail(p1)
    assert detail["participants"] == [
        {"registration_number": COMPANY, "name": "Fixture SIA", "role": "recipient"}
    ]
    unlinked = detail["unlinked_participants"]
    # Partners before contractors; spelling variants are kept exactly (collation decides their order).
    assert sorted(unlinked[:2], key=lambda r: r["name"]) == [
        {"identifier": MUNICIPALITY, "name": "FIXTURE NOVADA PAŠVALDĪBA", "roles": ["partner"]},
        {"identifier": MUNICIPALITY, "name": "Fixture novada pašvaldība", "roles": ["partner"]},
    ]
    assert unlinked[2] == {"identifier": SCHOOL, "name": "Fixture skola", "roles": ["contractor"]}
    assert detail["unlinked_participants_total"] == 3
    assert published_projects.detail(p2)["recipient_source"]["identifier"] == MUNICIPALITY
    with pytest.raises(projects.HTTPException):
        published_projects.detail(p3)  # No participant with an exact organisation identifier.

    found = published_projects.search(q=MUNICIPALITY)
    assert {p["id"] for p in found["items"]} == {p1, p2}
    assert found["matched_company"] is None and found["unlinked_available"] is True
    assert found["matched_source_entity"]["identifier"] == MUNICIPALITY
    assert set(found["matched_source_entity"]["names"]) == {
        "Fixture novada pašvaldība",
        "FIXTURE NOVADA PAŠVALDĪBA",
    }
    assert {p["id"]: p["roles"] for p in found["items"]} == {p1: ["partner"], p2: ["recipient"]}
    assert [
        p["id"] for p in published_projects.search(company=MUNICIPALITY, role="recipient")["items"]
    ] == [p2]
    assert {p["id"] for p in published_projects.search(q="novada pasvaldiba")["items"]} == {p1, p2}
    company = published_projects.search(company=COMPANY)
    assert company["matched_company"]["registration_number"] == COMPANY
    assert company["matched_source_entity"] is None

    # A failing import keeps every previously published table, including unlinked rows.
    def broken(program, rows):
        return {**rows, "maksajumi": [*rows["maksajumi"], [f"{program}/1", "2024-01-01", "NaN"]]}

    write_sources(tmp_path, broken)
    with pytest.raises(ValueError):
        projects.import_funding(tmp_path)
    assert published_projects.detail(p1)["unlinked_participants_total"] == 3


@throwaway
def test_api_degrades_before_unlinked_rows_are_imported(tmp_path, database):
    write_sources(tmp_path)
    projects.import_funding(tmp_path)
    with psycopg.connect(TEST_URL, autocommit=True) as conn:
        conn.execute("DROP TABLE funding_unlinked_participants")
    p1 = projects.project_key("2127", "p/1")
    detail = published_projects.detail(p1)
    assert detail["unlinked_participants"] is None and detail["unlinked_participants_total"] is None
    found = published_projects.search(q=MUNICIPALITY)
    assert found["total"] == 0 and found["matched_source_entity"] is None
    assert found["unlinked_available"] is False
    assert published_projects.search(company=COMPANY)["total"] == 3
