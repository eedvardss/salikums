"""Company-only launch mode: public deployment without person approval omits natural persons."""

import asyncio
import importlib
import os
import re

import pytest

from atlas import services
from atlas.companies import chronology, relationship_network
from atlas.companies import profile as company_profile
from atlas.companies import universal_search as search
from atlas.core.publication import (
    PublicationUnavailable,
    person_publication_enabled,
    special_category_roles_excluded,
    wage_min_employees,
)
from atlas.sanctions.matching import company_subjects

REAL_DIRECTORY = services.search_person_directory
FLAGS = (
    "ATLAS_PUBLIC_MODE",
    "ATLAS_PUBLIC_LAUNCH_APPROVED",
    "ATLAS_PERSON_PUBLICATION_APPROVED",
    "ATLAS_PROFESSIONAL_REUSE_APPROVED",
    "ATLAS_WAGE_MIN_EMPLOYEES",
    "ATLAS_EXCLUDE_SPECIAL_CATEGORY_ROLES",
)


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    for flag in FLAGS:
        monkeypatch.delenv(flag, raising=False)


def company_only(monkeypatch):
    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "true")
    monkeypatch.setenv("ATLAS_PUBLIC_LAUNCH_APPROVED", "true")


def test_persons_are_published_locally_and_only_after_approval_in_public_mode(monkeypatch):
    assert person_publication_enabled()
    company_only(monkeypatch)
    assert not person_publication_enabled()
    for value in ("", "false", "1", "yes"):
        monkeypatch.setenv("ATLAS_PERSON_PUBLICATION_APPROVED", value)
        assert not person_publication_enabled()
    monkeypatch.setenv("ATLAS_PERSON_PUBLICATION_APPROVED", " TRUE ")
    assert person_publication_enabled()


def test_malformed_public_mode_never_publishes_persons(monkeypatch):
    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "production")
    monkeypatch.setenv("ATLAS_PERSON_PUBLICATION_APPROVED", "true")
    assert not person_publication_enabled()


def role(entity_type, **extra):
    return {"raw": {"entity_type": entity_type}, "name": entity_type, **extra}


def test_only_organisations_remain_among_role_holders():
    people = {
        "officers": [role("NATURAL_PERSON"), role("LEGAL_ENTITY")],
        "members": [
            role(t, kind="members")
            for t in ("NATURAL_PERSON", "LEGAL_ENTITY", "FOREIGN_ENTITY", "JOINT_OWNERS")
        ],
        "beneficial_owners": [{"raw": {}, "name": "Owner"}],
    }
    kept = company_profile._legal_entities_only(people)
    assert [p["name"] for p in kept["officers"]] == ["LEGAL_ENTITY"]
    assert [p["name"] for p in kept["members"]] == ["LEGAL_ENTITY", "FOREIGN_ENTITY"]
    assert kept["beneficial_owners"] == []


def test_notes_drop_person_matching_and_follow_the_wage_switch(monkeypatch):
    assert any(
        n.startswith(company_profile.PERSON_NOTE) for n in company_profile.coverage_notes(True)
    )
    assert not any(
        n.startswith(company_profile.PERSON_NOTE) for n in company_profile.coverage_notes(False)
    )
    assert any("mazāk nekā 3 nodarbinātajiem" in n for n in company_profile.coverage_notes())
    monkeypatch.setenv("ATLAS_WAGE_MIN_EMPLOYEES", "5")
    assert any("mazāk nekā 5 nodarbinātajiem" in n for n in company_profile.coverage_notes())


def test_graph_leaves_out_people_but_keeps_organisations():
    def row(table, entity, **record):
        return {
            "table_name": table,
            "company_number": "40000000001",
            "company_name": "Root",
            "data": {"id": 1, "entity_type": entity, "name": "Peer", **record},
        }

    assert relationship_network.relation(row("officers", "NATURAL_PERSON"), persons=False) is None
    assert (
        relationship_network.relation(
            row("beneficial_owners", None, forename="A", surname="B"), False
        )
        is None
    )
    assert (
        relationship_network.relation(row("officers", "NATURAL_PERSON"))[0][1]["type"] == "person"
    )
    nodes, _ = relationship_network.relation(
        row("members", "LEGAL_ENTITY", legal_entity_registration_number="40000000002"),
        persons=False,
    )
    assert nodes[1]["registration_number"] == "40000000002"


def test_sanctions_screening_skips_people_without_approval():
    records = {
        "officers": [{"id": 1, "entity_type": "NATURAL_PERSON", "name": "Anna Testiņa"}],
        "members": [
            {
                "id": 2,
                "entity_type": "LEGAL_ENTITY",
                "name": "Owner SIA",
                "legal_entity_registration_number": "40000000002",
            }
        ],
        "beneficial_owners": [{"id": 3, "forename": "Anna", "surname": "Testiņa"}],
    }
    everyone = company_subjects("40000000001", ["Root SIA"], [], records)
    assert {s["type"] for s in everyone} == {"entity", "person"}
    only_companies = company_subjects("40000000001", ["Root SIA"], [], records, persons=False)
    assert [s["name"] for s in only_companies] == ["Root SIA", "Owner SIA"]


def stub_sources(monkeypatch):
    def empty(q, limit=20, offset=0, **kwargs):
        return {"items": [], "total": 0}

    for module, name in (
        (search.services, "search_companies"),
        (search.services, "search_person_directory"),
        (search.published_projects, "search"),
        (search.procurement_documents, "search"),
        (search, "addresses"),
        (search, "industries"),
    ):
        monkeypatch.setattr(module, name, empty)


