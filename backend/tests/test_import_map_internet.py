import json

from atlas.maps.context import import_internet as internet


def test_unverified_source_is_not_an_empty_coverage_snapshot():
    status = internet.source_status()
    assert status["available"] is False
    assert status["source"]["licence"] is None
    assert status["writesSnapshot"] is False
    assert "features" not in status and "count" not in status


def test_blocked_import_preserves_existing_snapshot(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    path = tmp_path / internet.OUTPUT
    path.parent.mkdir(parents=True)
    original = b'previous real snapshot'
    path.write_bytes(original)
    assert internet.main([]) == 2
    assert path.read_bytes() == original
    assert "unchanged" in capsys.readouterr().err


def test_status_command_has_no_output_files(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert internet.main(["--status"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["status"] == "source-unverified"
    assert status["checkedAt"] == "2026-10-04"
    assert list(tmp_path.iterdir()) == []
