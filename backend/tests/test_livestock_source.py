import io
import json
from datetime import UTC, datetime

import pytest
from openpyxl import Workbook

from atlas.persons.livestock_source import HEADERS, fetch_snapshot, parse_workbook

NOW = datetime(2026, 9, 23, tzinfo=UTC)
RESOURCE = {
    "id": "source-resource",
    "last_modified": "2025-03-11T10:38:51",
    "url": "https://data.gov.lv/dati/test.xlsx",
    "format": ".xlsx",
}


def book(rows, headers=HEADERS):
    w = Workbook()
    s = w.active
    s.append(headers)
    for r in rows:
        s.append(r)
    b = io.BytesIO()
    w.save(b)
    return b.getvalue()


def row(certificate="CERT-1", name="Testa Persona", scope="Darbība", expiry=datetime(2027, 1, 1)):
    return ["Novads", "Pagasts", certificate, name, scope, expiry]


def test_certificates_activities_and_namesakes_preserve_source_scope():
    body = book(
        [
            row(),
            row(),
            row(scope="Otra darbība"),
            row(name="Cita Persona"),
            row(certificate="CERT-2"),
        ]
    )
    s = parse_workbook(body, RESOURCE, NOW)
    assert len(s["professional_profiles"]) == 3 and len(s["professional_credentials"]) == 4
    assert s["professional_sources"][0]["row_count"] == 5
    assert s["professional_affiliations"] == []
    assert all(p["status"] == "Datu kopija no 11.03.2025." for p in s["professional_profiles"])
    assert all(p["issued_on"] is None and p["ended_on"] is None for p in s["professional_profiles"])
    assert "Novads" not in str(s) and "Pagasts" not in str(s)
    assert {p["reference"] for p in s["professional_profiles"]} == {
        p["reference"] for p in parse_workbook(body, RESOURCE, NOW)["professional_profiles"]
    }


@pytest.mark.parametrize(
    "rows,headers",
    [
        ([], HEADERS),
        ([row()], ("Unexpected",)),
        ([row(expiry=None)], HEADERS),
        ([row(certificate="010190-12345")], HEADERS),
        ([row(name="")], HEADERS),
    ],
)
def test_malformed_or_empty_snapshot_fails_closed(rows, headers):
    with pytest.raises(ValueError):
        parse_workbook(book(rows, headers), RESOURCE, NOW)


def test_latest_resource_is_selected_from_catalogue_without_pinning_a_person_or_file():
    newer = {
        **RESOURCE,
        "id": "new-resource",
        "url": "https://data.gov.lv/dati/new.xlsx",
        "last_modified": "2026-02-01T00:00:00",
    }
    calls = []

    def read(url, maximum):
        calls.append(url)
        if "package_show" in url:
            return json.dumps(
                {
                    "success": True,
                    "result": {"license_id": "CC0-1.0", "resources": [RESOURCE, newer]},
                }
            ).encode()
        assert url == newer["url"]
        return book([row()])

    s = fetch_snapshot(read, NOW)
    assert s["professional_sources"][0]["resource_id"] == "new-resource"
    assert len(calls) == 2


def test_changed_licence_stops_before_file_fetch():
    def read(url, maximum):
        assert "package_show" in url
        return json.dumps({"success": True, "result": {"license_id": "restricted"}}).encode()

    with pytest.raises(ValueError, match="licence"):
        fetch_snapshot(read, NOW)
