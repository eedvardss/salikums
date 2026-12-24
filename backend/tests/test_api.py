import os

import pytest
from fastapi.testclient import TestClient

from atlas.api import app

client = TestClient(app)


def test_query_validation():
    assert client.get("/api/v1/companies?limit=1000").status_code == 422
    assert client.get("/api/v1/companies?q=" + ("a" * 201)).status_code == 422


def test_empty_search_does_not_require_database():
    assert client.get("/api/v1/companies?q=").json() == {
        "items": [],
        "total": 0,
        "limit": 20,
        "offset": 0,
        "match": "exact",
    }


def test_industry_and_address_routes_validate_before_data_access():
    assert (
        client.get("/api/v1/companies/40003900010/competitors?year=2025&scope=anything").status_code
        == 422
    )
    assert (
        client.get("/api/v1/companies/40003900010/competitors?year=2025&sort=anything").status_code
        == 422
    )
    assert (
        client.get("/api/v1/companies/40003900010/competitors?year=2025&offset=-1").status_code
        == 422
    )
    assert client.get("/api/v1/companies/invalid/competitors?year=2025").status_code == 422
    assert client.get("/api/v1/companies/invalid/address").status_code == 422
    assert client.get("/api/v1/companies/40003900010/address?limit=51").status_code == 422
    assert client.get("/api/v1/companies/40003900010/address?offset=-1").status_code == 422


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/companies?q=private-query",
        "/api/v1/companies/40003900010",
        "/api/v1/companies/40003900010/relationships?depth=4",
        "/api/v1/companies/40003900010/address",
        "/api/v1/companies/40003900010/competitors?year=2025",
        "/api/v1/sources",
        "/api/v1/discovery/options",
        "/api/v1/discovery",
        "/api/v1/funding",
        "/api/v1/funding/missing",
        "/api/v1/procurement?q=private-query",
        "/api/v1/people?q=private-query",
        "/api/v1/person-directory?q=private-query",
        "/api/v1/professionals?q=private-query",
    ],
)
def test_public_release_disabled_returns_unavailable_without_database(monkeypatch, path):
    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "true")
    monkeypatch.delenv("ATLAS_PUBLIC_LAUNCH_APPROVED", raising=False)
    response = client.get(path)
    assert response.status_code == 503
    assert response.headers["cache-control"] == "no-store"
    assert "private-query" not in response.text and "40003900010" not in response.text


# A company whose every role row belongs to ONE resolved natural person (name-mask group spanning other
# companies too), with an individual EUR report in whole euros, an active VAT row and a unique register name.
ONE_PERSON_COMPANY = """
WITH ev AS (
    SELECT company_number, min(resolved_ref) AS ref, count(*) AS roles
    FROM atlas_private.person_evidence GROUP BY company_number
    HAVING count(DISTINCT resolved_ref)=1 AND count(*)>=2 AND bool_and(match_method='name_mask'))
SELECT ev.company_number, ev.ref, ev.roles FROM ev
JOIN companies c ON c.registration_number=ev.company_number AND c.status='active'
WHERE (SELECT count(*) FROM source_records s WHERE s.company_number=ev.company_number
       AND s.table_name IN ('officers','members','stockholders','beneficial_owners'))=ev.roles
  AND (SELECT count(DISTINCT company_number) FROM atlas_private.person_evidence p WHERE p.resolved_ref=ev.ref)>=2
  AND EXISTS (SELECT 1 FROM financial_reports f WHERE f.company_number=ev.company_number
              AND f.metadata->>'source_type'='UGP' AND f.metadata->>'rounded_to_nearest'='ONES'
              AND f.metadata->>'currency'='EUR' AND f.income->>'net_turnover' IS NOT NULL)
  AND EXISTS (SELECT 1 FROM source_records v WHERE v.company_number=ev.company_number
              AND v.table_name='pdb_pvnmaksataji_odata' AND v.data->>'Aktivs'='ir')
  AND (SELECT count(*) FROM companies o WHERE o.search_name=c.search_name)=1
  AND c.name !~ '[%_\\\\]'
ORDER BY ev.company_number LIMIT 1"""


