"""Official plan schema, publication projection and live pagination checks."""

import csv
import hashlib
import io
import os
from datetime import date
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from atlas.core.publication import PublicationUnavailable
from atlas.funding.projects import project_key
from atlas.procurement import opportunities as module
from atlas.procurement.api import router


def payload(rows):
    output = io.StringIO()
    writer = csv.DictWriter(
        output,
        fieldnames=[
            "ProjektaNumurs",
            "IepirkumaLigumaPrieksmets",
            "TiesiskaisRegulejums",
            "PlanotaIepirkumaProcedura",
            "IepirkumaProcedurasIzsludinasanasTermins",
            "future_private_field",
        ],
    )
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {
                "ProjektaNumurs": "1.2.3.4/26/A/001",
                "IepirkumaLigumaPrieksmets": "Datortehnikas iegāde",
                "TiesiskaisRegulejums": "Publisko iepirkumu likums",
                "PlanotaIepirkumaProcedura": "Atklāts konkurss",
                "IepirkumaProcedurasIzsludinasanasTermins": "31.12.2026",
                "future_private_field": "PRIVATE_SOURCE",
                **row,
            }
        )
    return output.getvalue().encode("utf-8-sig")


def test_plan_ids_preserve_identical_occurrences_without_inventing_unique_tenders():
    source = payload([{}, {}, {"IepirkumaLigumaPrieksmets": "Būvdarbi"}])
    rows = module.parse_rows(source)
    assert len(rows) == len({row["id"] for row in rows}) == 3
    assert rows == module.parse_rows(source)
    assert rows[0]["project_id"] == project_key("2127", "1.2.3.4/26/A/001")
    assert rows[0]["planned_on"] == "2026-12-31"
    assert [row["source_row"] for row in rows] == [1, 2, 3]
    assert "PRIVATE_SOURCE" not in repr(rows)
    assert "amount" not in rows[0]


def test_import_rejects_changed_schema_and_missing_project_or_subject():
    for source in [
        b"OtherColumn\nvalue\n",
        payload([]),
        payload([{"ProjektaNumurs": ""}]),
        payload([{"IepirkumaLigumaPrieksmets": ""}]),
    ]:
        with pytest.raises(ValueError):
            module.parse_rows(source)
    # Malformed dates reject an import; blank dates remain explicitly unknown.
    with pytest.raises(ValueError):
        module.parse_rows(payload([{"IepirkumaProcedurasIzsludinasanasTermins": "31.02.2026"}]))
    rows = module.parse_rows(payload([{"IepirkumaProcedurasIzsludinasanasTermins": ""}]))
    assert rows[0]["planned_on"] is None


def test_source_identity_licence_and_hash_fail_before_opening_database(tmp_path):
    source = payload([{}])
    path = tmp_path / "source.csv"
    path.write_bytes(source)
    valid = {
        "id": module.RESOURCE_ID,
        "license_id": "CC0-1.0",
        "content_sha256": hashlib.sha256(source).hexdigest(),
        "observed_at": "2026-09-30T12:00:00+00:00",
    }
    with patch.object(module.psycopg, "connect") as db:
        for change in [
            {"id": "other"},
            {"license_id": "unknown"},
            {"content_sha256": "other"},
            {"observed_at": "2026-09-30T12:00:00"},
        ]:
            with pytest.raises(ValueError):
                module.import_plans(path, {**valid, **change})
        db.assert_not_called()


def test_public_projection_labels_plan_dates_and_specific_match_reason():
    row = {
        **module.parse_rows(payload([{}]))[0],
        "planned_on": date(2026, 12, 31),
        "project_data": None,
    }
    future = module.present(row, "2026-09-30", terms=["datortehnikas"])
    assert future["date_state"] == "upcoming"
    assert future["kind"] == "planned"
    assert future["match_reason"] == "Atslēgvārdi iepirkuma priekšmetā"
    assert future["project"] is None
    assert "deadline" not in future and "amount" not in future
    assert module.present(row, "2027-01-01")["date_state"] == "date_passed"
    row["planned_on"] = None
    assert module.present(row, "2026-09-30")["date_state"] == "undated"
    contextual = module.present(row, "2026-09-30", company="40000000001", terms=["recipient"])
    assert "saņēmējs vai partneris" in contextual["match_reason"]
    assert "projekta vai saņēmēja" in contextual["match_reason"]


def test_invalid_context_is_rejected_before_database_and_publication_is_first():
    with patch.object(module, "engine") as database:
        for kwargs in [
            {"period": "open"},
            {"company": "400"},
            {"company": "４０００００００００１"},
            {"project": "arbitrary"},
        ]:
            with pytest.raises(ValueError):
                module.search(**kwargs)
        database.assert_not_called()
    with (
        patch.dict(
            os.environ, {"ATLAS_PUBLIC_MODE": "true", "ATLAS_PUBLIC_LAUNCH_APPROVED": "false"}
        ),
        patch.object(module, "engine") as database,
    ):
        with pytest.raises(PublicationUnavailable):
            module.search(company="malformed")
        database.assert_not_called()


def test_router_validates_bounds_and_preserves_selected_context():
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)
    with patch.object(module, "search", return_value={"items": []}) as search:
        assert client.get("/api/v1/opportunities?offset=10001").status_code == 422
        assert client.get("/api/v1/opportunities?limit=0").status_code == 422
        search.assert_not_called()
        assert (
            client.get("/api/v1/opportunities?q=IT&company=40000000001&period=all").status_code
            == 200
        )
        search.assert_called_once_with("IT", "all", "40000000001", "", 20, 0)


@pytest.mark.skipif(
    os.getenv("ATLAS_INTEGRATION") != "1", reason="requires imported official CFLA plans"
)
def test_live_plan_pagination_and_future_date_boundary():
    first = module.search(limit=20, as_of="2026-09-30")
    second = module.search(limit=20, offset=20, as_of="2026-09-30")
    assert first["total"] >= 40
    assert not {item["id"] for item in first["items"]} & {item["id"] for item in second["items"]}
    assert all(item["planned_on"] >= first["as_of"] for item in first["items"] + second["items"])
    assert module.search(period="all", limit=1)["total"] > first["total"]
    assert not module.search(q="999_unmatched_%_\\", period="all")["items"]
    assert first["license_id"] in module.CC0_LICENSES
