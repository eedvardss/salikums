import copy
import csv
import io
import json
import os
import uuid
from datetime import UTC, date, datetime

import psycopg
import pytest
from psycopg import sql

from atlas.core.db import psycopg_url
from atlas.persons import professional_importer as importer


def sample_feeds():
    rows = {
        "specialists": {
            "Vards": "Anna",
            "Uzvards": "Paraudziņa",
            "Sertifikata_numurs": "3-100",
            "Sertifikata_pieskirsanas_datums": "2020-01-01",
            "Sertifikata_aktualais_statuss": "Aktīvs",
            "Darbibas_sferas_numurs": "3-100-A",
            "Darbibas_sferas_jomas_nosaukums": "Ēku projektēšana",
            "Darbibas_sferas_pieskirsanas_datums": "2020-02-01",
            "Sferas_aktualais_statuss": "Aktīvs",
            "Aktualas_atbildigas_sertificesanas_institucijas_nosaukums": "Sertificētājs",
            "Aktualas_atbildigas_sertificesanas_institucijas_registracijas_numurs": "40000000001",
        },
        "specialist_employment": {
            "Buvspecialista_vards": "Anna",
            "Buvspecialista_uzvards": "Paraudziņa",
            "Buvspecialista_sertifikata_numurs": "3-100",
            "Buvkomersanta_nosaukums": "Darba devējs",
            "Buvkomersanta_mitnes_valsts": "LV",
            "Buvkomersanta_registracijas_numurs_mitnes_valsti": "40103900008",
            "Buvspecialista_darbibas_sferas_numurs": "3-100-A",
            "Buvspecialista_darbibas_sferas_jomas_nosaukums": "Ēku projektēšana",
            "Datums_no_kura_ir_nodarbinats": "2021-03-01",
        },
        "specialist_history": {
            "Buvspecialista_vards": "Anna",
            "Buvspecialista_uzvards": "Paraudziņa",
            "Sertifikata_numurs": "3-100",
            "Veids": "Sertifikāts",
            "Statuss": "Aktīvs",
            "Statusa_uzstadisanas_datums": "2020-01-01",
        },
        "inspectors": {
            "Registracijas_numurs": "7",
            "Vards": "Jānis",
            "Uzvards": "Testiņš",
            "Statuss": "Aktīvs",
            "Registrets": "2019-02-01",
        },
        "inspector_employment": {
            "Registracijas_numurs": "7",
            "Vards": "Jānis",
            "Uzvards": "Testiņš",
            "Iestades_registracijas_numurs": "40900000001",
            "Iestades_nosaukums": "Būvvalde",
            "Datums_no": "2019-02-01",
        },
        "energy_experts": {
            "Vards": "Ilze",
            "Uzvards": "Paraugliepa",
            "Sertifikata_numurs": "EA3-0001",
            "Sertifikata_pieskirsanas_datums": "2022-01-01",
            "Sertifikata_aktualais_statuss": "Aktīvs",
            "Kompetences_jomas": "Ēkas energosertificēšana;Ēkas pagaidu energosertificēšana",
        },
        "energy_history": {
            "Buvspecialista_vards": "Ilze",
            "Buvspecialista_uzvards": "Paraugliepa",
            "Sertifikata_numurs": "EA3-0001",
            "Statuss": "Aktīvs",
            "Statusa_uzstadisanas_datums": "2022-01-01",
        },
    }
    result = {}
    for key, row in rows.items():
        slug, resource_id = importer.FEEDS[key]
        result[key] = {
            "rows": [{field: row.get(field) for field in importer.FIELDS[key]}],
            "source_slug": slug,
            "resource_id": resource_id,
            "title": key,
            "source_url": f"https://data.gov.lv/dati/dataset/{slug}/resource/{resource_id}/download/current.csv",
            "source_updated_at": datetime(2026, 9, 23, tzinfo=UTC),
            "acquired_at": datetime(2026, 9, 23, 12, tzinfo=UTC),
            "row_count": 1,
            "license": "CC0-1.0",
        }
    return result


