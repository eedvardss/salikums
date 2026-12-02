"""Address search ranking regressions (map search box and site-wide address search)."""

import json
import os
import sqlite3
from contextlib import nullcontext
from urllib.parse import parse_qs, urlparse

import pytest
from sqlalchemy import text

from atlas.addresses import context as addresses
from atlas.addresses import search_index
from atlas.addresses import service as maps
from atlas.companies import universal_search
from atlas.core.db import engine

LABELS = [
    "Krišjāņa Valdemāra iela 3/5, Valdemārpils, Talsu nov., LV-3260",
    "Krišjāņa Valdemāra iela 5A, Rīga, LV-1010",
    "Krišjāņa Valdemāra iela 5, Cēsis, Cēsu nov., LV-4101",
    "Krišjāņa Valdemāra iela 5, Daugavpils, LV-5401",
    "Krišjāņa Valdemāra iela 5, Rīga, LV-1010",
    "Krišjāņa Valdemāra iela 5 k-1, Rīga, LV-1010",
    "Krišjāņa Valdemāra iela 15, Rīga, LV-1010",
    "Brīvības iela 30/40, Liepāja, LV-3401",
    "Brīvības iela 40A, Rēzekne, LV-4601",
    "Brīvības iela 40, Balvi, Balvu nov., LV-4501",
    "Brīvības iela 40, Daugavpils, LV-5401",
    "Brīvības iela 40, Rīga, LV-1050",
    "Brīvības iela 140, Rīga, LV-1012",
    "Brīvības iela 4, Limbaži, Limbažu nov., LV-4001",
    "Āraišu iela 24A, Rīga, LV-1006",
    "Āraišu iela 24, Rīga, LV-1006",
    "Ambrakas iela 1, Valdemārpils, Talsu nov., LV-3260",
    "Valdemārpils iela 2, Talsi, Talsu nov., LV-3201",
    *[f"Testa iela {n}, Rīga, LV-1001" for n in range(1, 9)],
    *[f"Testa iela {n}, Daugavpils, LV-5401" for n in range(1, 4)],
]


@pytest.fixture
def local_index(tmp_path, monkeypatch):
    snapshot = tmp_path / "addresses.sqlite"
    with sqlite3.connect(snapshot) as db:
        db.executescript("""CREATE TABLE addresses(resource TEXT, code TEXT, data TEXT, PRIMARY KEY(resource, code));
                            CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT)""")
        rows = [
            {
                "KODS": str(101000000 + i),
                "TIPS_CD": "108",
                "STATUSS": "EKS",
                "STD": label,
                "DAT_MOD": "2025.01.01",
                "DAT_BEIG": "",
                "DD_N": "56.95",
                "DD_E": "24.1",
            }
            for i, label in enumerate(LABELS)
        ]
        rows.append(
            {
                **rows[0],
                "KODS": "109999999",
                "STD": "Krišjāņa Valdemāra iela 5, Rīga, LV-1010",
                "STATUSS": "DEL",
            }
        )
        db.executemany(
            "INSERT INTO addresses VALUES (?,?,?)",
            [
                (
                    addresses.BUILDING_RESOURCE,
                    row["KODS"],
                    json.dumps(row, ensure_ascii=False),
                )
                for row in rows
            ],
        )
        db.execute(
            "INSERT INTO metadata VALUES ('snapshot', ?)",
            (
                json.dumps(
                    {"schema_version": 1, "imported_at": "2026-10-04T15:44:52+00:00"}
                ),
            ),
        )
    monkeypatch.setenv("ATLAS_ADDRESS_REGISTER_PATH", str(snapshot))
    monkeypatch.delenv("ATLAS_PUBLIC_MODE", raising=False)
    monkeypatch.setattr(maps, "_search_cache", type(maps._search_cache)())
    index = tmp_path / "index.sqlite"
    info = search_index.build(index)
    assert info["entries"] == len(LABELS)
    monkeypatch.setattr(search_index, "INDEX", index)
    return index


def labels(query, limit=20):
    result = maps.search_addresses(query, limit)
    assert result["status"] == "available"
    return [item["label"] for item in result["items"]]


