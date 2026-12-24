import io
import zipfile
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from atlas.maps.mobility import departures

RIGA = ZoneInfo("Europe/Riga")
# 2026-10-09 is a Friday.
FEED = {
    "routes.txt": "route_id,route_short_name,route_long_name,route_type\nr1,22,Centrs - Mežciems,3\nr2,,Rīga - Ogre,2\n",
    "stops.txt": "stop_id,stop_name\na,Pirmā\nb,Otrā\nc,Galapunkts\n",
    "trips.txt": (
        "route_id,service_id,trip_id,trip_headsign\n"
        "r1,week,t1,Mežciems\n"
        "r1,week,t2,Mežciems\n"
        "r1,sat,t3,Mežciems\n"
        "r2,week,t4,\n"
    ),
    "stop_times.txt": (
        "trip_id,stop_id,stop_sequence,arrival_time,departure_time,pickup_type\n"
        "t1,a,1,08:00:00,08:00:00,0\nt1,b,2,08:10:00,08:10:00,0\nt1,c,3,08:20:00,08:20:00,0\n"
        "t2,a,1,24:30:00,24:30:00,0\nt2,b,2,24:40:00,24:40:00,0\n"
        "t3,a,1,09:00:00,09:00:00,0\nt3,b,2,09:10:00,09:10:00,0\n"
        "t4,a,1,07:00:00,07:00:00,1\nt4,c,2,07:30:00,07:30:00,0\nt4,b,3,07:40:00,07:40:00,0\n"
    ),
    "calendar.txt": (
        "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n"
        "week,1,1,1,1,1,0,0,20261001,20261231\n"
        "sat,0,0,0,0,0,1,0,20261001,20261231\n"
    ),
    # Friday 16 October is a public holiday without service; Saturday 17th gets weekday service.
    "calendar_dates.txt": ("service_id,date,exception_type\nweek,20261016,2\nweek,20261017,1\n"),
}


def archive(**changes):
    files = {**FEED, **changes}
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as zipped:
        for name, body in files.items():
            if body is not None:
                zipped.writestr(name, body)
    return output.getvalue()


@pytest.fixture
def index(tmp_path):
    path = tmp_path / "publicTransport.sqlite"
    departures.build_index(
        archive(), "publicTransport", {"publisher": "Test", "licence": "CC0-1.0"}, path
    )
    return path


def lookup(path, stop, when):
    with departures.READ_ONLY.connect(path, timeout=2) as db:
        calendar = departures.Calendar(
            db.execute("SELECT service_id,start,end,days FROM services").fetchall(),
            db.execute("SELECT service_id,day,type FROM exceptions").fetchall(),
        )
        return departures.next_departures(db, calendar, stop, when)


def at(text):
    return datetime.fromisoformat(text).replace(tzinfo=RIGA)


def test_lists_only_the_next_hours_in_riga_time_with_headsigns(index):
    result = lookup(index, "a", at("2026-10-09T07:30"))
    assert [(d["route"], d["headsign"], d["time"], d["minutes"]) for d in result["departures"]] == [
        ("22", "Mežciems", "08:00", 30),
    ]
    assert result["upcoming"] == []


def test_times_past_midnight_belong_to_the_previous_service_day(index):
    result = lookup(index, "a", at("2026-10-10T00:10"))
    # 24:30 of Friday's service is 00:30 on Saturday; the Saturday service has 09:00 later.
    assert [(d["time"], d["day"]) for d in result["departures"]] == [("00:30", "")]
    assert result["upcoming"] == []


def test_calendar_dates_remove_and_add_service(index):
    holiday = lookup(index, "a", at("2026-10-16T07:30"))
    assert holiday["departures"] == []
    # The next service is the following day's, which got weekday service by exception.
    assert [(d["time"], d["day"]) for d in holiday["upcoming"]][:2] == [
        ("08:00", "rīt"),
        ("09:00", "rīt"),
    ]
    saturday = lookup(index, "a", at("2026-10-17T07:30"))
    assert [d["time"] for d in saturday["departures"]] == ["08:00", "09:00"]