def test_professional_profiles_and_explicit_employers_are_source_anchored():
    feeds = sample_feeds()
    snapshot = importer.normalize_feeds(feeds)
    profiles = {r["reference"]: r for r in snapshot["professional_profiles"]}
    assert set(profiles) == {"bis:specialist:3-100", "bis:inspector:7", "bis:energy:EA3-0001"}
    assert profiles["bis:specialist:3-100"]["name"] == "Anna Paraudziņa"
    assert profiles["bis:specialist:3-100"]["search_key"] == "anna paraudzina"
    assert profiles["bis:specialist:3-100"]["name_keys"] == ["anna paraudziņa", "paraudziņa anna"]
    assert profiles["bis:inspector:7"]["kind"] == "construction_inspector"
    assert profiles["bis:inspector:7"]["issued_on"] == date(2019, 2, 1)
    assert len(snapshot["professional_credentials"]) == 3  # Both energy scopes retained.
    affiliations = snapshot["professional_affiliations"]
    assert affiliations[0]["company_registration_number"] == "40103900008"
    assert affiliations[1]["profile_reference"] == "bis:inspector:7"
    assert affiliations[1]["company_registration_number"] == "40900000001"
    assert all(
        r["acquired_at"] and r["source_url"] for key in importer.COLUMNS for r in snapshot[key]
    )


def test_duplicate_certificate_names_and_multiple_certificates_never_merge_people():
    feeds = sample_feeds()
    source = feeds["specialists"]["rows"]
    source.append({**source[0], "Vards": "Ilze", "Uzvards": "Testiņa"})
    source.append({**source[0], "Sertifikata_numurs": "3-200"})
    snapshot = importer.normalize_feeds(feeds)
    specialists = [
        p for p in snapshot["professional_profiles"] if p["kind"] == "construction_specialist"
    ]
    assert len(specialists) == 3
    assert len({p["reference"] for p in specialists}) == 3
    anna_original = next(
        p for p in specialists if p["source_id"] == "3-100" and p["given_name"] == "Anna"
    )
    assert anna_original["reference"].startswith("bis:specialist:3-100:")
    assert (
        snapshot["professional_affiliations"][0]["profile_reference"] == anna_original["reference"]
    )
    assert (
        snapshot["professional_status_history"][0]["profile_reference"]
        == anna_original["reference"]
    )
    assert snapshot["diagnostics"]["ambiguous_certificate_numbers"] == 1


def test_all_scopes_preserved_and_conflicting_status_not_guessed():
    feeds = sample_feeds()
    row = feeds["specialists"]["rows"][0]
    feeds["specialists"]["rows"].append(
        {**row, "Darbibas_sferas_numurs": "3-100-B", "Sertifikata_aktualais_statuss": "Apturēts"}
    )
    snapshot = importer.normalize_feeds(feeds)
    profile = snapshot["professional_profiles"][0]
    assert profile["status"] is None
    credentials = [
        r
        for r in snapshot["professional_credentials"]
        if r["profile_reference"] == profile["reference"]
    ]
    assert len(credentials) == 2
    assert {c["certificate_status"] for c in credentials} == {"Aktīvs", "Apturēts"}


def test_allowlist_discards_private_fields_and_disciplinary_prose():
    feed = sample_feeds()["specialist_history"]["rows"][0]
    unsafe = {
        **feed,
        "Pamatojums": "PRIVATE",
        "Lemuma_veids": "PRIVATE",
        "birth_date": "PRIVATE",
        "email": "PRIVATE",
    }
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=list(unsafe))
    writer.writeheader()
    writer.writerow(unsafe)
    rows = importer.parse_csv("specialist_history", output.getvalue().encode("utf-8-sig"))
    assert "PRIVATE" not in str(rows)
    assert set(rows[0]) == set(importer.FIELDS["specialist_history"])
    feeds = sample_feeds()
    feeds["specialist_history"]["rows"] = [unsafe]
    snapshot = importer.normalize_feeds(feeds)
    assert "PRIVATE" not in str(snapshot)
    assert all(
        set(r) == set(importer.COLUMNS[key]) for key in importer.COLUMNS for r in snapshot[key]
    )


def test_country_and_legal_number_validation_do_not_use_bis_register_number():
    feeds = sample_feeds()
    employment = feeds["specialist_employment"]["rows"][0]
    employment["Buvkomersanta_mitnes_valsts"] = "LT"
    employment["Buvkomersanta_registracijas_numurs_registra"] = "99999999999"
    record = importer.normalize_feeds(feeds)["professional_affiliations"][0]
    assert record["employer_registration_number"] == "40103900008"
    assert record["company_registration_number"] is None
    employment["Buvkomersanta_mitnes_valsts"] = "LV"
    employment["Buvkomersanta_registracijas_numurs_mitnes_valsti"] = "0146-R"
    assert (
        importer.normalize_feeds(feeds)["professional_affiliations"][0][
            "company_registration_number"
        ]
        is None
    )


