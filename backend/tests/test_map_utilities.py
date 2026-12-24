import json
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from atlas.maps.context import building_identity, utilities


def _tariff_html():
    def cell(value, **extra):
        return {"value": value, **extra}

    rows = [
        [
            cell("Testa siltums"),
            cell("104,16", href="https://www.sprk.gov.lv/lv/example"),
            None,
            cell("56.87 24.18"),
            None,
            cell("104,16 EUR/MWh (bez PVN)"),
            cell("Darbības teritorija: Katlakalns"),
        ],
        [
            cell("Cits siltums"),
            cell("80,96"),
            None,
            cell("56.95 24.13-invalid"),
            None,
            cell("80,96 EUR/MWh"),
            cell("Darbības teritorija: Rīga"),
        ],
    ]
    return (
        "window.infographicData="
        + json.dumps(
            {
                "updatedAt": "2026-10-01T11:50:12.000Z",
                "elements": {
                    "content": {
                        "content": {
                            "entities": {"chart": {"props": {"chartData": {"data": [rows]}}}}
                        }
                    }
                },
            }
        )
        + ";"
    )


def test_tariff_source_keeps_date_tax_scope_and_real_coordinates():
    data = utilities.parse_tariffs(_tariff_html())
    assert len(data["records"]) == 2
    tariff = data["records"][0]
    assert tariff["tariff"] == 104.16
    assert tariff["geometry"]["coordinates"] == [24.18, 56.87]
    assert tariff["scope"] == "service-area"
    assert tariff["vat"] == "excluded"
    assert data["records"][1]["geometry"] is None
    assert data["records"][1]["vat"] == "unspecified"
    assert data["source"]["updatedAt"] == "2026-10-01T11:50:12.000Z"


def test_tariffs_require_source_date():
    with pytest.raises(ValueError):
        utilities.parse_tariffs(_tariff_html().replace("2026-10-01T11:50:12.000Z", ""))


def test_exact_riga_building_identity_preserves_corpus_and_rejects_city_collision():
    assert (
        building_identity.building_key("Brīvības iela 48 - 21, Rīga, LV-1011", True)
        == "brīvības iela 48"
    )
    assert building_identity.building_key("Rīga, Testa iela 8 k-1", True) == "testa iela 8 k-1"
    assert building_identity.building_key("Testa iela 8, Rīgas nov.", True) is None
    assert building_identity.building_key("Testa iela 8, Jelgava, LV-3001", True) is None
    assert building_identity.building_key("Testa iela 8, 8A") is None
    assert building_identity.building_key("Testa iela 8", True) is None


def test_debt_amounts_are_dated_building_totals_without_duplicate_guessing():
    source_date = date.today().replace(day=1).strftime("%d.%m.%Y")
    data = utilities.parse_debts(
        f"Parādi uz {source_date}.\nTesta iela 1     1 234.56\nTesta iela 2     0.00\nTesta iela 3, 3A     800.00\nTesta iela 4     12.00\nTesta iela 4     14.00",
        "https://www.rs.lv/example.pdf",
        "rs",
    )
    assert data["records"]["testa iela 1"]["amount"] == 1234.56
    assert data["records"]["testa iela 1"]["scope"] == "building-total"
    assert "testa iela 2" not in data["records"]
    assert "testa iela 3" not in data["records"]
    assert data["records"]["testa iela 4"] is None


def test_debt_snapshot_without_header_date_is_unusable():
    with pytest.raises(ValueError):
        utilities.parse_debts("Testa iela 1     1234.56", "https://www.rs.lv/example.pdf", "rs")


def test_ru_publication_preserves_repayment_context_and_riga_scope():
    d = date.today().replace(day=1).strftime("%d.%m.%Y")
    result = utilities.parse_debts(
        f"Uz {d}\nTesta iela 1, Rīga, LV-1001    40.50",
        "https://www.rigasudens.lv/example.pdf",
        "ru",
        "repayment-agreement",
    )
    row = result["records"]["testa iela 1"]
    assert row["kind"] == "repayment-agreement"
    assert row["provider"] == "Rīgas ūdens"


def test_publication_links_cannot_change_host_or_fetch_arbitrary_documents():
    html = '<a href="https://evil.example/paradi.pdf">report</a><a href="/sites/default/files/page_file/paradi_uz_01_09_2026.pdf">report</a><a href="/admin/paradi.pdf">report</a>'
    result = utilities._pdf_links(html, utilities.RS_PAGE, "rs")
    assert result == [
        (
            "https://www.rs.lv/sites/default/files/page_file/paradi_uz_01_09_2026.pdf",
            "reported-debt",
        )
    ]


