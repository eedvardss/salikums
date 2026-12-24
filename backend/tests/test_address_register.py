import csv
import sqlite3

import pytest

from atlas.addresses import context as addresses
from atlas.addresses import register as store
from atlas.addresses.import_register import RESOURCES, publish_snapshot

BUILDING = {
    "KODS": "101000001",
    "TIPS_CD": "108",
    "STATUSS": "EKS",
    "STD": "Testa iela 1, Rīga",
    "DD_N": "56.95",
    "DD_E": "24.1",
    "DAT_MOD": "2026.09.30",
    "DAT_BEIG": "",
    "VKUR_CD": "100000001",
    "VKUR_TIPS": "107",
}
PREMISES = {
    "KODS": "111000001",
    "TIPS_CD": "109",
    "STATUSS": "EKS",
    "STD": "Testa iela 1 - 2, Rīga",
    "DAT_MOD": "2026.09.30",
    "DAT_BEIG": "",
    "VKUR_CD": "101000001",
    "VKUR_TIPS": "108",
}


def fixture_files(tmp_path, buildings=None, premises=None):
    files, resources = {}, []
    for rid, rows in [
        (addresses.BUILDING_RESOURCE, buildings or [BUILDING]),
        (addresses.PREMISES_RESOURCE, premises or [PREMISES]),
    ]:
        path = tmp_path / RESOURCES[rid][0]
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        files[rid] = path
        resources.append(
            {
                "id": rid,
                "size": path.stat().st_size,
                "last_modified": "2026-09-30T19:52:00",
                "url": f"https://data.gov.lv/dati/dataset/{addresses.DATASET_ID}/resource/{rid}/download/{path.name}",
            }
        )
    return files, {"license_id": "CC-BY-4.0", "resources": resources}


def offline(monkeypatch, path):
    monkeypatch.setenv("ATLAS_ADDRESS_REGISTER_PATH", str(path))

    def forbidden(*args, **kwargs):
        raise AssertionError("Visitor address lookups must not contact upstream")

    monkeypatch.setattr(addresses, "urlopen", forbidden)


def test_bulk_snapshot_resolves_building_and_premises_without_network(tmp_path, monkeypatch):
    files, metadata = fixture_files(tmp_path)
    target = tmp_path / "addresses.sqlite"
    snapshot = publish_snapshot(files, metadata, target, min_rows=1)
    offline(monkeypatch, target)
    building = addresses.resolve_address("101000001")
    premises = addresses.resolve_address("111000001")
    assert building["status"] == premises["status"] == "resolved"
    assert building["address"]["updated_at"] == "2026-09-30"
    assert premises["address"]["code"] == "111000001"
    assert premises["address"]["label"] == PREMISES["STD"]
    assert premises["map_point"]["address_code"] == "101000001"
    assert premises["map_point"]["precision"] == "parent_building_address"
    assert premises["source"]["storage"] == "local_snapshot"
    assert premises["source"]["observed_at"] == snapshot["imported_at"]
    assert premises["source"]["source_modified_at"] == "2026-09-30T19:52:00"
    assert addresses.resolve_address("199999999")["reason"] == "not_found"
    # A new disk connection sees the same published snapshot, with no in-memory dependency.
    with store.open_snapshot() as (db, loaded):
        assert loaded == snapshot
        assert db.execute("SELECT count(*) FROM addresses").fetchone()[0] == 2


@pytest.mark.parametrize("failure", ["truncated", "schema", "duplicate", "licence", "too_small"])
def test_failed_import_preserves_previous_snapshot(tmp_path, monkeypatch, failure):
    files, metadata = fixture_files(tmp_path)
    target = tmp_path / "addresses.sqlite"
    publish_snapshot(files, metadata, target, min_rows=1)
    before = target.read_bytes()
    if failure == "truncated":
        files[addresses.PREMISES_RESOURCE].write_text("KODS\n")
    elif failure == "schema":
        files, metadata = fixture_files(tmp_path, premises=[{"KODS": "111000001"}])
    elif failure == "duplicate":
        files, metadata = fixture_files(tmp_path, premises=[PREMISES, PREMISES])
    elif failure == "licence":
        metadata["license_id"] = "restricted"
    with pytest.raises((ValueError, sqlite3.IntegrityError)):
        publish_snapshot(files, metadata, target, min_rows=2 if failure == "too_small" else 1)
    assert target.read_bytes() == before
    assert not list(tmp_path.glob("*.sqlite.tmp"))
    offline(monkeypatch, target)
    assert addresses.resolve_address("111000001")["status"] == "resolved"


@pytest.mark.parametrize("present", [True, False])
def test_missing_or_corrupt_local_snapshot_does_not_fall_back_to_network(
    tmp_path, monkeypatch, present
):
    target = tmp_path / "addresses.sqlite"
    if present:
        target.write_text("corrupt file")
    offline(monkeypatch, target)
    result = addresses.resolve_address("101000001")
    assert result["status"] == "unavailable"
    assert result["reason"] == "local_snapshot_unavailable"
    assert result["map_point"] is None
    assert target.exists() == present


def test_inactive_premises_and_invalid_parent_remain_unresolved(tmp_path, monkeypatch):
    files, metadata = fixture_files(
        tmp_path,
        premises=[
            PREMISES,
            {**PREMISES, "KODS": "111000002", "STATUSS": "DEL"},
            {**PREMISES, "KODS": "111000003", "VKUR_CD": "199999999"},
        ],
    )
    target = tmp_path / "addresses.sqlite"
    publish_snapshot(files, metadata, target, min_rows=1)
    offline(monkeypatch, target)
    for code in ["111000002", "111000003"]:
        result = addresses.resolve_address(code)
        assert result["status"] == "unresolved"
        assert result["map_point"] is None