def test_unsafe_certificate_characters_encoded_and_unpublished_drafts_excluded():
    feeds = sample_feeds()
    feeds["specialists"]["rows"][0]["Sertifikata_numurs"] = "50-1668/ŪK"
    feeds["specialist_employment"]["rows"][0]["Buvspecialista_sertifikata_numurs"] = "50-1668/ŪK"
    feeds["specialist_history"]["rows"][0]["Sertifikata_numurs"] = "50-1668/ŪK"
    feeds["energy_experts"]["rows"].append(
        {
            **feeds["energy_experts"]["rows"][0],
            "Sertifikata_numurs": None,
            "Sertifikata_aktualais_statuss": "Sagatave",
        }
    )
    snapshot = importer.normalize_feeds(feeds)
    profile = snapshot["professional_profiles"][0]
    assert profile["source_id"] == "50-1668/ŪK"
    assert (
        profile["reference"].startswith("bis:specialist:encoded:")
        and "/" not in profile["reference"]
    )
    assert (
        len(snapshot["professional_profiles"]) == 3
        and snapshot["diagnostics"]["excluded_draft_rows"] == 1
    )


@pytest.mark.parametrize("value", ["010190-12345", "01019012345", "32000012345", "10000000002"])
def test_personal_code_shaped_employer_numbers_are_not_published(value):
    feeds = sample_feeds()
    feeds["specialist_employment"]["rows"][0][
        "Buvkomersanta_registracijas_numurs_mitnes_valsti"
    ] = value
    feeds["inspector_employment"]["rows"][0]["Iestades_registracijas_numurs"] = value
    affiliations = importer.normalize_feeds(feeds)["professional_affiliations"]
    assert all(row["employer_registration_number"] is None for row in affiliations)
    assert all(row["company_registration_number"] is None for row in affiliations)
    assert all(row["employer_name"] for row in affiliations)
    assert value not in str(affiliations)


def test_incomplete_schema_invalid_dates_and_missing_feeds_fail_closed():
    with pytest.raises(ValueError, match="schema changed"):
        importer.parse_csv("inspectors", b"Vards,Uzvards\nAnna,Paraudzina\n")
    with pytest.raises(ValueError, match="seven"):
        importer.normalize_feeds({})
    feeds = sample_feeds()
    feeds["inspectors"]["rows"][0]["Registrets"] = "not-a-date"
    with pytest.raises(ValueError, match="date"):
        importer.normalize_feeds(feeds)
    with pytest.raises(ValueError, match="host"):
        importer.read_url("https://example.com/private")


def test_failed_download_never_starts_database_publication(monkeypatch):
    def fail_fetch(url):
        raise OSError("Source offline")

    def no_database(*args, **kwargs):
        pytest.fail("Must finish every download before opening publication connection")

    monkeypatch.setattr(importer.psycopg, "connect", no_database)
    with pytest.raises(OSError, match="offline"):
        importer.import_professionals(fail_fetch)


def test_current_pinned_resource_selected_not_archived_resource():
    samples = sample_feeds()
    calls = []

    def fetch(url):
        calls.append(url)
        if "/package_show?" in url:
            slug = url.split("id=")[1]
            key = next(k for k, v in importer.FEEDS.items() if v[0] == slug)
            resource_id = importer.FEEDS[key][1]
            return json.dumps(
                {
                    "success": True,
                    "result": {
                        "title": key,
                        "organization": {"name": "buvniecibas-valsts-kontroles-birojs"},
                        "license_id": "CC0-1.0",
                        "resources": [
                            {
                                "id": "archive",
                                "format": "CSV",
                                "url": "https://data.gov.lv/old.csv",
                            },
                            {
                                "id": resource_id,
                                "format": "CSV",
                                "url": "https://data.gov.lv/" + key,
                                "last_modified": "2026-09-23T01:00:00",
                            },
                        ],
                    },
                }
            ).encode()
        key = url.rsplit("/", 1)[1]
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=importer.FIELDS[key])
        writer.writeheader()
        writer.writerows(samples[key]["rows"])
        return output.getvalue().encode()

    feeds = importer.fetch_feeds(fetch)
    assert set(feeds) == set(importer.FEEDS)
    assert not any(url.endswith("old.csv") for url in calls)
    assert all(feed["source_updated_at"].tzinfo == UTC for feed in feeds.values())