def test_context_uses_exact_locality_and_does_not_request_debts_outside_riga(monkeypatch):
    monkeypatch.setattr(utilities, "_tariffs", lambda: utilities.parse_tariffs(_tariff_html()))
    calls = []

    def debt(provider):
        calls.append(provider)
        raise RuntimeError("Unavailable")

    monkeypatch.setattr(utilities, "_debts", debt)
    result = utilities.utilities_for_address(
        "Kameņu iela 9, Katlakalns, Ķekavas pag., Ķekavas nov."
    )
    assert [t["territory"] for t in result["tariffs"]] == ["Katlakalns"]
    assert result["debts"] == []
    assert calls == []
    result = utilities.utilities_for_address("Testa iela 1, Rīga, LV-1001")
    assert result["debts"] == []
    assert {s["name"] for s in result["sources"] if s["status"] == "unavailable"} == {
        "Rīgas Siltums"
    }


def test_public_mode_omits_unlicensed_debt_lists_until_permission_is_recorded(monkeypatch):
    monkeypatch.setattr(utilities, "_tariffs", lambda: utilities.parse_tariffs(_tariff_html()))
    calls = []

    def debt(provider):
        calls.append(provider)
        return {"snapshots": [], "source": {"name": provider}}

    monkeypatch.setattr(utilities, "_debts", debt)
    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "true")
    monkeypatch.delenv("ATLAS_UTILITY_DEBTS_APPROVED", raising=False)
    result = utilities.utilities_for_address("Testa iela 1, Rīga, LV-1001")
    assert calls == [] and result["debts"] == []
    assert {s["name"] for s in result["sources"]} == {"SPRK"}
    monkeypatch.setenv("ATLAS_UTILITY_DEBTS_APPROVED", "true")
    utilities.utilities_for_address("Testa iela 1, Rīga, LV-1001")
    assert sorted(calls) == ["rs"]  # Rīgas ūdens is paused: its debt list is no longer published


def test_tariff_endpoint_clips_to_bbox_and_rejects_invalid_bounds(monkeypatch):
    monkeypatch.setattr(utilities, "_tariffs", lambda: utilities.parse_tariffs(_tariff_html()))
    app = FastAPI()
    app.include_router(utilities.router)
    client = TestClient(app)
    response = client.get("/api/v1/map/utilities/tariffs", params={"bbox": "24,56,25,57"})
    assert response.status_code == 200
    assert len(response.json()["features"]) == 1
    assert response.json()["features"][0]["properties"]["tariff"] == 104.16
    assert (
        client.get("/api/v1/map/utilities/tariffs", params={"bbox": "nan,56,25,57"}).status_code
        == 400
    )
    assert (
        client.get("/api/v1/map/utilities/tariffs", params={"bbox": "25,56,24,57"}).status_code
        == 400
    )


def test_similar_building_numbers_never_inherit_each_others_debts(monkeypatch):
    monkeypatch.setattr(utilities, "_tariffs", lambda: utilities.parse_tariffs(_tariff_html()))
    d = date.today().replace(day=1).strftime("%d.%m.%Y")
    snapshot = utilities.parse_debts(
        f"Parādi uz {d}\nBrīvības iela 48     123.45\nBrīvības iela 48A     987.65\nBrīvības iela 49     -50.00\nBrīvības iela 50     0.00",
        "https://www.rs.lv/example.pdf",
        "rs",
    )
    monkeypatch.setattr(
        utilities,
        "_debts",
        lambda provider: {
            "snapshots": [snapshot] if provider == "rs" else [],
            "source": {"name": provider},
        },
    )
    for address, expected in [
        ("Brīvības iela 48, Rīga", 123.45),
        ("Brīvības iela 48A, Rīga", 987.65),
        ("Brīvības iela 48 - 2, Rīga", 123.45),
    ]:
        result = utilities.utilities_for_address(address)
        assert [d["amount"] for d in result["debts"]] == [expected]
        assert result["debts"][0]["scope"] == "building-total"
    for address in [
        "Brīvības iela 48-2, Rīga",
        "Brīvības iela 48, Rīgas nov.",
        "Brīvības iela 48, Jelgava",
        "Brīvības iela 49, Rīga",
        "Brīvības iela 50, Rīga",
    ]:
        assert utilities.utilities_for_address(address)["debts"] == []


def test_ru_repayment_balance_is_not_mislabelled_as_an_overdue_total():
    d = date.today().replace(day=1).strftime("%d.%m.%Y")
    snapshot = utilities.parse_debts(
        f"Atlikums uz {d}\nTesta iela 1, Rīga, LV-1001    40.50   kavē",
        "https://www.rigasudens.lv/example.pdf",
        "ru",
        "repayment-agreement",
    )
    row = snapshot["records"]["testa iela 1"]
    assert row["amount"] == 40.5
    assert row["scope"] == "building-repayment-balance"
    assert row["repaymentDelayed"] is True


