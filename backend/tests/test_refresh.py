import importlib.util
import json
import threading
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from atlas import refresh
from atlas.refresh_sources import Source


@pytest.fixture
def root(tmp_path):
    """A fake repository root whose backend/ holds tiny importer modules."""
    backend = tmp_path / "backend"
    backend.mkdir()
    (backend / "ok_importer.py").write_text("print('imported 3 rows')\n")
    (backend / "failing_importer.py").write_text(
        "import sys\nprint('HTTP Error 503: Service Unavailable')\nsys.exit(1)\n"
    )
    (backend / "slow_importer.py").write_text("import time\ntime.sleep(10)\n")
    (backend / "shrinking_importer.py").write_text("open('store.bin', 'wb').write(b'x' * 10)\n")
    return tmp_path


def source(name, module, **kwargs):
    return Source(name, (module,), "daily", "test", **kwargs)


def test_successful_run_is_recorded_with_its_log(root):
    state = root / "state"
    record = refresh.run_source(source("a", "ok_importer"), state, root)
    assert record["status"] == "ok" and record["exit_code"] == 0 and record["error"] is None
    assert "imported 3 rows" in Path(record["log"]).read_text()
    assert refresh.runs(state) == [record]


def test_failure_keeps_the_error_tail(root):
    record = refresh.run_source(source("a", "failing_importer"), root / "state", root)
    assert record["status"] == "failed" and record["exit_code"] == 1
    assert "HTTP Error 503" in record["error"]


def test_timeout_is_its_own_status(root):
    record = refresh.run_source(source("a", "slow_importer", timeout=1), root / "state", root)
    assert record["status"] == "timeout" and record["exit_code"] is None


def test_successful_run_that_loses_most_of_its_data_is_shrunk(root):
    (root / "store.bin").write_bytes(b"x" * 100)
    record = refresh.run_source(
        source("a", "shrinking_importer", measure="file:store.bin"), root / "state", root
    )
    assert (record["status"], record["before"], record["after"]) == ("shrunk", 100, 10)


def test_growth_or_a_first_import_is_not_shrinkage(root):
    record = refresh.run_source(
        source("a", "shrinking_importer", measure="file:store.bin"), root / "state", root
    )
    assert (record["status"], record["before"], record["after"]) == ("ok", None, 10)


def test_a_source_is_skipped_when_what_it_runs_after_failed(root, monkeypatch):
    first, second = (
        source("first", "failing_importer"),
        source("second", "ok_importer", after=("first",)),
    )
    monkeypatch.setattr(refresh, "SOURCES", (first, second))
    results = refresh.run_many([second, first], root / "state", root)
    assert [(r["source"], r["status"]) for r in results] == [
        ("first", "failed"),
        ("second", "skipped"),
    ]


def record(name, status, when):
    return {"source": name, "status": status, "started_at": when.isoformat()}


def write_runs(state, *records):
    state.mkdir(parents=True, exist_ok=True)
    (state / "runs.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records) + "not json\n")


def test_nothing_is_due_without_owner_approval(tmp_path):
    assert refresh.due_sources(state_dir=tmp_path) == []
    refresh.set_approved({"sanctions"}, tmp_path)
    assert [s.name for s in refresh.due_sources(state_dir=tmp_path)] == ["sanctions"]


def test_due_follows_cadence_and_backs_off_after_failure(tmp_path):
    now = datetime(2026, 12, 2, 12, tzinfo=UTC)
    refresh.set_approved({"sanctions", "ip-rights", "deminimis"}, tmp_path)
    write_runs(
        tmp_path,
        record("sanctions", "ok", now - timedelta(hours=3)),  # daily, fresh
        record("ip-rights", "ok", now - timedelta(days=8)),  # weekly, due
        record("deminimis", "ok", now - timedelta(days=9)),
        record("deminimis", "failed", now - timedelta(hours=1)),  # due, but just failed: wait
    )
    assert [s.name for s in refresh.due_sources(now, tmp_path)] == ["ip-rights"]
    later = now + refresh.RETRY_AFTER
    assert [s.name for s in refresh.due_sources(later, tmp_path)] == ["ip-rights", "deminimis"]


def test_status_reports_failed_stale_and_never_run_approved_sources(tmp_path):
    now = datetime(2026, 12, 2, 12, tzinfo=UTC)
    refresh.set_approved({"sanctions", "ip-rights", "cadastre", "vacancies"}, tmp_path)
    write_runs(
        tmp_path,
        record("sanctions", "ok", now - timedelta(days=1)),
        record("sanctions", "shrunk", now - timedelta(hours=2)),
        record("ip-rights", "ok", now - timedelta(days=15)),
        record("vacancies", "ok", now - timedelta(hours=5)),
        record("licences-ptac", "failed", now),  # not approved: not reported
    )
    found = dict(refresh.problems(now, tmp_path))
    assert set(found) == {"sanctions", "ip-rights", "cadastre"}
    assert (
        "shrunk" in found["sanctions"]
        and "stale" in found["ip-rights"]
        and found["cadastre"] == "never refreshed"
    )


def test_alert_posts_to_the_webhook_and_survives_a_dead_one(monkeypatch, capsys):
    received = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            received.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.handle_request, daemon=True).start()
    monkeypatch.setenv("ATLAS_REFRESH_ALERT_URL", f"http://127.0.0.1:{server.server_port}/hook")
    refresh.alert(["- sanctions: failed"])
    server.server_close()
    assert "- sanctions: failed" in received[0]["text"]
    monkeypatch.setenv("ATLAS_REFRESH_ALERT_URL", f"http://127.0.0.1:{server.server_port}/hook")
    refresh.alert(["- again"])  # nothing listens now: reported, not raised
    assert "Alert delivery failed" in capsys.readouterr().err


def test_registry_is_consistent_and_every_command_exists():
    names = [s.name for s in refresh.SOURCES]
    assert len(names) == len(set(names))
    for position, s in enumerate(refresh.SOURCES):
        assert s.cadence in refresh.CADENCE
        assert all(names.index(dependency) < position for dependency in s.after), s.name
        assert importlib.util.find_spec(s.command[0]) is not None, s.command[0]
        assert s.measure is None or s.measure.startswith(("file:", "SELECT count(*) FROM "))


def test_cli_refuses_unknown_sources_and_approval_round_trips(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(refresh, "STATE_DIR", tmp_path)
    with pytest.raises(SystemExit, match="Unknown source"):
        refresh.main(["approve", "nope"])
    assert refresh.main(["approve", "sanctions", "ip-rights"]) == 0
    assert refresh.main(["revoke", "ip-rights"]) == 0
    assert refresh.approved(tmp_path) == {"sanctions"}
    assert refresh.main(["status"]) == 1  # approved but never refreshed
    monkeypatch.setattr(refresh, "due_sources", list)
    assert refresh.main(["due"]) == 0 and "Nothing is due" in capsys.readouterr().out
