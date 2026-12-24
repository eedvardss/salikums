import copy
import json
import os
from datetime import UTC, datetime

import pytest

from atlas.registers import ip_rights, lrpv_ip
from atlas.registers.ip_rights import IpSnapshotError, publish, validate_snapshot
from atlas.registers.lrpv_ip import match_owner, owner_key, parse_file

NOW = datetime(2026, 10, 9, 12, tzinfo=UTC)

TRADEMARKS = """<TradeMarks>
<TradeMark><Id>2</Id><ApplicationNumber>M-93-7</ApplicationNumber><ApplicationDate>1993-01-05</ApplicationDate>
<RegistrationNumber>M 13 327</RegistrationNumber><RegistrationDate>1994-03-10</RegistrationDate>
<PotentialExpirationDate>2033-01-05</PotentialExpirationDate><Status>Registered</Status>
<VerbalName>TESTOL</VerbalName><MarkType>Word</MarkType>
<Persons>
<Person id="1" role="Applicant" type="Legal Entity"><Company>TESTA SALDUMI, A/S</Company><Address><City>Rīga</City><Country>LV</Country></Address></Person>
<Person id="2" role="Applicant" type="Natural Person"><Name>Jānis</Name><Lastname>PARAUDZIŅŠ</Lastname><Address><Country>LV</Country></Address></Person>
<Person id="3" role="Representative" type="Natural Person"><Name>Anna</Name><Lastname>TESTAGENTE</Lastname><Company>Testa patentu aģentūra</Company><Address><Country>LV</Country></Address></Person>
</Persons>
<Nica><Class number="30"><Term>konditorejas izstrādājumi</Term></Class><Class number="5"><Term>x</Term></Class><Class number="30"><Term>y</Term></Class></Nica>
</TradeMark>
<TradeMark><Id>3</Id><ApplicationNumber>M-94-1</ApplicationNumber><ApplicationDate>1994-01-05</ApplicationDate>
<RegistrationNumber>M 14 000</RegistrationNumber><RegistrationDate>0001-01-01</RegistrationDate>
<RegistrationEndDate>2004-01-05</RegistrationEndDate><Status>RegistrationDeleted</Status>
<MarkType>Figurative</MarkType>
<Persons><Person id="4" role="Applicant" type="Legal Entity"><Company>FOREIGN GMBH</Company><Address><Country>DE</Country></Address></Person></Persons>
</TradeMark>
<TradeMark><Id>4</Id><ApplicationNumber>M-95-1</ApplicationNumber><Status>Withdrawn</Status><MarkType>Figurative</MarkType>
<Persons><Person id="5" role="Applicant" type="Natural Person"><Name>Pēteris</Name><Lastname>TESTKALNS</Lastname><Address><Country>LV</Country></Address></Person></Persons>
</TradeMark>
</TradeMarks>"""

DESIGNS = """<Designs>
<Design><Id>7</Id><ApplicationNumber>D-92-1</ApplicationNumber><RegistrationNumber>D 10 052</RegistrationNumber>
<RegistrationDate>1995-10-20</RegistrationDate><Status>Registered</Status><Title>ROTAĻLIETA</Title>
<Locarno><Class>21-01</Class></Locarno>
<Persons><Person id="9" role="Designer" type="Natural Person"><Name>Ābrams</Name><Lastname>PARAUGS</Lastname><Address><Country>LV</Country></Address></Person>
<Person id="10" role="Applicant" type="Legal Entity"><Company>SIA "Paraugfirma"</Company><Address><Country>LV</Country></Address></Person></Persons>
</Design>
</Designs>"""


def write(tmp_path, name, body):
    path = tmp_path / name
    path.write_text(body, encoding="utf-8")
    return path