@pytest.fixture
def isolated_snapshots(monkeypatch, tmp_path):
    monkeypatch.setattr(utilities, "_CACHE", {})
    monkeypatch.setattr(utilities, "_CACHE_DIR", tmp_path)
    return tmp_path


def test_fresh_verified_snapshot_survives_restart_without_network(isolated_snapshots):
    original = utilities._cached("tariffs", lambda: utilities.parse_tariffs(_tariff_html()))
    assert (isolated_snapshots / "tariffs.json").exists()
    utilities._CACHE.clear()

    def offline():
        raise AssertionError("Fresh persisted source must not fetch again")

    recovered = utilities._cached("tariffs", offline)
    assert recovered == original
    assert not recovered["source"].get("stale")


def test_expired_verified_snapshot_is_explicitly_stale_on_source_failure(isolated_snapshots):
    original = utilities.parse_tariffs(_tariff_html())
    original["source"]["fetchedAt"] = (datetime.now(UTC) - timedelta(hours=7)).isoformat()
    utilities._write_snapshot("tariffs", original)

    def offline():
        raise TimeoutError("Test network unavailable")

    recovered = utilities._cached("tariffs", offline)
    assert recovered["source"]["stale"] is True
    assert recovered["source"]["fetchedAt"] == original["source"]["fetchedAt"]
    assert recovered["source"]["updatedAt"] == original["source"]["updatedAt"]
    assert recovered["records"] == original["records"]


def test_snapshots_older_than_24h_cannot_be_an_unbounded_fallback(isolated_snapshots):
    old = utilities.parse_tariffs(_tariff_html())
    old["source"]["fetchedAt"] = (datetime.now(UTC) - timedelta(hours=25)).isoformat()
    utilities._write_snapshot("tariffs", old)

    def offline():
        raise TimeoutError("Test network unavailable")

    with pytest.raises(TimeoutError):
        utilities._cached("tariffs", offline)


def test_corrupt_disk_snapshot_is_replaced_by_verified_source(isolated_snapshots):
    (isolated_snapshots / "tariffs.json").write_text('{"partial":')
    result = utilities._cached("tariffs", lambda: utilities.parse_tariffs(_tariff_html()))
    assert len(result["records"]) == 2
    assert json.loads((isolated_snapshots / "tariffs.json").read_text())["version"] == 1


def test_partial_and_stale_utility_responses_are_not_http_cached(monkeypatch):
    app = FastAPI()
    app.include_router(utilities.router)
    client = TestClient(app)
    for state in ["unavailable", "stale"]:
        monkeypatch.setattr(
            utilities,
            "utilities_for_address",
            lambda _, state=state: {"tariffs": [], "debts": [], "sources": [{"status": state}]},
        )
        response = client.get("/api/v1/map/utilities", params={"address": "Testa iela 1, Rīga"})
        assert response.headers["cache-control"] == "no-store"
    data = utilities.parse_tariffs(_tariff_html())
    data["source"]["stale"] = True
    monkeypatch.setattr(utilities, "_tariffs", lambda: data)
    assert client.get("/api/v1/map/utilities/tariffs").headers["cache-control"] == "no-store"


def test_concurrent_requests_only_refresh_one_provider_once(isolated_snapshots):
    import time
    from concurrent.futures import ThreadPoolExecutor

    calls = []

    def source():
        calls.append(True)
        time.sleep(0.02)
        return utilities.parse_tariffs(_tariff_html())

    with ThreadPoolExecutor(max_workers=8) as pool:
        values = list(pool.map(lambda _: utilities._cached("tariffs", source), range(16)))
    assert len(calls) == 1
    assert all(len(value["records"]) == 2 for value in values)


def test_redirects_are_followed_only_on_the_same_official_https_host():
    from urllib.request import HTTPRedirectHandler, Request

    handler = next(h for h in utilities._HTTP.handlers if isinstance(h, HTTPRedirectHandler))
    request = Request(utilities.RU_PAGE)
    # rigasudens.lv now answers the old debt page with 301 -> its own home page.
    followed = handler.redirect_request(
        request, None, 301, "Moved", {}, "https://www.rigasudens.lv/"
    )
    assert followed is not None and followed.full_url == "https://www.rigasudens.lv/"
    for target in (
        "http://www.rigasudens.lv/",
        "https://rigasudens.example/",
        "https://www.rs.lv/saturs/x",
    ):
        assert handler.redirect_request(request, None, 301, "Moved", {}, target) is None