def test_exact_house_number_in_riga_beats_place_name_and_suffixes(local_index):
    found = labels("Krišjāņa Valdemāra iela 5")
    assert found[0] == "Krišjāņa Valdemāra iela 5, Rīga, LV-1010"
    # Without a city: Rīga, then larger places by address count; partial
    # number matches (3/5, 5A, korpuss) only after every exact number.
    assert found[1:3] == [
        "Krišjāņa Valdemāra iela 5, Daugavpils, LV-5401",
        "Krišjāņa Valdemāra iela 5, Cēsis, Cēsu nov., LV-4101",
    ]
    assert found.index(
        "Krišjāņa Valdemāra iela 3/5, Valdemārpils, Talsu nov., LV-3260"
    ) > found.index("Krišjāņa Valdemāra iela 5A, Rīga, LV-1010")
    assert all("15," not in label for label in found)


@pytest.mark.parametrize(
    "query",
    [
        "Krišjāņa Valdemāra iela 5 Rīga",
        "Rīga Krišjāņa Valdemāra 5",
        "riga, k valdemara 5",
    ],
)
def test_city_token_anywhere_filters_and_exact_number_precedes_letter_suffix(
    local_index, query
):
    assert labels(query)[:3] == [
        "Krišjāņa Valdemāra iela 5, Rīga, LV-1010",
        "Krišjāņa Valdemāra iela 5 k-1, Rīga, LV-1010",
        "Krišjāņa Valdemāra iela 5A, Rīga, LV-1010",
    ]


def test_typed_korpuss_is_the_exact_match(local_index):
    assert (
        labels("Valdemāra 5 k 1 Rīga")[0]
        == "Krišjāņa Valdemāra iela 5 k-1, Rīga, LV-1010"
    )


def test_brivibas_40_prefers_riga_and_never_matches_140_or_postcodes(local_index):
    found = labels("Brīvības iela 40")
    assert found[:3] == [
        "Brīvības iela 40, Rīga, LV-1050",
        "Brīvības iela 40, Daugavpils, LV-5401",
        "Brīvības iela 40, Balvi, Balvu nov., LV-4501",
    ]
    assert found.index("Brīvības iela 40A, Rēzekne, LV-4601") < found.index(
        "Brīvības iela 30/40, Liepāja, LV-3401"
    )
    assert not any("140" in label or "Limbaži" in label for label in found)


def test_araisu_24_exact_before_suffix(local_index):
    assert labels("Āraišu 24") == [
        "Āraišu iela 24, Rīga, LV-1006",
        "Āraišu iela 24A, Rīga, LV-1006",
    ]


def test_place_name_query_lists_that_place_before_a_street_with_the_same_name(
    local_index,
):
    assert labels("Valdemārpils") == [
        "Ambrakas iela 1, Valdemārpils, Talsu nov., LV-3260",
        "Krišjāņa Valdemāra iela 3/5, Valdemārpils, Talsu nov., LV-3260",
        "Valdemārpils iela 2, Talsi, Talsu nov., LV-3201",
    ]


def test_local_index_is_used_without_contacting_the_source_and_excludes_inactive(
    local_index, monkeypatch
):
    monkeypatch.setattr(
        maps, "_read_search_json", lambda url: pytest.fail("Local index must answer")
    )
    result = maps.search_addresses("Krišjāņa Valdemāra 5 Rīga", 2)
    assert result["has_more"] and len(result["items"]) == 2
    assert result["items"][0]["map_point"] == {
        "latitude": 56.95,
        "longitude": 24.1,
        "address_code": "101000004",
        "precision": "address",
    }
    assert result["source"]["observed_at"] == "2026-10-04T15:44:52+00:00"
    assert "109999999" not in json.dumps(result)


