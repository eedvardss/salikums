"""Publication decisions apply before database access in REST/MCP services."""

import importlib
import sys
from unittest.mock import Mock

import pytest

from atlas import services
from atlas.core.publication import PublicationUnavailable, require_publication

FLAGS = (
    "ATLAS_PUBLIC_MODE",
    "ATLAS_PUBLIC_LAUNCH_APPROVED",
    "ATLAS_PERSON_PUBLICATION_APPROVED",
    "ATLAS_PROFESSIONAL_REUSE_APPROVED",
)
# Company profiles stay available without person approval; they omit natural persons instead.
COMPANY_SERVICES = (
    ("get_company", ("40003900010",)),
    ("get_relationships", ("40003900010", 4)),
)
PERSON_SERVICES = (("search_people", ("Sensitive query", 20, 0)),)
PROFESSIONAL_SERVICES = (
    ("get_person", ("officers:40003900010:example", 20, 0, 0)),
    ("search_person_directory", ("Sensitive query", 20, 0)),
    ("search_professionals", ("Sensitive query", 20, 0)),
    ("get_professional", ("bis:specialist:example", 50, 0, 0, 0)),
    ("get_professional_matches", ("officers:40003900010:example", 20, 0)),
)
ALL_SERVICES = (
    ("search_companies", ("Sensitive query", 20, 0)),
    *COMPANY_SERVICES,
    *PERSON_SERVICES,
    *PROFESSIONAL_SERVICES,
)
ALIASES = (
    ("search_people", "_search_people", ("Query", 7, 2)),
    ("get_person", "_get_person", ("reference", 7, 2, 3)),
    ("search_person_directory", "_search_person_directory", ("Query", 7, 2)),
    ("search_professionals", "_search_professionals", ("Query", 7, 2)),
    ("get_professional", "_get_professional", ("reference", 7, 2, 3, 4)),
    ("get_professional_matches", "_get_professional_matches", ("reference", 7, 2)),
)


@pytest.fixture(autouse=True)
def publication_environment(monkeypatch):
    for flag in FLAGS:
        monkeypatch.delenv(flag, raising=False)
    for name in (
        "services",
        "companies.profile",
        "companies.relationship_network",
        "companies.search",
        "core.db",
        "persons.service",
        "persons.search",
        "persons.discovery",
        "persons.professional_service",
    ):
        module = importlib.import_module("atlas." + name)
        monkeypatch.setattr(
            module,
            "engine",
            lambda: pytest.fail("Publication gate must run before database access"),
        )


def approve(monkeypatch, *, person=False, professional=False):
    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "true")
    monkeypatch.setenv("ATLAS_PUBLIC_LAUNCH_APPROVED", "true")
    if person:
        monkeypatch.setenv("ATLAS_PERSON_PUBLICATION_APPROVED", "true")
    if professional:
        monkeypatch.setenv("ATLAS_PROFESSIONAL_REUSE_APPROVED", "true")


@pytest.mark.parametrize("mode", [None, "", "false", " FALSE ", "0", "off", "no"])
def test_local_mode_needs_no_publication_approval(monkeypatch, mode):
    if mode is not None:
        monkeypatch.setenv("ATLAS_PUBLIC_MODE", mode)
    require_publication(person=True, professional=True)
    assert services.search_companies("")["items"] == []


@pytest.mark.parametrize("mode", ["true", " TRUE ", "1", "yes", "on"])
def test_public_mode_requires_explicit_launch_approval(monkeypatch, mode):
    monkeypatch.setenv("ATLAS_PUBLIC_MODE", mode)
    # Child approvals cannot bypass the launch decision.
    monkeypatch.setenv("ATLAS_PERSON_PUBLICATION_APPROVED", "true")
    monkeypatch.setenv("ATLAS_PROFESSIONAL_REUSE_APPROVED", "true")
    with pytest.raises(PublicationUnavailable) as error:
        require_publication(professional=True)
    assert error.value.reason == "public_launch"


@pytest.mark.parametrize("mode", ["tru", "production", "disabled?"])
def test_malformed_public_mode_fails_closed(monkeypatch, mode):
    monkeypatch.setenv("ATLAS_PUBLIC_MODE", mode)
    with pytest.raises(PublicationUnavailable) as error:
        services.search_companies("")
    assert error.value.reason == "public_mode_configuration"


@pytest.mark.parametrize("approval", ["", "false", "1", "yes", "approved"])
def test_approval_values_must_explicitly_be_true(monkeypatch, approval):
    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "true")
    monkeypatch.setenv("ATLAS_PUBLIC_LAUNCH_APPROVED", approval)
    with pytest.raises(PublicationUnavailable) as error:
        require_publication()
    assert error.value.reason == "public_launch"


def test_decisions_are_checked_each_call_and_can_be_revoked(monkeypatch):
    approve(monkeypatch)
    with pytest.raises(PublicationUnavailable) as error:
        require_publication(professional=True)
    assert error.value.reason == "person_publication"
    monkeypatch.setenv("ATLAS_PERSON_PUBLICATION_APPROVED", " TRUE ")
    with pytest.raises(PublicationUnavailable) as error:
        require_publication(professional=True)
    assert error.value.reason == "professional_reuse"
    monkeypatch.setenv("ATLAS_PROFESSIONAL_REUSE_APPROVED", "true")
    require_publication(professional=True)
    monkeypatch.delenv("ATLAS_PERSON_PUBLICATION_APPROVED")
    with pytest.raises(PublicationUnavailable) as error:
        require_publication(professional=True)
    assert error.value.reason == "person_publication"
    monkeypatch.delenv("ATLAS_PUBLIC_LAUNCH_APPROVED")
    with pytest.raises(PublicationUnavailable) as error:
        require_publication()
    assert error.value.reason == "public_launch"


