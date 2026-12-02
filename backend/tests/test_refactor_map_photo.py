import threading

from atlas import map_photo as photo


class Reply:
    def __init__(self, status_code, content=b""):
        self.status_code = status_code
        self.content = content


TILE = b"RIFF" + bytes(8) + b"WEBPtile"


def isolate(monkeypatch, tmp_path, upstream):
    monkeypatch.setattr(photo, "CACHE", tmp_path)
    monkeypatch.setattr(photo, "_MISSING", {})
    monkeypatch.setattr(photo, "_client", upstream)
    photo._MEMORY.clear()


def test_source_404_is_remembered_in_memory_and_as_an_empty_file(monkeypatch, tmp_path):
    calls = []

    class Upstream:
        def get(self, url):
            calls.append(url)
            return Reply(404)

    isolate(monkeypatch, tmp_path, Upstream())
    assert photo.fetch_tile(10, 1, 2) is None
    assert photo.tile_path(10, 1, 2).read_bytes() == b""
    assert "10/1/2" in photo._MISSING
    photo._MISSING.clear()  # a restart: the empty file alone still answers
    assert photo.fetch_tile(10, 1, 2) is None
    assert len(calls) == 1 and not photo._FLIGHTS


def test_concurrent_callers_share_one_upstream_request(monkeypatch, tmp_path):
    release = threading.Event()
    calls = []

    class Upstream:
        def get(self, url):
            calls.append(url)
            release.wait(5)
            return Reply(200, TILE)

    isolate(monkeypatch, tmp_path, Upstream())
    results = []
    owner = threading.Thread(target=lambda: results.append(photo.fetch_tile(11, 3, 4)))
    owner.start()
    while not photo._FLIGHTS:
        threading.Event().wait(0.005)
    photo._MEMORY.clear()
    follower = threading.Thread(target=lambda: results.append(photo.fetch_tile(11, 3, 4)))
    follower.start()
    release.set()
    owner.join(5)
    follower.join(5)
    assert results == [TILE, TILE] and len(calls) == 1 and not photo._FLIGHTS


def test_waiting_caller_reports_a_failed_shared_request(monkeypatch, tmp_path):
    isolate(monkeypatch, tmp_path, object())
    flight = threading.Event()
    flight.set()
    photo._FLIGHTS["12/5/6"] = flight
    try:
        try:
            photo.fetch_tile(12, 5, 6)
        except RuntimeError as error:
            assert str(error) == "photo tile unavailable"
        else:
            raise AssertionError("expected the shared failure")
    finally:
        photo._FLIGHTS.pop("12/5/6", None)


def test_unexpected_upstream_body_is_an_error_and_not_stored(monkeypatch, tmp_path):
    class Upstream:
        def get(self, url):
            return Reply(200, b"<html>")

    isolate(monkeypatch, tmp_path, Upstream())
    try:
        photo.fetch_tile(9, 1, 1)
    except RuntimeError as error:
        assert "HTTP 200" in str(error)
    else:
        raise AssertionError("expected an upstream error")
    assert not photo.tile_path(9, 1, 1).exists() and not photo._FLIGHTS
