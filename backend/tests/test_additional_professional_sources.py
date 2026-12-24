from datetime import UTC, date, datetime
from html import escape

import pytest

from atlas.persons import additional_professional_sources as sources
from atlas.persons.professional_importer import COLUMNS


def fixture_html(people=None):
    people = people or [
        {
            "id": "42",
            "first": "ANNA MARĪJA",
            "last": "PARAUDZIŅA-TESTIŅA",
            "firms": 'SIA "Pirmais, otrais", PAŠNODARBINĀTA PERSONA, PARAUGU PAŠVALDĪBA',
            "numbers": "40103900008, personas kods, 90009900001",
        }
    ]
    certificates = [
        ("AA0001", "pills-land_survey", "Aktīvs"),
        ("AB0002", "pills-cadastral_survey", "Apturēts"),
        ("AC0003", "pills-geodesy", "Anulēts"),
    ]

    def badge(number, status):
        if status == "Aktīvs":
            return f'<span class="certificate-normal">{number}</span>'
        return f'<span class="certificate-invalid badge" title="{status}">{number}</span>'

    tables = []
    for panel in ["pills-all", *sources.SCOPES]:
        headers = sources.HEADERS if panel == "pills-all" else sources.DETAIL_HEADERS
        rows = []
        for person in people:
            selected = (
                certificates if panel == "pills-all" else [c for c in certificates if c[1] == panel]
            )
            cert_cell = "".join(badge(number, status) for number, _, status in selected)
            cells = [escape(person["first"]), escape(person["last"]), cert_cell]
            if panel != "pills-all":
                cells.append("2028-12-31")
            cells += [escape(person["firms"]), escape(person["numbers"]), "Latvija"]
            rows.append(
                f'<tr data-certified_people_id="{person["id"]}">'
                + "".join(f"<td>{value}</td>" for value in cells)
                + "</tr>"
            )
        tables.append(
            f'<div id="{panel}"><div><table><thead><tr>'
            + "".join(f"<th>{h}</th>" for h in headers)
            + "</tr></thead><tbody>"
            + "".join(rows)
            + "</tbody></table></div></div>"
        )
    return (
        "<html><body><div>PRIVATE PHONE ADDRESS</div>" + "".join(tables) + "</body></html>"
    ).encode()


def test_source_identity_certificates_affiliations_and_exact_contract():
    rows = sources.parse_lmb(fixture_html())
    acquired = datetime(2026, 9, 23, tzinfo=UTC)
    snapshot = sources.normalize_lmb(rows, acquired)
    assert len(snapshot["professional_profiles"]) == 1
    profile = snapshot["professional_profiles"][0]
    assert profile["reference"] == "lmb:surveyor:42"
    assert profile["name"] == "Anna Marīja Paraudziņa-Testiņa"
    assert profile["status"] is None  # Mixed certificate states are not one status.
    assert profile["source_updated_at"] is None and profile["acquired_at"] == acquired
    assert {r["scope_number"] for r in snapshot["professional_credentials"]} == {
        "AA0001",
        "AB0002",
        "AC0003",
    }
    assert all(r["valid_until"] == date(2028, 12, 31) for r in snapshot["professional_credentials"])
    assert {r["company_registration_number"] for r in snapshot["professional_affiliations"]} == {
        "40103900008",
        "90009900001",
    }
    assert (
        len(snapshot["professional_affiliations"]) == 2
    )  # Same employers across three scopes deduplicated.
    assert snapshot["professional_affiliations"][0]["employer_name"] == 'SIA "Pirmais, otrais"'
    assert all(
        r["scope"] == "Reģistrā norādītais komersants"
        for r in snapshot["professional_affiliations"]
    )
    assert snapshot["professional_status_history"] == []
    assert "PRIVATE" not in str(snapshot) and "personas kods" not in str(snapshot)
    assert snapshot["professional_sources"][0]["license"] != "CC0-1.0"
    assert all(set(row) == set(COLUMNS[table]) for table in COLUMNS for row in snapshot[table])


def test_source_id_collisions_are_separated_without_name_only_merging():
    base = {
        "id": "42",
        "first": "ANNA",
        "last": "PARAUDZIŅA",
        "firms": 'SIA "Firma"',
        "numbers": "40103900008",
    }
    people = [base, {**base, "first": "LĪGA"}, {**base, "id": "43"}]
    snapshot = sources.normalize_lmb(sources.parse_lmb(fixture_html(people)))
    refs = [p["reference"] for p in snapshot["professional_profiles"]]
    assert len(refs) == len(set(refs)) == 3
    assert len([ref for ref in refs if ref.startswith("lmb:surveyor:42:")]) == 2
    assert "lmb:surveyor:43" in refs
    assert snapshot["diagnostics"]["ambiguous_source_ids"] == 1


@pytest.mark.parametrize(
    "number",
    [
        "010190-12345",
        "01019012345",
        "32000012345",
        "personas kods",
        "01234567890",
        "https://private.test",
    ],
)
def test_noncorporate_and_personal_identifiers_never_persist(number):
    person = {
        "id": "42",
        "first": "ANNA",
        "last": "PARAUDZIŅA",
        "firms": "Privātprakse",
        "numbers": number,
    }
    snapshot = sources.normalize_lmb(sources.parse_lmb(fixture_html([person])))
    assert snapshot["professional_affiliations"] == []
    assert number not in str(snapshot)


