import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from atlas import refresh
from atlas.maps.context import heating_arrears, utilities
from atlas.maps.context import import_heating_arrears as importer
from atlas.maps.context.listed_address import RegisterStreets
from atlas.refresh_sources import BY_NAME

URL = "https://www.rs.lv/sites/default/files/page_file/paradi_test.pdf"
STREETS = RegisterStreets(
    [
        "annas parauga iela 7",
        "annas parauga iela 7a",
        "jāņa testiņa iela 3",
        "jura testiņa iela 9",
        "piemēru 2. līnija 5a",
        "piemēru iela 48",
        "piemēru iela 48a",
        "piemēru iela 60a k-1",
        "piemēru gatve 90",
        "piemēru iela 70",  # two register addresses share this key
        "piemēru iela 70",
        "brīvības iela 10",
        "brīvības iela 200e",
        "brīvības gatve 193",
        "brīvības gatve 195",
        "brīvības gatve 901",
    ]
)


@pytest.mark.parametrize(
    ("listed", "key"),
    [
        ("Piemēru iela 48", "piemēru iela 48"),
        ("Piemēru iela 48A", "piemēru iela 48a"),
        ("Piemēru iela 48 A", "piemēru iela 48a"),
        ("Piemēru iela 60 A k-1", "piemēru iela 60a k-1"),
        ("A.Parauga iela 7", "annas parauga iela 7"),
        ("A. Parauga iela 7A", "annas parauga iela 7a"),
        ("Piemēru 2.līnija 5A", "piemēru 2. līnija 5a"),
        ("Brīvības iela 10", "brīvības iela 10"),
        ("Brīvības iela 901", "brīvības gatve 901"),
    ],
)
def test_a_listed_address_finds_its_one_register_building(listed, key):
    assert STREETS.find(listed) == key


@pytest.mark.parametrize(
    "listed",
    [
        "J.Testiņa iela 3",  # two streets fit the initial, even though only one has this number
        "B.Parauga iela 7",  # no street with this initial
        "A.Parauga iela 8",  # the street is certain, the building is not in the register
        "A.Parauga gatve 7",  # another street type
        "Piemēru iela 90",  # only the Brīvības road continues under another name
        "Piemēru iela 48, 48A",  # one amount for two buildings
        "Piemēru iela 48 lit.1",
        "Piemēru iela 70",
        "Brīvības iela 195",  # both names have numbers around here
        "Brīvības iela 902",
    ],
)
def test_an_uncertain_address_is_left_out(listed):
    assert STREETS.find(listed) is None


def report(rows, as_of=None):
    as_of = as_of or date.today().replace(day=1)
    lines = [f"{address}          {amount}" for address, amount in rows]
    return "\n".join([f"Parādi uz {as_of:%d.%m.%Y}.", *lines])


ROWS = [("A.Parauga iela 7", "123.45"), ("Piemēru iela 48A", "987.65"), ("Piemēru iela 48", "1.00")]


@pytest.fixture
def source(monkeypatch, tmp_path):
    """The importer on a temporary folder; set ``source["text"]`` to change what is published."""
    state = {"text": report(ROWS)}
    monkeypatch.setattr(heating_arrears, "SNAPSHOT_DIR", tmp_path)
    monkeypatch.setattr(importer, "SNAPSHOT_DIR", tmp_path)
    monkeypatch.setattr(importer, "MIN_ROWS", 2)
    monkeypatch.setattr(importer, "register_streets", lambda: STREETS)
    monkeypatch.setattr(importer, "download", lambda: (state["text"], URL))
    return state


def test_counts_and_sums_cover_every_row():
    rows = [
        *ROWS,
        ("Piemēru iela 60A k-1", "10.00"),
        ("Piemēru iela 60 A k-1", "20.00"),
        ("Piemēru iela 1, 1A", "5.00"),
    ]
    snapshot = importer.build_snapshot(report(rows), URL, STREETS, datetime.now(UTC))
    assert snapshot["statistics"] == {
        "rows": 6,
        "placed_rows": 3,
        "unplaced_rows": 3,
        "sum_eur": 1147.1,
        "placed_sum_eur": 1112.1,
    }
    # Two rows for one building are neither added up nor chosen between.
    assert "piemēru iela 60a k-1" not in snapshot["buildings"]


def test_a_row_that_cannot_be_read_stops_the_import():
    with pytest.raises(ValueError, match="Unreadable row"):
        importer.build_snapshot(
            report([*ROWS, ("Piemēru iela 60", "1.234,56")]), URL, STREETS, datetime.now(UTC)
        )


def test_lookup_answers_listed_and_not_listed_with_the_lists_date(source):
    assert importer.main([]) == 0
    listed = heating_arrears.lookup("Annas Parauga iela 7 - 12, Rīga, LV-1001")
    assert listed["status"] == "listed" and listed["checkOverdue"] is False
    assert listed["record"]["amount"] == 123.45
    assert listed["record"]["address"] == "A.Parauga iela 7"
    assert listed["record"]["asOf"] == date.today().replace(day=1).isoformat()
    # A neighbour never inherits the amount, and its absence is said out loud.
    missing = heating_arrears.lookup("Annas Parauga iela 7A, Rīga, LV-1001")
    assert missing["status"] == "not-listed" and "record" not in missing
    assert missing["asOf"] == listed["asOf"] and missing["unplacedRows"] == 0
    assert heating_arrears.lookup("Annas Parauga iela 7, Jelgava, LV-3001") is None