def test_only_legal_entity_owners_in_latvia_are_kept_and_no_person_is_stored(tmp_path):
    rights, diagnostics = parse_file("trademark", write(tmp_path, "tm.xml", TRADEMARKS))
    assert [r["id"] for r in rights] == ["lrpv:trademark:2"]
    assert diagnostics == {"records": 3, "stored": 1, "natural_person_owners_dropped": 2}
    right = rights[0]
    assert right["owners"] == [{"owner_name": "TESTA SALDUMI, A/S", "owner_country": "LV"}]
    assert right["classes"] == [5, 30]
    assert right["status_group"] == "active" and right["status_label"] == "Reģistrēta"
    assert str(right["registered_on"]) == "1994-03-10" and str(right["expires_on"]) == "2033-01-05"
    # No natural-person or representative name survives anywhere in the record.
    dump = json.dumps(right, default=str)
    for name in ("PARAUDZIŅŠ", "TESTAGENTE", "Testa patentu aģentūra", "Jānis"):
        assert name not in dump


def test_designs_use_locarno_classes_and_ignore_designers(tmp_path):
    rights, _ = parse_file("design", write(tmp_path, "d.xml", DESIGNS))
    assert rights[0]["id"] == "lrpv:design:7" and rights[0]["classes"] == ["21-01"]
    assert (
        rights[0]["title"] == "ROTAĻLIETA"
        and rights[0]["owners"][0]["owner_name"] == 'SIA "Paraugfirma"'
    )
    assert "PARAUGS" not in json.dumps(rights[0], default=str)


def test_placeholder_dates_and_unknown_statuses(tmp_path):
    body = TRADEMARKS.replace("TESTA SALDUMI, A/S", "FOREIGN").replace("<Country>DE", "<Country>LV")
    rights, _ = parse_file("trademark", write(tmp_path, "tm.xml", body))
    deleted = next(r for r in rights if r["source_record_id"] == 3)
    assert deleted["registered_on"] is None and str(deleted["ended_on"]) == "2004-01-05"
    assert deleted["status_group"] == "ended" and deleted["title"] is None
    with pytest.raises(ValueError, match="review required"):
        parse_file(
            "trademark", write(tmp_path, "bad.xml", TRADEMARKS.replace(">Registered<", ">Frozen<"))
        )


def test_dtd_is_refused(tmp_path):
    with pytest.raises(ValueError, match="DTD"):
        parse_file(
            "trademark", write(tmp_path, "x.xml", '<!DOCTYPE a [<!ENTITY b "c">]>' + TRADEMARKS)
        )


def test_owner_names_share_a_key_across_written_legal_forms():
    assert (
        owner_key("TESTA SALDUMI, AS")
        == owner_key("TESTA SALDUMI, A/S")
        == owner_key('Akciju sabiedrība "Testa Saldumi"')
    )
    assert owner_key("PARAUGU PĀRTIKA, SIA") == owner_key('SIA "Paraugu Pārtika"')
    assert owner_key("TESTA SALDUMI, AS") != owner_key("TESTA SALDUMI, SIA")
    # A form is required: a bare or institutional name is never matched.
    assert owner_key("Testa Mākslas akadēmija") is None


def test_exact_unique_name_matches_and_ambiguous_names_are_not_linked():
    key = owner_key("TESTA SALDUMI, AS")
    other = owner_key("DLV, SIA")
    index = {
        key: {"40003900004": "name"},
        other: {"40000000001": "name", "40000000002": "former_name"},
    }
    assert match_owner("TESTA SALDUMI, A/S", index) == ("40003900004", "name", "matched")
    assert match_owner("DLV, SIA", index) == (None, None, "ambiguous")
    assert match_owner("NAV TĀDA, SIA", index) == (None, None, "unmatched")
    assert match_owner("Testa Mākslas akadēmija", index) == (None, None, "unmatched")


def test_former_names_match_only_when_unique():
    key = owner_key("PARAUGU BALZAMS, AS")
    assert match_owner("PARAUGU BALZAMS, AS", {key: {"40003900006": "former_name"}}) == (
        "40003900006",
        "former_name",
        "matched",
    )


class NameRows:
    """A named-cursor stand-in returning register rows per query (companies, then name history)."""

    def __init__(self, companies, history=()):
        self.rows = {"ip_company_names": companies, "ip_former_names": list(history)}

    def cursor(self, name):
        rows = self.rows[name]

        class Cursor:
            def __enter__(self):
                return self

            def __exit__(self, *_):
                return None

            def execute(self, statement):
                return None

            def __iter__(self):
                return iter(rows)

        return Cursor()


