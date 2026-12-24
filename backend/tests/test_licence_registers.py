"""ZVA, PVD and SPRK adapters for the shared licence storage, plus the paged company read."""

import csv
import io
import json
import os
import zipfile
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from atlas.api import app
from atlas.registers import licences, pvd_licences, sprk_licences, zva_licences
from atlas.registers.licences import (
    LicenceSnapshotError,
    publish_register,
    validate_snapshot,
)

NOW = datetime(2026, 10, 10, 12, tzinfo=UTC)
EXPORTED = datetime(2026, 10, 10, 11, 52, 3, tzinfo=UTC)
client = TestClient(app)

# --- ZVA ---------------------------------------------------------------------------

ZVA_EXTRA = (
    "pharm_manager",
    "responsible_person",
    "object_phone",
    "object_email",
    "owner_web",
    "object_coord_x",
)


def zva_row(**values):
    row = dict.fromkeys([*zva_licences.COLUMNS, *ZVA_EXTRA], "")
    row.update(
        object_id='353432', object_initial_id='324', object_name='SIA “Paraugfirma” aptieka 1', object_type='5',
        object_type_txt='Vispārēja tipa aptieka', pharm_owner_name='SIA “Paraugfirma”', reg_num='40003900016',
        lic_type_txt='a', lic_code='A00003', lic_status='4', issued='2026-06-27', valid_from='2026-07-07',
        suspended='0', owner_addr_nice='Valdemāriņa iela 70, Rīga, LV-1013',
        object_addr_nice='Čiekurparauga iela 58, Rīga, LV-1011', pharm_cond='Psihotropo zāļu izplatīšana',
        pharm_manager='Anna Vadītāja', object_phone='20000077', object_email='x@example.lv',
        human_medicines='0', vet_medicines='0', produce_operations='0', import_operations='0',
        produce_medicines='0', import_medicines='0',
    )  # fmt: skip
    row.update(values)
    return row