@pytest.mark.parametrize("name,args", ALL_SERVICES)
def test_all_shared_services_deny_unapproved_public_launch_before_database(monkeypatch, name, args):
    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "true")
    with pytest.raises(PublicationUnavailable) as error:
        getattr(services, name)(*args)
    assert error.value.reason == "public_launch"
    assert "Sensitive query" not in str(error.value)
    assert "40003900010" not in str(error.value)


@pytest.mark.parametrize("name,args", (*PERSON_SERVICES, *PROFESSIONAL_SERVICES))
def test_person_approval_is_required_for_whole_mixed_responses(monkeypatch, name, args):
    approve(monkeypatch, professional=True)
    with pytest.raises(PublicationUnavailable) as error:
        getattr(services, name)(*args)
    assert error.value.reason == "person_publication"


@pytest.mark.parametrize("name,args", PROFESSIONAL_SERVICES)
def test_professional_approval_is_additional_to_person_approval(monkeypatch, name, args):
    approve(monkeypatch, person=True)
    with pytest.raises(PublicationUnavailable) as error:
        getattr(services, name)(*args)
    assert error.value.reason == "professional_reuse"


def test_corporate_and_ur_only_search_do_not_require_professional_approval(monkeypatch):
    approve(monkeypatch)
    assert services.search_companies("")["items"] == []
    with pytest.raises(PublicationUnavailable):
        services.search_people("")
    monkeypatch.setenv("ATLAS_PERSON_PUBLICATION_APPROVED", "true")
    assert services.search_people("")["items"] == []


@pytest.mark.parametrize("person", [False, True])
@pytest.mark.parametrize("name,args", (ALL_SERVICES[0], *COMPANY_SERVICES))
def test_company_services_proceed_after_launch_approval_with_or_without_person_approval(
    monkeypatch, name, args, person
):
    approve(monkeypatch, person=person)

    class DataAccessReached(Exception):
        pass

    database = Mock(side_effect=DataAccessReached)
    monkeypatch.setattr(sys.modules[getattr(services, name).__module__], "engine", database)
    with pytest.raises(DataAccessReached):
        getattr(services, name)(*args)
    database.assert_called_once_with()


@pytest.mark.parametrize("public_mode", [False, True])
@pytest.mark.parametrize("name,alias,args", ALIASES)
def test_wrapped_aliases_preserve_delegation_after_approval(
    monkeypatch, public_mode, name, alias, args
):
    if public_mode:
        approve(monkeypatch, person=True, professional=True)
    result = {"source_result": True}
    delegated = Mock(return_value=result)
    monkeypatch.setattr(services, alias, delegated)
    assert getattr(services, name)(*args) is result
    delegated.assert_called_once_with(*args)


API_CALLS = (
    ("companies.api", "search", {"q": "query", "limit": 20, "offset": 0}),
    ("companies.api", "overview", {"registration_number": "40003900010"}),
    ("companies.api", "relationships", {"registration_number": "40003900010", "depth": 4}),
    ("companies.api", "financial_export", {"registration_number": "40003900010"}),
    ("persons.api", "people_search", {"q": "query", "limit": 20, "offset": 0}),
    ("persons.api", "person_directory", {"q": "query", "limit": 20, "offset": 0}),
    (
        "persons.api",
        "person_overview",
        {
            "reference": "officers:40003900010:example",
            "limit": 20,
            "offset": 0,
            "candidate_offset": 0,
        },
    ),
    ("persons.professional_api", "professionals", {"q": "query", "limit": 20, "offset": 0}),
    (
        "persons.professional_api",
        "professional",
        {
            "reference": "bis:specialist:example",
            "limit": 50,
            "affiliation_offset": 0,
            "credential_offset": 0,
            "history_offset": 0,
        },
    ),
    (
        "persons.professional_api",
        "person_professionals",
        {"reference": "officers:40003900010:example", "limit": 20, "offset": 0},
    ),
)


@pytest.mark.parametrize("module,name,kwargs", API_CALLS)
def test_rest_entry_functions_use_shared_publication_gate(monkeypatch, module, name, kwargs):
    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "true")
    # Invoke the actual endpoint functions; HTTP exception rendering is separate.
    with pytest.raises(PublicationUnavailable):
        getattr(importlib.import_module("atlas." + module), name)(**kwargs)


MCP_CALLS = (
    ("search_companies", ("query", 10)),
    ("get_company", ("40003900010",)),
    ("get_company_relationships", ("40003900010", 4)),
    ("search_people", ("query", 20, 0)),
    ("search_person_directory", ("query", 20, 0)),
    ("get_person_overview", ("officers:40003900010:example", 20, 0, 0)),
    ("search_professionals", ("query", 20, 0)),
    ("get_professional_overview", ("bis:specialist:example", 50, 0, 0, 0)),
    ("get_person_professional_matches", ("officers:40003900010:example", 20, 0)),
)


@pytest.mark.parametrize("name,args", MCP_CALLS)
def test_mcp_entry_functions_cannot_bypass_shared_publication_gate(monkeypatch, name, args):
    pytest.importorskip("mcp")
    from atlas import mcp_server

    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "true")
    with pytest.raises(PublicationUnavailable):
        getattr(mcp_server, name)(*args)