def test_ambiguous_organization_lists_not_guessed_or_zip_truncated():
    person = {
        "id": "42",
        "first": "ANNA",
        "last": "PARAUDZIŅA",
        "firms": "Firma viens, Firma divi",
        "numbers": "40103900008",
    }
    snapshot = sources.normalize_lmb(sources.parse_lmb(fixture_html([person])))
    assert snapshot["professional_affiliations"] == []
    assert snapshot["professional_credentials"]


@pytest.mark.parametrize(
    "change",
    [
        lambda s: s.replace("Komersanta reģistrācijas nr.", "Registration"),
        lambda s: s.replace('data-certified_people_id="42"', 'data-certified_people_id=""', 1),
        lambda s: s.replace("2028-12-31", "2028-13-31", 1),
        lambda s: s.replace('title="Apturēts"', 'title="Unknown"'),
        lambda s: s.replace('class="certificate-normal"', 'class="plain"'),
        lambda s: s.replace("AB0002", "AB9999", 1),
        lambda s: s.replace("pills-geodesy", "unknown-panel"),
        lambda s: s[: s.rfind("</table>")],
    ],
)
def test_changed_or_incomplete_markup_fails_closed(change):
    with pytest.raises(ValueError):
        sources.parse_lmb(change(fixture_html().decode()).encode())


def test_repeated_publication_stable_ids_ignore_acquisition_time():
    rows = sources.parse_lmb(fixture_html())
    first = sources.normalize_lmb(rows, datetime(2026, 9, 23, tzinfo=UTC))
    second = sources.normalize_lmb(rows, datetime(2026, 9, 24, tzinfo=UTC))
    for table in ("professional_profiles", "professional_credentials", "professional_affiliations"):
        key = "reference" if table == "professional_profiles" else "id"
        assert [r[key] for r in first[table]] == [r[key] for r in second[table]]


def test_robots_gated_fetch_never_requests_lzra_registers():
    calls = []

    def fetch(url):
        calls.append(url)
        if url == "https://www.lmb.lv/robots.txt":
            return b"# No restrictions\n"
        if url == "https://lzra.lv/robots.txt":
            return b"user-agent: *\nAllow: /sakums/par-lzra/\nAllow: /$\nDisallow: /\n"
        assert url == sources.LMB_URL
        return fixture_html()

    snapshot = sources.fetch_additional_snapshot(("lmb", "lzra"), fetch)
    assert len(snapshot["professional_profiles"]) == 1
    assert calls == ["https://www.lmb.lv/robots.txt", sources.LMB_URL, "https://lzra.lv/robots.txt"]
    assert snapshot["diagnostics"]["source_access"][1]["status"] == "blocked_by_robots"
    assert [s["source_slug"] for s in snapshot["professional_sources"]] == [
        "lmb_certified_surveyors"
    ]


def test_all_blocked_has_no_empty_replacement_source():
    snapshot = sources.fetch_additional_snapshot(
        ("lmb",), lambda url: b"User-agent: *\nDisallow: /\n"
    )
    assert all(snapshot[table] == [] for table in COLUMNS)


def test_unknown_or_unavailable_robots_is_not_permission():
    def offline(url):
        raise OSError("offline")

    with pytest.raises(sources.SourceAccessError, match="verify"):
        sources.fetch_additional_snapshot(fetch=offline)
    with pytest.raises(sources.SourceAccessError, match="robots"):
        sources.fetch_additional_snapshot(fetch=lambda url: b"<html>Login required</html>")


def test_lzra_policy_change_still_requires_parser_review():
    calls = []

    def fetch(url):
        calls.append(url)
        return b"User-agent: *\nAllow: /\n"

    snapshot = sources.fetch_additional_snapshot(("lzra",), fetch)
    assert calls == ["https://lzra.lv/robots.txt"]
    assert snapshot["diagnostics"]["source_access"][0]["status"] == "adapter_requires_review"
    assert snapshot["professional_sources"] == []


@pytest.mark.parametrize(
    "url",
    [
        "https://lzra.lv/zver_rev_registrs/anything/",
        "https://www.lmb.lv/private",
        "https://www.lmb.lv/sertificeto-personu-registrs?private=1",
        "http://www.lmb.lv/robots.txt",
        "https://evil.test/robots.txt",
        "https://user@www.lmb.lv/robots.txt",
    ],
)
def test_url_allowlist_rejects_before_network(url):
    with pytest.raises(sources.SourceAccessError):
        sources.read_public_url(url)


def test_redirect_handler_never_follows_cross_host_or_protected_redirect():
    assert (
        sources._NoRedirect().redirect_request(None, None, 302, "Found", {}, "https://private.test")
        is None
    )


def test_empty_duplicate_unknown_source_and_naive_timestamp_rejected():
    with pytest.raises(ValueError):
        sources.fetch_additional_snapshot(())
    with pytest.raises(ValueError):
        sources.fetch_additional_snapshot(("lmb", "lmb"))
    with pytest.raises(ValueError):
        sources.fetch_additional_snapshot(("unknown",))
    with pytest.raises(ValueError):
        sources.normalize_lmb(sources.parse_lmb(fixture_html()), datetime(2026, 9, 23))