def test_mixed_search_has_no_people_category_in_company_only_mode(monkeypatch):
    stub_sources(monkeypatch)
    assert "people" in search.search("company")["counts"]
    company_only(monkeypatch)
    response = search.search("company")
    assert "people" not in response["counts"] and response["unavailable"] == []
    # Asking for people alone is refused by the people service's own gate.
    monkeypatch.setattr(search.services, "search_person_directory", REAL_DIRECTORY)
    with pytest.raises(PublicationUnavailable):
        search.search("company", "people")


def tool_names():
    from atlas import mcp_server

    return {tool.name for tool in asyncio.run(mcp_server.mcp.list_tools())}


def test_mcp_lists_person_tools_only_when_persons_are_published(monkeypatch):
    pytest.importorskip("mcp")
    from atlas import mcp_server

    try:
        assert "search_people" in tool_names()
        company_only(monkeypatch)
        importlib.reload(mcp_server)
        names = tool_names()
        assert {"search_companies", "get_company", "get_company_relationships"} <= names
        assert not names & {"search_people", "search_person_directory", "get_person_overview",
                            "search_professionals", "get_professional_overview", "get_person_professional_matches"}  # fmt: skip
    finally:
        monkeypatch.undo()
        importlib.reload(mcp_server)


def test_config_switches_default_to_current_behaviour(monkeypatch):
    assert wage_min_employees() == 3
    assert not special_category_roles_excluded()
    monkeypatch.setenv("ATLAS_WAGE_MIN_EMPLOYEES", "10")
    monkeypatch.setenv("ATLAS_EXCLUDE_SPECIAL_CATEGORY_ROLES", "true")
    assert wage_min_employees() == 10 and special_category_roles_excluded()
    for bad in ("", "x", "0", "-4"):
        monkeypatch.setenv("ATLAS_WAGE_MIN_EMPLOYEES", bad)
        assert wage_min_employees() in (1, 3)


@pytest.mark.skipif(not os.environ.get("ATLAS_INTEGRATION"), reason="Requires local PostgreSQL")
class TestAgainstImportedData:
    """Read-only checks on the local database, both modes."""

    @pytest.fixture
    def number(self):
        from sqlalchemy import text

        from atlas.core.db import engine

        with engine().connect() as conn:
            return conn.execute(
                text("""SELECT m.company_number FROM source_records m JOIN source_records o
                    ON o.company_number=m.company_number AND o.table_name='officers'
                    AND o.data->>'entity_type'='NATURAL_PERSON'
                    WHERE m.table_name='members' AND m.data->>'entity_type'='LEGAL_ENTITY' LIMIT 1""")
            ).scalar_one()

    def test_profile_keeps_organisations_and_drops_natural_persons(self, monkeypatch, number):
        everything = services.get_company(number)
        assert any(
            o["raw"]["entity_type"] == "NATURAL_PERSON" for o in everything["people"]["officers"]
        )
        assert not everything["people"]["withheld"]
        company_only(monkeypatch)
        profile = services.get_company(number)
        people = profile["people"]
        assert people["withheld"] and people["beneficial_owners"] == []
        roles = [*people["officers"], *people["members"]]
        assert all(
            r["raw"]["entity_type"] in ("LEGAL_ENTITY", "FOREIGN_ENTITY", "DEPOSITORY")
            for r in roles
        )
        assert any(r["raw"]["entity_type"] == "LEGAL_ENTITY" for r in people["members"])
        assert all(g["person_ref"] is None for g in people["groups"])
        assert {s["id"] for s in profile["sections"]}.isdisjoint(company_profile.PERSON_SECTIONS)
        assert "beneficial_owners" not in {s["name"] for s in profile["sources"]}
        assert profile["financials"] == everything["financials"]

    def test_graph_and_chronology_name_no_person(self, monkeypatch, number):
        company_only(monkeypatch)
        graph = services.get_relationships(number, 2)
        assert all(node["type"] == "company" for node in graph["nodes"])
        events = chronology.load_company(number, limit=100, persons=False)
        assert all((e["party"] or {}).get("kind") != "person" for e in events["items"])
        assert not {e["type"] for e in events["items"]} & {"beneficial_owner"}
        everything = chronology.load_company(number, limit=100)
        assert any((e["party"] or {}).get("kind") == "person" for e in everything["items"])

    def test_procurement_sections_never_carry_a_personal_code(self, monkeypatch):
        """Rows imported before the importer withheld them are redacted on the way out, in both modes."""
        import json

        from sqlalchemy import text

        from atlas.core.db import engine

        code = re.compile(
            r"(LV)?([0-2][0-9]|3[01])(0[1-9]|1[0-2])[0-9]{2}-?[0-9]{5}|(LV)?32[0-9]{4}-?[0-9]{5}"
        )

        def personal_code_shaped(value):
            return bool(code.fullmatch(str(value or "")))

        with engine().connect() as conn:
            companies = (
                conn.execute(
                    text("""SELECT DISTINCT company_number FROM source_records WHERE table_name='eis_contracts'
                    AND data->>'Uzvaretaja_registracijas_numurs' ~ '^(LV)?[0-3][0-9]{5}-?[0-9]{5}$' LIMIT 5""")
                )
                .scalars()
                .all()
            )
        for publication in ("local", "company-only"):
            if publication == "company-only":
                company_only(monkeypatch)
            for number in companies:
                profile = services.get_company(number)
                rows = [row for section in profile["sections"] for row in section["rows"]]
                assert not [
                    row for row in rows if isinstance(row, dict)
                    and any(personal_code_shaped(value) for key, value in row.items() if key.endswith("_numurs"))
                ]  # fmt: skip
                assert not any(
                    personal_code_shaped(n)
                    for n in re.findall(r'"([^"]{11,13})"', json.dumps(profile))
                )