def test_pickup_none_and_last_call_are_not_departures(index):
    # t4 does not allow boarding at a, and t1 ends at c.
    assert all(
        d["route"] != "Rīga - Ogre"
        for d in lookup(index, "a", at("2026-10-09T05:00"))["departures"]
    )
    rows = lookup(index, "c", at("2026-10-09T05:00"))["departures"]
    assert [(d["route"], d["time"]) for d in rows] == [("Rīga - Ogre", "07:30")]


def test_missing_headsign_falls_back_to_last_stop_and_route_name(index):
    row = lookup(index, "c", at("2026-10-09T05:00"))["departures"][0]
    assert (row["route"], row["headsign"]) == ("Rīga - Ogre", "Otrā")
    # At b the t4 call is the last one, so only t1 departs.
    rows = lookup(index, "b", at("2026-10-09T05:00"))["departures"]
    assert [(d["route"], d["time"]) for d in rows] == [("22", "08:10")]


def test_upcoming_is_offered_only_when_nothing_departs_soon(index):
    result = lookup(index, "a", at("2026-10-09T09:00"))
    assert result["departures"] == []
    assert [(d["time"], d["day"]) for d in result["upcoming"]] == [
        ("00:30", "rīt"),
        ("09:00", "rīt"),
    ]


def test_build_rejects_broken_references(tmp_path):
    with pytest.raises(ValueError, match="Missing GTFS trip or stop"):
        departures.build_index(
            archive(
                **{
                    "stop_times.txt": "trip_id,stop_id,stop_sequence,departure_time\nt1,zz,1,08:00:00\n"
                }
            ),
            "trains",
            {},
            tmp_path / "x.sqlite",
        )
    assert not list(tmp_path.glob("*stage*"))


def test_endpoint_reads_local_index_only(tmp_path, monkeypatch, index):
    monkeypatch.setattr(departures, "ROOT", tmp_path)
    app = FastAPI()
    app.include_router(departures.router)
    client = TestClient(app)
    assert client.get("/api/v1/map/departures/bogus/a").status_code == 404
    assert client.get("/api/v1/map/departures/trains/a").status_code == 503
    response = client.get("/api/v1/map/departures/publicTransport/a?at=2026-10-09T07:30")
    body = response.json()
    assert response.status_code == 200
    assert body["departures"][0]["time"] == "08:00"
    assert body["source"] == {"publisher": "Test", "licence": "CC0-1.0"}
    assert body["serviceUntil"] == "20261231" and body["expired"] is False
    assert (
        client.get("/api/v1/map/departures/publicTransport/a?at=2027-02-01T07:30").json()["expired"]
        is True
    )
    assert client.get("/api/v1/map/departures/publicTransport/a?at=nonsense").status_code == 400


def test_minutes_are_real_elapsed_time_across_the_autumn_dst_change(index):
    # Sunday 2026-10-25: clocks go back at 04:00 EEST. 02:45 EEST is 23:45Z.
    feed = archive(
        **{
            "calendar.txt": (
                "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n"
                "week,1,1,1,1,1,1,1,20261001,20261231\nsat,0,0,0,0,0,0,0,20261001,20261231\n"
            ),
            "calendar_dates.txt": "service_id,date,exception_type\n",
        }
    )
    path = index.with_name("daily.sqlite")
    departures.build_index(feed, "publicTransport", {}, path)
    result = lookup(path, "a", at("2026-10-25T02:45"))
    # 08:00 EET is 06:00Z: 6 h 15 min away (past the 6 h horizon), not 5 h 15 min by wall clock.
    assert result["departures"] == []
    eight = next(d for d in result["upcoming"] if d["time"] == "08:00")
    assert eight["minutes"] == 375


def test_service_day_starts_at_noon_minus_twelve_hours_on_dst_days():
    from datetime import UTC, date

    # Spring change 2026-03-29: noon EEST is 09:00Z, so the service day starts 21:00Z.
    assert departures._midnight(date(2026, 3, 29)) == datetime(2026, 3, 28, 21, tzinfo=UTC)
    assert departures._midnight(date(2026, 10, 9)) == datetime(2026, 10, 8, 21, tzinfo=UTC)


def test_route_without_short_or_long_name_is_labelled_by_its_identifier():
    routes = "route_id,route_short_name,route_type\nr1,,3\nr2,R,2\n"
    parsed, *_ = departures.read_feed(archive(**{"routes.txt": routes}))
    assert parsed["r1"][0] == "r1" and parsed["r2"][0] == "R"