def test_an_owner_equal_to_two_companies_full_names_is_ambiguous_however_they_are_indexed():
    # Two real associations with the same name: one keeps "biedrība" inside its quoted name, the other has
    # no quoted name. Indexed only by the quoted name, the owner string linked to the inactive one alone.
    companies = [
        (
            "40008900005",
            "Testa Daudzbērnu ģimeņu biedrība",
            "Testa Daudzbērnu ģimeņu biedrība",
            "BDR",
        ),
        ("40008900002", "Testa daudzbērnu ģimeņu biedrība", None, "SAB"),
    ]
    owner = "Testa Daudzbērnu ģimeņu biedrība"
    index = lrpv_ip.build_index(NameRows(companies), {owner_key(owner)})
    assert match_owner(owner, index) == (None, None, "ambiguous")
    alone = lrpv_ip.build_index(NameRows(companies[:1]), {owner_key(owner)})
    assert match_owner(owner, alone) == ("40008900005", "name", "matched")


def snapshot(tmp_path):
    rights, diagnostics = parse_file("trademark", write(tmp_path, "tm.xml", TRADEMARKS))
    designs, _ = parse_file("design", write(tmp_path, "d.xml", DESIGNS))
    for right in rights + designs:
        for position, owner in enumerate(right["owners"]):
            owner.update(
                position=position, company_number=None, match_method=None, match_status="unmatched"
            )
    rights[0]["owners"][0].update(
        company_number="40003900004", match_method="name", match_status="matched"
    )

    def source(kind, count):
        return {
            'source_key': f'lrpv:{kind}', 'kind': kind, 'title': 'T', 'publisher': 'Patentu valde',
            'dataset_url': 'https://data.gov.lv/dati/dataset/lrpv_dati', 'resource_url': 'https://data.gov.lv/x',
            'licence_id': 'CC0-1.0', 'source_modified_at': NOW, 'metadata_modified_at': NOW, 'acquired_at': NOW,
            'sha256': 'ab', 'byte_size': 10, 'source_row_count': count, 'row_count': count,
        }  # fmt: skip

    return {
        "sources": [source("trademark", len(rights)), source("design", len(designs))],
        "rights": rights + designs,
        "diagnostics": diagnostics,
    }


def test_partial_or_inconsistent_snapshots_are_refused(tmp_path):
    good = snapshot(tmp_path)
    assert validate_snapshot(good) == {"lrpv:trademark": 1, "lrpv:design": 1}
    partial = copy.deepcopy(good)
    partial["sources"] = partial["sources"][:1]
    with pytest.raises(IpSnapshotError, match="every Patent Office register"):
        validate_snapshot(partial)
    mismatch = copy.deepcopy(good)
    mismatch["sources"][0]["row_count"] = 5
    with pytest.raises(IpSnapshotError, match="row count"):
        validate_snapshot(mismatch)
    ownerless = copy.deepcopy(good)
    ownerless["rights"][0]["owners"] = []
    with pytest.raises(IpSnapshotError, match="legal-entity owner"):
        validate_snapshot(ownerless)


def test_catalogue_checks_publisher_and_licence():
    package = {
        "organization": {"name": lrpv_ip.ORGANIZATION},
        "license_id": "CC0-1.0",
        "resources": [
            {"url": "https://data.gov.lv/dati/dataset/a/resource/b/download/trademark.xml"},
            {"url": "https://data.gov.lv/dati/dataset/a/resource/c/download/design.xml"},
            {"url": "https://data.gov.lv/dati/dataset/a/resource/d/download/patent.xml"},
        ],
    }
    assert sorted(lrpv_ip.resolve_resources(package)) == ["design", "trademark"]
    with pytest.raises(ValueError, match="licence"):
        lrpv_ip.resolve_resources({**package, "license_id": "CC-BY-NC-4.0"})
    with pytest.raises(ValueError, match="publisher"):
        lrpv_ip.resolve_resources({**package, "organization": {"name": "other"}})
    with pytest.raises(ValueError, match="missing"):
        lrpv_ip.resolve_resources({**package, "resources": package["resources"][:1]})