def test_missing_index_falls_back_to_source_with_ranked_order(monkeypatch, tmp_path):
    monkeypatch.delenv("ATLAS_PUBLIC_MODE", raising=False)
    monkeypatch.setattr(search_index, "INDEX", tmp_path / "missing.sqlite")
    rows = [
        {
            "KODS": 101000001 + i,
            "TIPS_CD": 108,
            "STATUSS": "EKS",
            "STD": label,
            "DD_N": 56.95,
            "DD_E": 24.1,
            "DAT_MOD": "2025-01-01",
            "DAT_BEIG": "",
        }
        for i, label in enumerate(LABELS[:6])
    ]
    calls = []

    def read(url):
        calls.append(url)
        if url.split("?")[0].endswith("package_show"):
            return {
                "success": True,
                "result": {
                    "license_id": "CC-BY-4.0",
                    "resources": [
                        {"id": addresses.BUILDING_RESOURCE},
                        {"id": addresses.PREMISES_RESOURCE},
                    ],
                },
            }
        return {"success": True, "result": {"records": rows}}

    monkeypatch.setattr(maps, "_read_search_json", read)
    monkeypatch.setattr(maps, "_search_cache", type(maps._search_cache)())
    monkeypatch.setattr(addresses, "_source_cache", None)
    found = [
        item["label"]
        for item in maps.search_addresses("Krišjāņa Valdemāra iela 5")["items"]
    ]
    assert found[:3] == [
        "Krišjāņa Valdemāra iela 5, Rīga, LV-1010",
        "Krišjāņa Valdemāra iela 5, Daugavpils, LV-5401",
        "Krišjāņa Valdemāra iela 5, Cēsis, Cēsu nov., LV-4101",
    ]
    sql = parse_qs(urlparse(calls[-1]).query)["sql"][0]
    assert "ORDER BY CASE WHEN" in sql and " 5(,|$)'" in sql and "Rīga" in sql


@pytest.mark.skipif(
    not os.environ.get("ATLAS_INTEGRATION"), reason="Requires local PostgreSQL"
)
def test_site_address_search_ranks_exact_house_and_riga_first(monkeypatch):
    with engine().connect() as conn:
        try:
            conn.execute(
                text(
                    "CREATE TEMP TABLE companies (registration_number text, status text, address text, data jsonb)"
                )
            )
            conn.execute(
                text(
                    "CREATE TEMP TABLE discovery_companies (registration_number text, search_address text)"
                )
            )
            addresses_ = [
                "Balvu nov., Balvi, Brīvības iela 140",
                "Rīga, Brīvības iela 111 - 40",
                "Rīga, Brīvības iela 40 - 10",
                "Rēzekne, Brīvības iela 40A",
                "Gulbenes nov., Gulbene, Brīvības iela 40",
                "Rīga, Brīvības iela 40",
                "Rīga, Krišjāņa Valdemāra iela 5A",
                "Rīga, Krišjāņa Valdemāra iela 5",
                "Talsu nov., Valdemārpils, Krišjāņa Valdemāra iela 3/5",
            ]
            for i, address in enumerate(addresses_):
                reg = f"4000000000{i}"
                conn.execute(
                    text(
                        "INSERT INTO companies VALUES (:reg, 'active', :address, jsonb_build_object('addressid', CAST(:code AS text)))"
                    ),
                    {"reg": reg, "address": address, "code": str(100000000 + i)},
                )
                conn.execute(
                    text("INSERT INTO discovery_companies VALUES (:reg, :search)"),
                    {"reg": reg, "search": universal_search.search_text(address)},
                )
            conn.commit()
            monkeypatch.setattr(
                universal_search,
                "engine",
                lambda: type("E", (), {"connect": lambda self: nullcontext(conn)})(),
            )
            monkeypatch.setattr(universal_search.discovery, "ready", lambda conn: None)
            monkeypatch.delenv("ATLAS_PUBLIC_MODE", raising=False)
            found = [
                row["address"]
                for row in universal_search.addresses("Brīvības iela 40", 10, 0)[
                    "items"
                ]
            ]
            assert found == [
                "Rīga, Brīvības iela 40",
                "Gulbenes nov., Gulbene, Brīvības iela 40",
                "Rīga, Brīvības iela 40 - 10",
                "Rēzekne, Brīvības iela 40A",
                "Rīga, Brīvības iela 111 - 40",
            ]
            found = [
                row["address"]
                for row in universal_search.addresses(
                    "Krišjāņa Valdemāra iela 5 Rīga", 10, 0
                )["items"]
            ]
            assert found == [
                "Rīga, Krišjāņa Valdemāra iela 5",
                "Rīga, Krišjāņa Valdemāra iela 5A",
            ]
        finally:
            # Temp tables would otherwise shadow real ones on the pooled connection.
            conn.invalidate()