def one_person_company():
    from sqlalchemy import text

    from atlas.core.db import engine

    with engine().connect() as conn:
        reg, ref, roles = conn.execute(text(ONE_PERSON_COMPANY)).one()
        name = conn.execute(
            text("SELECT name FROM companies WHERE registration_number=:r"), {"r": reg}
        ).scalar_one()
        person = conn.execute(
            text(
                "SELECT min(display_name) FROM atlas_private.person_evidence WHERE resolved_ref=:ref"
            ),
            {"ref": ref},
        ).scalar_one()
        report = (
            conn.execute(
                text("""SELECT (metadata->>'year')::int AS year,(income->>'net_turnover')::numeric AS turnover,
            metadata->>'employees' AS employees FROM financial_reports WHERE company_number=:r
            AND metadata->>'source_type'='UGP' AND metadata->>'rounded_to_nearest'='ONES' AND metadata->>'currency'='EUR'
            AND income->>'net_turnover' IS NOT NULL ORDER BY (metadata->>'year')::int DESC LIMIT 1"""),
                {"r": reg},
            )
            .mappings()
            .one()
        )
    return {
        "reg": reg,
        "name": name,
        "ref": ref,
        "roles": roles,
        "person": person,
        "report": report,
    }


@pytest.mark.skipif(
    not os.environ.get("ATLAS_INTEGRATION"), reason="Requires imported local PostgreSQL snapshot"
)
def test_real_search_detail_graph_and_export():
    # Picked from the snapshot at run time: no real company or person is named in the test.
    pick = one_person_company()
    reg = pick["reg"]
    response = client.get("/api/v1/companies", params={"q": pick["name"]})
    assert response.status_code == 200
    assert (
        response.json()["items"][0]["registration_number"] == reg
    )  # a unique exact name ranks first
    assert client.get(f"/api/v1/companies?q={reg}").json()["items"][0]["registration_number"] == reg
    data = client.get(f"/api/v1/companies/{reg}").json()
    report = pick["report"]
    year = next(
        r
        for r in data["financials"]
        if r["year"] == report["year"] and r["type"] == "UGP" and r["currency"] == "EUR"
    )
    assert year["turnover"] == report["turnover"]
    assert year["employees"] == (
        int(float(report["employees"])) if report["employees"] is not None else None
    )
    years = [t["year"] for t in data["taxes"]]
    assert years == sorted(years, reverse=True)
    body = str(data)
    assert "birth_date" not in body and "latvian_identity_number" not in body
    graph = client.get(f"/api/v1/companies/{reg}/relationships").json()
    assert graph["edges"] and graph["nodes"]
    export = client.get(f"/api/v1/companies/{reg}/financials.csv")
    assert (
        export.status_code == 200
        and f'filename="{reg}-financials.csv"' in export.headers["content-disposition"]
    )
    assert export.text.count("\n") == 1 + len(
        data["financials"]
    )  # the CSV loader returns the profile's reports
    assert client.get("/api/v1/companies/00000000000/financials.csv").status_code == 404
    assert (
        client.get(f"/api/v1/companies/{reg}", headers={"Accept-Encoding": "gzip"}).headers[
            "content-encoding"
        ]
        == "gzip"
    )
    assert client.get("/api/v1/companies/00000000000").status_code == 404
    wildcard = client.get("/api/v1/companies?q=%25").json()
    assert all("%" in item["name"] for item in wildcard["items"])
    assert wildcard["total"] < 100
    assert data["vat"]["active"] is True
    # Every role row resolves to one person: one group holding every role, one person node in the graph.
    assert len(data["people"]["groups"]) == 1
    assert data["people"]["groups"][0]["name"] == pick["person"]
    assert len(data["people"]["groups"][0]["roles"]) == pick["roles"]
    assert [node["label"] for node in graph["nodes"] if node["type"] == "person"] == [
        pick["person"]
    ]


def test_company_subroutes_accept_every_stored_number_form_and_only_ascii_digits(monkeypatch):
    """9-digit register numbers (the register's older entries, e.g. 000900046) reach every
    company sub-route; digits of other scripts are refused before any data access (REG-8, REG-12)."""
    from atlas.companies import api as companies_api
    from atlas.companies import register_facts
    from atlas.funding import deminimis, lad_support
    from atlas.jobs import vacancies
    from atlas.registers import environment, licences

    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "false")
    seen = []
    for module, name in ((licences, 'company_licences'), (lad_support, 'company_support'),
                         (environment, 'company_environment'), (deminimis, 'company_aid'),
                         (register_facts, 'company_records'), (vacancies, 'company_vacancies')):  # fmt: skip
        monkeypatch.setattr(
            module,
            name,
            lambda number, *args: seen.append(number) or {"registration_number": number},
        )
    monkeypatch.setattr(
        companies_api, "get_company_address", lambda number, *args: seen.append(number) or {}
    )
    paths = ("licences", "rural-support", "environment", "state-aid", "records", "vacancies")
    for path in paths:
        assert client.get(f"/api/v1/companies/000900046/{path}").status_code == 200, path
        assert client.get(f"/api/v1/companies/{chr(0x664) * 11}/{path}").status_code == 422, path
    assert seen == ["000900046"] * len(paths)
    assert (
        client.get("/api/v1/companies/000900046/address").status_code == 200
    )  # validated in address_context