def test_class_labels_cover_every_nice_class():
    assert sorted(ip_rights.NICE_CLASSES) == list(range(1, 46))


THROWAWAY = os.environ.get("ATLAS_IP_TEST_DATABASE_URL")


@pytest.mark.skipif(
    not THROWAWAY, reason="Set ATLAS_IP_TEST_DATABASE_URL to a throwaway PostgreSQL"
)
def test_publication_is_atomic_keeps_first_seen_and_logs_history(tmp_path):
    import psycopg

    good = snapshot(tmp_path)
    with psycopg.connect(THROWAWAY, autocommit=True) as conn:
        conn.execute("DROP SCHEMA IF EXISTS ip_test CASCADE")
        conn.execute("CREATE SCHEMA ip_test")
        try:
            first = publish(conn, good, schema="ip_test")
            assert first["rows"] == {"lrpv:trademark": 1, "lrpv:design": 1}
            seen = conn.execute(
                "SELECT first_seen_at FROM ip_test.ip_rights WHERE id='lrpv:trademark:2'"
            ).fetchone()[0]
            publish(conn, good, schema="ip_test")
            again = conn.execute(
                "SELECT first_seen_at FROM ip_test.ip_rights WHERE id='lrpv:trademark:2'"
            ).fetchone()[0]
            assert seen == again
            assert (
                conn.execute("SELECT count(*) FROM ip_test.ip_source_snapshots").fetchone()[0] == 4
            )
            owners = conn.execute(
                "SELECT company_number, match_status FROM ip_test.ip_owners ORDER BY right_id"
            ).fetchall()
            assert ("40003900004", "matched") in owners
            # A register collapsing to under half its previous rows keeps the previous snapshot.
            conn.execute(
                "UPDATE ip_test.ip_sources SET row_count=10 WHERE source_key='lrpv:trademark'"
            )
            with pytest.raises(IpSnapshotError, match="previously published"):
                publish(conn, good, schema="ip_test")
            publish(conn, good, schema="ip_test", allow_drop=True)
        finally:
            conn.execute("DROP SCHEMA ip_test CASCADE")


def test_endpoint_rejects_invalid_numbers_and_filters():
    from fastapi.testclient import TestClient

    from atlas.api import app

    client = TestClient(app)
    assert client.get("/api/v1/companies/abc/trademarks").status_code == 422
    assert client.get("/api/v1/companies/40003900006/trademarks?status=bogus").status_code == 422
    assert client.get("/api/v1/companies/40003900006/trademarks?limit=500").status_code == 422


def test_item_view_carries_labels_and_no_person_fields():
    row = {
        'id': 'lrpv:trademark:2', 'kind': 'trademark', 'source_key': 'lrpv:trademark', 'source_record_id': 2,
        'application_number': 'M-93-7', 'registration_number': 'M 13 327', 'title': 'TESTOL',
        'mark_type': 'Word', 'status': 'Registered', 'status_label': 'Reģistrēta', 'status_group': 'active',
        'applied_on': None, 'registered_on': None, 'published_on': None, 'expires_on': None, 'ended_on': None,
        'classes': [32, 99], 'owner_name': 'TESTA SALDUMI, AS', 'match_method': 'former_name',
    }  # fmt: skip
    item = ip_rights._item(row)
    assert item["classes"] == [
        {"number": 32, "label": "Alus un bezalkoholiskie dzērieni"},
        {"number": 99, "label": None},
    ]
    assert (
        item["mark_type_label"] == "Vārdiska"
        and item["owner"]["match_label"] == "agrākais nosaukums"
    )
    assert set(item) == {
        'id', 'kind', 'source', 'source_record_id', 'application_number', 'registration_number', 'title',
        'mark_type', 'mark_type_label', 'status', 'status_label', 'status_group', 'applied_on', 'registered_on',
        'published_on', 'expires_on', 'ended_on', 'classes', 'owner',
    }  # fmt: skip