def zva_csv(rows, drop=()):
    header = [c for c in [*zva_licences.COLUMNS, *ZVA_EXTRA] if c not in drop]
    out = io.StringIO()
    writer = csv.DictWriter(out, header, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return ("﻿﻿" + out.getvalue()).encode()  # the live export has a doubled BOM


def test_zva_records_key_premises_and_separate_holder_from_premises():
    contract = zva_row(
        object_id='306516', object_initial_id='40360', object_type='1', lic_type_txt='lt', lic_code='L00020',
        pharm_owner_name='SIA “Paraugfarma”', reg_num='40103900005', owner_addr_nice='Parauga iela 15, Rīga',
        object_addr_nice='Ziemeļparauga iela 4, lidosta “Rīga”', fil_owner_id='308623', fil_legal_person='SIA “Testloģistika”',
        fil_legal_pers_reg_nr='40003900041', fil_object_relation='Kom., kurš veic zāļu izp.pam. uz līgumu',
        pharm_cond='2.1. iegāde;2.2. glabāšana;3.3.1. no cilvēka asinīm iegūtās zāles;2.1. iegāde',
    )  # fmt: skip
    own = zva_row(
        object_id='295566', object_initial_id='40360', object_type='1', lic_type_txt='lt', lic_code='L00051',
        pharm_owner_name='SIA “Testloģistika”', reg_num='40003900041', object_addr_nice='Ziemeļparauga iela 4, lidosta “Rīga”',
        responsible_person='Iveta Atbildīgā',
    )  # fmt: skip
    records, diagnostics = zva_licences.parse_register(zva_csv([zva_row(), contract, own]))
    pharmacy, contracted, warehouse = records
    assert pharmacy["id"] == "zva:pharmacy:A00003/324" and pharmacy["source_row"] == 2
    assert pharmacy["family"] == "pharmacy" and pharmacy["kind"] == "licence"
    assert pharmacy["holder_identifier"] == "40003900016" and pharmacy["holder_country"] == "LV"
    assert pharmacy["holder_address"] == "Valdemāriņa iela 70, Rīga, LV-1013"
    assert pharmacy["premises_address"] == "Čiekurparauga iela 58, Rīga, LV-1011"
    assert pharmacy["status"] == "active" and pharmacy["status_label"] == "Spēkā"
    assert str(pharmacy["granted_on"]) == "2026-07-07" and pharmacy["valid_until"] is None
    assert {"label": "Darbības vietas ID", "value": "324", "type": "key"} in pharmacy["details"]
    assert {"label": "Licences numurs", "value": "A00003", "type": "number"} in pharmacy["details"]
    assert pharmacy["scope"] == "Psihotropo zāļu izplatīšana"
    # Two licences share one warehouse (stable premises ID 40360): separate records, same premises key.
    assert (
        contracted["id"] == "zva:wholesale:L00020/40360"
        and warehouse["id"] == "zva:wholesale:L00051/40360"
    )
    assert contracted["premises_address"] == warehouse["premises_address"]
    assert contracted["holder_name"] != warehouse["holder_name"]
    assert (
        contracted["scope"] == "iegāde; glabāšana; no cilvēka asinīm iegūtās zāles"
    )  # outline numbers removed
    assert any(
        d["label"] == "Darbības vietu apsaimnieko" and "40003900041" in d["value"]
        for d in contracted["details"]
    )
    assert not any(d["label"] == "Darbības vietu apsaimnieko" for d in warehouse["details"])
    # Natural persons and contact details are never stored.
    blob = json.dumps(records, default=str, ensure_ascii=False)
    for private in ("Anna Vadītāja", "Iveta Atbildīgā", "20000077", "x@example.lv"):
        assert private not in blob
    assert "pharm_manager" in diagnostics["columns_not_imported"]
    assert diagnostics["premises"] == 2


def test_zva_status_suspension_expiry_foreign_and_personal_holders():
    rows = [
        zva_row(lic_code='A1', object_initial_id='1', lic_status='3', suspended='1', suspended_from='2026-08-26'),
        # Licence status still valid while the premises' activity is suspended.
        zva_row(lic_code='A2', object_initial_id='2', suspended='1', suspended_from='2025-10-31'),
        zva_row(lic_code='A3', object_initial_id='3', valid_to='2026-10-14'),
        zva_row(lic_code='480011', object_initial_id='4', object_type='2', lic_type_txt='eez',
                reg_num='484095-13839929-170388598', notification_date='2010-12-06'),
        zva_row(lic_code='A5', object_initial_id='5', reg_num='010190-12345'),
        zva_row(lic_code='AFV-1', object_initial_id='6', object_type='21', lic_type_txt='afv',
                scope='Biological substances;Bioloģiskās izcelsmes vielas;Chemical;Ķīmiskās vielas',
                produce_operations='1', human_medicines='1', pharm_cond=''),
    ]  # fmt: skip
    records, diagnostics = zva_licences.parse_register(zva_csv(rows))
    suspended, odd, expiring, foreign, afv = records
    assert suspended["status"] == "suspended" and str(suspended["suspended_on"]) == "2026-08-26"
    assert odd["status"] == "suspended" and odd["status_label"] == "Apturēta"
    assert diagnostics["suspended_active_rows"] == 1
    assert str(expiring["valid_until"]) == "2026-10-14" and expiring["status"] == "active"
    assert (
        foreign["holder_country"] is None
        and foreign["holder_identifier"] == "484095-13839929-170388598"
    )
    assert foreign["family"] == "manufacturing"
    assert any(d["type"] == "date" and d["value"] == "2010-12-06" for d in foreign["details"])
    assert diagnostics["personal_identifier_dropped"] == 1 and len(records) == 5
    assert (
        afv["scope"] == "Bioloģiskās izcelsmes vielas; Ķīmiskās vielas"
    )  # Latvian half of EN/LV pairs
    assert {
        "label": "Reģistrētā darbība",
        "value": "Cilvēkiem paredzētās zāles; Ražošana",
        "type": "text",
    } in afv["details"]


@pytest.mark.parametrize(
    "rows,drop",
    [
        ([], ()),
        ([zva_row()], ("lic_status",)),
        ([zva_row(lic_status="9")], ()),
        ([zva_row(object_type="99")], ()),
        ([zva_row(issued="10.10.2026")], ()),
        ([zva_row(lic_code="")], ()),
        ([zva_row(object_initial_id="abc")], ()),
        ([zva_row(pharm_owner_name=" ")], ()),
        ([zva_row(), zva_row()], ()),
    ],
)
def test_zva_malformed_register_fails_closed(rows, drop):
    with pytest.raises(ValueError):
        zva_licences.parse_register(zva_csv(rows, drop))


def test_zva_keeps_only_the_newest_version_of_a_premises():
    old = zva_row(object_id="100", object_name="Vecais nosaukums")
    new = zva_row(object_id="205", object_name="Jaunais nosaukums")
    for rows in ([old, new], [new, old]):
        records, diagnostics = zva_licences.parse_register(zva_csv(rows))
        assert [r["record_number"] for r in records] == ["A00003/324"]
        assert "Jaunais nosaukums" in json.dumps(records[0]["details"], ensure_ascii=False)
        assert diagnostics["superseded_versions"] == 1


def zva_catalogue(
    licence="CC0-1.0", organization="zalu-valsts-agentura", url="https://dati.zva.gov.lv/x.csv"
):
    return json.dumps(
        {
            'success': True,
            'result': {
                'name': zva_licences.PACKAGE, 'title': 'Farmaceitiskās darbības uzņēmumu reģistrs',
                'license_id': licence, 'organization': {'name': organization},
                'metadata_modified': '2021-09-02T07:07:55',
                'resources': [{'id': 'r1', 'format': 'CSV', 'url': url}],
            },
        }
    ).encode()  # fmt: skip


def test_zva_snapshot_uses_live_export_date_and_three_sources_of_one_file(tmp_path):
    body = zva_csv([
        zva_row(),
        zva_row(object_initial_id='9', lic_code='L1', object_type='1', lic_type_txt='lt'),
        zva_row(object_initial_id='10', lic_code='R1', object_type='2', lic_type_txt='r'),
    ])  # fmt: skip
    gets = []

    def get(url, maximum):
        gets.append(url)
        return body, EXPORTED

    snapshot = zva_licences.fetch_snapshot(lambda url, maximum: zva_catalogue(), get, NOW, tmp_path)
    assert gets == ["https://dati.zva.gov.lv/x.csv"]
    assert [s["source_key"] for s in snapshot["sources"]] == [
        "zva:pharmacy",
        "zva:wholesale",
        "zva:manufacturing",
    ]
    assert all(
        s["source_modified_at"] == EXPORTED and s["licence_id"] == "CC0-1.0"
        for s in snapshot["sources"]
    )
    assert (
        len({s["sha256"] for s in snapshot["sources"]}) == 1
        and len(list(tmp_path.rglob("*.csv"))) == 1
    )
    assert snapshot["sources"][0]["labels"]["family"] == "Aptiekas licence"
    assert validate_snapshot("zva", snapshot) == {
        "zva:pharmacy": 1,
        "zva:wholesale": 1,
        "zva:manufacturing": 1,
    }


@pytest.mark.parametrize(
    "override",
    [{"licence": "CC-BY-4.0"}, {"organization": "other"}, {"url": "https://example.com/x.csv"}],
)
def test_zva_changed_catalogue_or_foreign_host_stops_before_download(tmp_path, override):
    def get(url, maximum):
        raise AssertionError("must not download")

    with pytest.raises(ValueError):
        zva_licences.fetch_snapshot(
            lambda url, maximum: zva_catalogue(**override), get, NOW, tmp_path
        )


def test_zva_download_host_is_allowlisted():
    from atlas.core import open_data

    with pytest.raises(ValueError, match="host"):
        open_data.read_response(
            "https://dati.zva.gov.lv.evil.example/x.csv", 10, hosts=(zva_licences.HOST,)
        )


def test_zva_register_with_a_vanished_family_is_refused(tmp_path):
    body = zva_csv([zva_row()])
    with pytest.raises(LicenceSnapshotError, match="Empty licence source"):
        snapshot = zva_licences.fetch_snapshot(
            lambda url, maximum: zva_catalogue(),
            lambda url, maximum: (body, EXPORTED),
            NOW,
            tmp_path,
        )
        validate_snapshot("zva", snapshot)


# --- PVD ---------------------------------------------------------------------------


def pvd_row(**values):
    row = dict.fromkeys(pvd_licences.COLUMNS, "")
    row.update(
        Nosaukums='SIA Piens', UznemumaRegistracijasNr='40003900029', ObjektaNosaukums='ražošanas uzņēmums (atz.Nr.LV 999 P)',
        ObjektaPvdNr='099720', ObjektaAdrese='Testa iela 7, Tukums', DarbibasVeidaNosaukums='Piena pārstrādes uzņēmums',
        DarbibasVeidaKods='07.', DarbibasVeidaAtzisanasVertiba='-', DarbibasVeidaPedejasPlanveidaParbaudesVertejums='B',
    )  # fmt: skip
    row.update(values)
    return row


def pvd_text(rows):
    out = io.StringIO()
    writer = csv.DictWriter(out, pvd_licences.COLUMNS, delimiter="\t")
    writer.writeheader()
    writer.writerows(rows)
    return io.StringIO("﻿" + out.getvalue(), newline="")


def test_pvd_one_record_per_establishment_with_approval_and_no_persons():
    rows = [
        pvd_row(),
        pvd_row(DarbibasVeidaNosaukums='Piena pārstrāde un/vai piena produktu ražošana', DarbibasVeidaKods='07.1.',
                DarbibasVeidaAtzisanasVertiba='A'),
        pvd_row(DarbibasVeidaNosaukums='Noliktava', DarbibasVeidaKods='25.'),
        pvd_row(ObjektaPvdNr='088999', ObjektaNosaukums='veterinārā aptieka; Vilnis Testiņš',
                DarbibasVeidaNosaukums='Veterinārfarmaceitiskās darbības uzņēmums', DarbibasVeidaKods='84.'),
        # Natural persons are published without a registration number; foreign numbers cannot be linked.
        pvd_row(ObjektaPvdNr='1', Nosaukums='Sandra Paraudziņa', UznemumaRegistracijasNr=''),
        pvd_row(ObjektaPvdNr='2', Nosaukums='Foreign OÜ', UznemumaRegistracijasNr='12474536'),
        pvd_row(ObjektaPvdNr='3', DarbibasVeidaKods='96.29.', DarbibasVeidaNosaukums='Blakusprodukti',
                DarbibasVeidaAtzisanasVertiba='PA', DarbibasVeidaAtzinumsArNosacijumuSpekaLidzDatums='26.11.2026., 00:00'),
    ]  # fmt: skip
    records, diagnostics = pvd_licences.parse_register(pvd_text(rows))
    dairy, vet, conditional = records
    assert dairy["id"] == "pvd:establishments:099720" and dairy["kind"] == "registration"
    assert dairy["holder_identifier"] == "40003900029" and dairy["holder_country"] == "LV"
    assert dairy["premises_address"] == "Testa iela 7, Tukums" and dairy["holder_address"] is None
    assert dairy["status"] == "approved" and dairy["status_label"] == "Atzīts"
    labels = {d["label"]: d["value"] for d in dairy["details"]}
    assert (
        labels["Darbības veidi"] == "Piena pārstrādes uzņēmums; Noliktava"
    )  # top-level activity types only
    assert labels["Atzītās darbības"] == "Piena pārstrāde un/vai piena produktu ražošana"
    assert vet["status"] == "registered" and vet["status_label"] == "Reģistrēts"
    assert {"label": "Objekta nosaukums", "value": "veterinārā aptieka", "type": "text"} in vet[
        "details"
    ]
    assert conditional["status_label"] == "Atzīts ar nosacījumu"
    assert {
        "label": "Atzinums ar nosacījumu spēkā līdz",
        "value": "2026-11-26",
        "type": "date",
    } in conditional["details"]
    assert (
        diagnostics["rows_without_latvian_legal_entity"] == 2 and diagnostics["establishments"] == 3
    )
    blob = json.dumps(records, ensure_ascii=False)
    for private in ("Testiņš", "Paraudziņa", "Foreign"):
        assert private not in blob
    assert '"B"' not in blob  # inspection ratings are not imported


def test_pvd_holder_number_formatting_and_six_prefix_are_kept():
    # A number published with a trailing comma ('40003900039,') and a 6-prefixed number are both legal entities.
    rows = [pvd_row(ObjektaPvdNr='908286', UznemumaRegistracijasNr='40003900039,'),
            pvd_row(ObjektaPvdNr='904423', UznemumaRegistracijasNr='69203900001'),
            pvd_row(ObjektaPvdNr='5', UznemumaRegistracijasNr='01017012345')]  # fmt: skip
    records, diagnostics = pvd_licences.parse_register(pvd_text(rows))
    assert [(r["record_number"], r["holder_identifier"]) for r in records] == [
        ("908286", "40003900039"),
        ("904423", "69203900001"),
    ]
    assert diagnostics["rows_without_latvian_legal_entity"] == 1


@pytest.mark.parametrize(
    'rows',
    [[], [pvd_row(ObjektaPvdNr='x1')], [pvd_row(Nosaukums='')], [pvd_row(DarbibasVeidaAtzinumsArNosacijumuSpekaLidzDatums='2026-11-26',
                                                                         DarbibasVeidaAtzisanasVertiba='A')]],
)  # fmt: skip
def test_pvd_malformed_register_fails_closed(rows):
    with pytest.raises(ValueError):
        pvd_licences.parse_register(pvd_text(rows))


def pvd_zip(rows, stamp="2026-10-10T05:00:00+03:00"):
    text = pvd_text(rows).getvalue().encode()
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr(pvd_licences.DATA_FILE, text)
        archive.writestr(pvd_licences.DATE_FILE, stamp)
    return out.getvalue()


def pvd_catalogue(**overrides):
    result = {
        'name': 'pvd-ur', 'title': 'PVD uzņēmumu reģistrs', 'license_id': 'CC0-1.0',
        'organization': {'name': 'partikas-un-veterinarais-dienests'}, 'metadata_modified': '2024-03-12T12:45:27',
        'resources': [{'id': 'r1', 'format': 'ZIP', 'url': 'https://pakalpojumi.pvd.gov.lv/lv/opendata_files/x/download'}],
    }  # fmt: skip
    result.update(overrides)
    return json.dumps({"success": True, "result": result}).encode()


def test_pvd_snapshot_reads_the_zip_and_its_export_time(tmp_path):
    body = pvd_zip([pvd_row()])
    snapshot = pvd_licences.fetch_snapshot(
        lambda url, maximum: pvd_catalogue(), lambda url, maximum: (body, None), NOW, tmp_path
    )
    (source,) = snapshot["sources"]
    assert source["source_key"] == "pvd:establishments" and source["row_count"] == 1
    assert source["source_modified_at"] == datetime(2026, 10, 10, 2, 0, tzinfo=UTC)
    assert source["licence_id"] == "CC0-1.0" and len(list(tmp_path.rglob("*.zip"))) == 1
    assert validate_snapshot("pvd", snapshot) == {"pvd:establishments": 1}
    with pytest.raises(ValueError):  # licence changed
        pvd_licences.fetch_snapshot(
            lambda url, maximum: pvd_catalogue(license_id="other"),
            lambda *a: (body, None),
            NOW,
            tmp_path,
        )
    with pytest.raises(ValueError):  # unexpected archive contents
        pvd_licences.unpack(zip_without_date())


def zip_without_date():
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr(pvd_licences.DATA_FILE, "x")
    return out.getvalue()


# --- SPRK --------------------------------------------------------------------------


def sprk_book(rows, header=sprk_licences.COLUMNS):
    book = Workbook()
    sheet = book.active
    sheet.append(list(header))
    for row in rows:
        sheet.append(list(row))
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def test_sprk_families_by_licence_number_and_sector():
    body = sprk_book([
        ('AS "Paraugenergo"', 40003900008, 'Elektroenerģijas tirdzniecība', 'ET0026', '2012-01-01'),
        ('AS "Paraugenergo"', 40003900008, 'Siltumenerģijas ražošana', 'SR0081', '2012-01-01'),
        ('AS "Paraugenergo"', 40003900008, 'Elektroniskie sakari', None, '2005-11-15'),
        ('SIA "Pasts"', 40103900013, 'Pasts', None, '2009-03-11'),
        ('UAB Testa Dujos', 399999999, 'Dabasgāzes tirdzniecība', 'DT34015', '2017-02-27'),
    ])  # fmt: skip
    records, diagnostics = sprk_licences.parse_register(body)
    assert [r['id'] for r in records] == [
        'sprk:utilities:ET0026', 'sprk:utilities:SR0081',
        'sprk:electronic_communications:40003900008', 'sprk:post:40103900013',
    ]  # fmt: skip
    trade, _, comms, post = records
    assert (
        trade["kind"] == "licence"
        and comms["kind"] == "registration"
        and post["kind"] == "registration"
    )
    assert (
        trade["scope"] == "Elektroenerģijas tirdzniecība"
        and str(trade["granted_on"]) == "2012-01-01"
    )
    assert trade["holder_identifier"] == "40003900008" and trade["holder_country"] == "LV"
    assert trade["status"] == "registered" and trade["status_label"] == "Reģistrēts"
    assert diagnostics["foreign_or_other_identifier"] == 1  # not linkable, not stored


@pytest.mark.parametrize(
    'rows,header',
    [
        ([], sprk_licences.COLUMNS),
        ([('SIA "A"', 40003900008, 'Siltumenerģijas ražošana', None, '2012-01-01')], sprk_licences.COLUMNS),
        ([('SIA "A"', 40003900008, 'Pasts', None, '01.01.2012')], sprk_licences.COLUMNS),
        ([('SIA "A"', 40003900008, 'Pasts', None, '2012-01-01'), ('SIA "A"', 40003900008, 'Pasts', None, '2012-01-01')],
         sprk_licences.COLUMNS),
        ([('SIA "A"', 40003900008, 'Pasts', None, '2012-01-01')], sprk_licences.COLUMNS[:-1]),
    ],
)  # fmt: skip
def test_sprk_malformed_list_fails_closed(rows, header):
    with pytest.raises(ValueError):
        sprk_licences.parse_register(sprk_book(rows, header))


def test_sprk_snapshot_checks_catalogue_and_validates(tmp_path):
    body = sprk_book([
        ('AS "Paraugenergo"', 40003900008, 'Elektroenerģijas tirdzniecība', 'ET0026', '2012-01-01'),
        ('AS "Paraugenergo"', 40003900008, 'Elektroniskie sakari', None, '2005-11-15'),
        ('SIA "Pasts"', 40103900013, 'Pasts', None, '2009-03-11'),
    ])  # fmt: skip
    catalogue = json.dumps(
        {
            'success': True,
            'result': {
                'name': 'pakalpojumu-sniedzeji', 'title': 'Sabiedrisko pakalpojumu sniedzēji', 'license_id': 'CC0-1.0',
                'organization': {'name': 'sprk'}, 'metadata_modified': '2026-10-10T07:00:02',
                'resources': [{'id': 'x', 'format': 'XLSX', 'url': 'https://data.gov.lv/x.xlsx',
                               'last_modified': '2026-10-10T07:00:02'}],
            },
        }
    ).encode()  # fmt: skip

    def read(url, maximum):
        return catalogue if "package_show" in url else body

    snapshot = sprk_licences.fetch_snapshot(read, NOW, tmp_path)
    assert [s['source_key'] for s in snapshot['sources']] == [
        'sprk:utilities', 'sprk:electronic_communications', 'sprk:post',
    ]  # fmt: skip
    assert validate_snapshot('sprk', snapshot) == {
        'sprk:utilities': 1, 'sprk:electronic_communications': 1, 'sprk:post': 1,
    }  # fmt: skip
    assert (
        snapshot["sources"][0]["labels"]["family"]
        == "Regulēto komunālo un enerģijas pakalpojumu licence"
    )


# --- Read side -----------------------------------------------------------------------


def test_company_endpoint_validates_paging_parameters():
    assert client.get("/api/v1/companies/40003900036/licences?source=bad source").status_code == 422
    assert client.get("/api/v1/companies/40003900036/licences?limit=0").status_code == 422
    assert client.get("/api/v1/companies/40003900036/licences?limit=101").status_code == 422
    assert client.get("/api/v1/companies/40003900036/licences?offset=-1").status_code == 422


THROWAWAY = os.environ.get("ATLAS_LICENCE_TEST_DATABASE_URL")


@pytest.mark.skipif(
    not THROWAWAY, reason="Set ATLAS_LICENCE_TEST_DATABASE_URL to a throwaway PostgreSQL"
)
def test_paged_company_read_summarises_families_and_orders_current_first(tmp_path, monkeypatch):
    import psycopg
    from sqlalchemy import create_engine

    rows = [
        zva_row(lic_code=f"A{n}", object_initial_id=str(n), valid_from=f"2026-01-{n:02d}")
        for n in range(1, 13)
    ]
    rows.append(
        zva_row(
            lic_code="A99",
            object_initial_id="99",
            lic_status="3",
            suspended="1",
            valid_from="2026-09-01",
        )
    )
    rows += [
        zva_row(
            lic_code="L1",
            object_initial_id="500",
            object_type="1",
            lic_type_txt="lt",
            reg_num="40000000002",
        )
    ]
    rows += [zva_row(lic_code="R1", object_initial_id="600", object_type="2", lic_type_txt="r")]
    body = zva_csv(rows)
    snapshot = zva_licences.fetch_snapshot(
        lambda url, maximum: zva_catalogue(), lambda url, maximum: (body, EXPORTED), NOW, tmp_path
    )
    schema = "licence_read_test"
    with psycopg.connect(THROWAWAY) as conn:
        conn.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
        conn.execute(f"CREATE SCHEMA {schema}")
        conn.commit()
        try:
            publish_register(conn, "zva", snapshot, schema=schema)
            conn.commit()
            engine = create_engine(
                THROWAWAY.replace("postgresql://", "postgresql+psycopg://"),
                connect_args={"options": f"-csearch_path={schema}"},
            )
            monkeypatch.setattr(licences, "engine", lambda: engine)
            body = licences.company_licences("40003900016")
            assert body["available"] and body["total"] == 14
            assert [f["source"] for f in body["families"]] == ["zva:pharmacy", "zva:manufacturing"]
            assert body["families"][0]["total"] == 13 and body["families"][0]["statuses"][0][
                "count"
            ] in (12, 1)
            pharmacy = [i for i in body["items"] if i["source"] == "zva:pharmacy"]
            assert len(pharmacy) == licences.PAGE  # a page per source, not every record
            assert pharmacy[0]["status"] == "active" and pharmacy[0]["granted_on"] == "2026-01-12"
            page = licences.company_licences("40003900016", "zva:pharmacy", 10, 25)
            assert [i["status"] for i in page["items"]] == ["active", "active", "suspended"]
            assert page["total"] == 14 and all(i["source"] == "zva:pharmacy" for i in page["items"])
            with engine.connect() as reader:
                assert licences.licence_count(reader, "40003900016") == 14
            assert licences.company_licences("40000000002")["total"] == 1
            assert licences.company_licences("40009999999")["items"] == []
        finally:
            conn.rollback()
            conn.execute(f"DROP SCHEMA {schema} CASCADE")
            conn.commit()


def test_malformed_licence_snapshot_is_a_snapshot_error():
    with pytest.raises(LicenceSnapshotError, match="Malformed"):
        validate_snapshot(
            "zva", {"sources": [{"source_key": None}, {"source_key": "zva:pharmacy"}]}
        )