@pytest.mark.skipif(not os.environ.get("ATLAS_INTEGRATION"), reason="Requires local PostgreSQL")
def test_atomic_idempotent_publication_and_failed_child_preserve_old_snapshot():
    schema = "test_professional_" + uuid.uuid4().hex
    snapshot = importer.normalize_feeds(sample_feeds())
    with psycopg.connect(psycopg_url(), autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            first = importer.publish_snapshot(conn, snapshot, schema)
            second = importer.publish_snapshot(conn, snapshot, schema)
            assert first == second
            before = conn.execute(
                sql.SQL("SELECT reference,name FROM {} ORDER BY reference").format(
                    sql.Identifier(schema, "professional_profiles")
                )
            ).fetchall()
            assert len(before) == 3
            broken = copy.deepcopy(snapshot)
            broken["professional_profiles"][0]["name"] = "MUST ROLL BACK"
            broken["professional_affiliations"][0]["profile_reference"] = "missing-parent"
            with pytest.raises(ValueError, match="outside snapshot"):
                importer.publish_snapshot(conn, broken, schema)
            after = conn.execute(
                sql.SQL("SELECT reference,name FROM {} ORDER BY reference").format(
                    sql.Identifier(schema, "professional_profiles")
                )
            ).fetchall()
            assert before == after
            for table, count in first.items():
                assert (
                    conn.execute(
                        sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(schema, table))
                    ).fetchone()[0]
                    == count
                )
        finally:
            conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


@pytest.mark.skipif(not os.environ.get("ATLAS_INTEGRATION"), reason="Requires local PostgreSQL")
@pytest.mark.parametrize(
    "namespace,kind,slug",
    [
        ("lmb:surveyor:", "surveyor", "lmb_certified_surveyors"),
        ("lad:livestock:", "livestock_specialist", "lopkopiba-sertificeto-personu-sarakstss"),
    ],
)
def test_source_refresh_preserves_other_registers_and_failed_refresh_is_atomic(
    namespace, kind, slug
):
    schema = "test_professional_" + uuid.uuid4().hex
    bis = importer.normalize_feeds(sample_feeds())
    lmb = {key: [] for key in importer.COLUMNS}
    profile = {**bis["professional_profiles"][0], "reference": namespace + "7", "kind": kind}
    lmb["professional_profiles"] = [profile]
    lmb["professional_credentials"] = [
        {
            **bis["professional_credentials"][0],
            "id": "lmb:test:credential",
            "profile_reference": profile["reference"],
        }
    ]
    lmb["professional_sources"] = [{**bis["professional_sources"][0], "source_slug": slug}]
    with psycopg.connect(psycopg_url(), autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            importer.publish_snapshot(conn, bis, schema)
            importer.publish_source_snapshot(conn, lmb, (namespace,), schema)
            importer.publish_snapshot(conn, bis, schema)
            total = lambda: conn.execute(
                sql.SQL("SELECT count(*) FROM {}").format(
                    sql.Identifier(schema, "professional_profiles")
                )
            ).fetchone()[0]
            assert total() == 4
            importer.publish_source_snapshot(conn, lmb, (namespace,), schema)
            assert total() == 4
            broken = copy.deepcopy(lmb)
            broken["professional_profiles"][0]["name"] = None
            with pytest.raises(psycopg.errors.NotNullViolation):
                importer.publish_source_snapshot(conn, broken, (namespace,), schema)
            assert total() == 4
            name = conn.execute(
                sql.SQL("SELECT name FROM {} WHERE reference=%s").format(
                    sql.Identifier(schema, "professional_profiles")
                ),
                (profile["reference"],),
            ).fetchone()[0]
            assert name == profile["name"]
            with pytest.raises(ValueError, match="namespace"):
                importer.publish_source_snapshot(conn, bis, (namespace,), schema)
            with pytest.raises(ValueError, match="namespace"):
                importer.publish_source_snapshot(conn, lmb, ("bis:", "lmb:surveyor:"), schema)
            assert total() == 4
            with pytest.raises(ValueError, match="Empty"):
                importer.publish_source_snapshot(
                    conn, {key: [] for key in importer.COLUMNS}, (namespace,), schema
                )
        finally:
            conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


@pytest.mark.parametrize("value", ["2028-02-30", "2026-13-01"])
def test_impossible_source_dates_get_the_source_error(value):
    with pytest.raises(ValueError, match="Invalid professional source date"):
        importer.source_date(value)