def test_place_answer_separates_the_amount_from_the_status(source, monkeypatch):
    monkeypatch.setattr(utilities, "_tariffs", lambda: {"records": [], "source": {"name": "SPRK"}})
    importer.main([])
    result = utilities.utilities_for_address("Piemēru iela 48, Rīga")
    assert [debt["amount"] for debt in result["debts"]] == [1.0]
    assert result["heatingArrears"]["status"] == "listed"
    result = utilities.utilities_for_address("Piemēru iela 49, Rīga")
    assert result["debts"] == [] and result["heatingArrears"]["status"] == "not-listed"


def test_a_visitor_never_fetches_the_list(source, monkeypatch):
    monkeypatch.setattr(utilities, "fetch", lambda url: pytest.fail("Lookup reached the network"))
    assert heating_arrears.lookup("Piemēru iela 48, Rīga") == {
        "provider": "Rīgas Siltums",
        "status": "unavailable",
    }


def test_public_mode_hides_the_list_until_permission_is_recorded(source, monkeypatch):
    importer.main([])
    monkeypatch.setenv("ATLAS_PUBLIC_MODE", "true")
    monkeypatch.delenv("ATLAS_UTILITY_DEBTS_APPROVED", raising=False)
    assert heating_arrears.lookup("Piemēru iela 48, Rīga") is None
    monkeypatch.setenv("ATLAS_UTILITY_DEBTS_APPROVED", "true")
    assert heating_arrears.lookup("Piemēru iela 48, Rīga")["status"] == "listed"


def _unreachable():
    raise TimeoutError("Test network unavailable")


def test_a_failed_fetch_keeps_the_last_good_list_however_old(source, monkeypatch, tmp_path, capsys):
    importer.main([])
    path = tmp_path / heating_arrears.ACTIVE
    snapshot = json.loads(path.read_text())
    snapshot["checked_at"] = (datetime.now(UTC) - timedelta(days=30)).isoformat()
    path.write_text(json.dumps(snapshot))
    monkeypatch.setattr(importer, "download", _unreachable)
    assert importer.main([]) == 1
    assert "last good list stays: Test network unavailable" in capsys.readouterr().err
    answer = heating_arrears.lookup("Piemēru iela 48, Rīga")
    assert answer["record"]["amount"] == 1.0 and answer["checkOverdue"] is True


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        (report(ROWS[:2]), "only 2 rows"),
        (report([*ROWS[:1], ("Cita iela 1", "1.00"), ("Cita iela 2", "1.00")]), "match the reg"),
        (report(ROWS, date.today() - timedelta(days=60)), "older than the published"),
        (report(ROWS, date.today() - timedelta(days=90)), "stopped publishing"),
        ("Lapa nav atrasta", "no source date"),
    ],
)
def test_an_implausible_list_never_replaces_the_good_one(source, tmp_path, capsys, text, reason):
    importer.main([])
    good = (tmp_path / heating_arrears.ACTIVE).read_bytes()
    source["text"] = text
    assert importer.main([]) == 1
    assert reason in capsys.readouterr().err
    assert (tmp_path / heating_arrears.ACTIVE).read_bytes() == good


def test_a_checked_smaller_list_can_be_accepted_and_a_dry_run_publishes_nothing(source, tmp_path):
    importer.main([])
    source["text"] = report(ROWS[:2])
    assert importer.main(["--accept-smaller", "--dry-run"]) == 0
    assert heating_arrears.load()["statistics"]["rows"] == 3
    assert importer.main(["--accept-smaller"]) == 0
    assert json.loads((tmp_path / heating_arrears.ACTIVE).read_text())["statistics"]["rows"] == 2


def test_the_scheduled_refresh_reports_a_failed_import(source, monkeypatch, tmp_path, capfd):
    """The real registry entry, run like the timer does, against a publisher that does not answer."""
    monkeypatch.setattr(refresh, "STATE_DIR", tmp_path / "state")
    refresh.set_approved({"heating-arrears"})
    monkeypatch.setenv("ATLAS_ADDRESS_REGISTER_PATH", str(tmp_path / "missing.sqlite"))
    # A closed local port as proxy: the importer's subprocess can never reach the real publisher.
    monkeypatch.setenv("https_proxy", "http://127.0.0.1:9")
    monkeypatch.delenv("ATLAS_REFRESH_ALERT_URL", raising=False)
    assert [s.name for s in refresh.due_sources()] == ["heating-arrears"]
    assert refresh.main(["due"]) == 1
    error = capfd.readouterr().err
    assert "needs attention" in error and "- heating-arrears: failed" in error
    assert "the last good list stays" in error
    assert refresh.problems()[0][0] == "heating-arrears"


def test_the_list_is_checked_daily():
    assert BY_NAME["heating-arrears"].cadence == "daily"
    assert Path(BY_NAME["heating-arrears"].measure.removeprefix("file:")).name == (
        heating_arrears.ACTIVE
    )
