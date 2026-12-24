import pytest

from atlas.persons import import_professional_sources as command
from atlas.persons import regulated_professional_sources as vid


def test_vid_unknown_challenge_and_absence_never_open_database(monkeypatch):
    monkeypatch.setattr(
        command.psycopg, "connect", lambda *a, **kw: pytest.fail("must preserve snapshot")
    )
    for status in ("not_found", "human_verification_required", "unavailable"):
        monkeypatch.setattr(
            vid, "lookup_company_accountants", lambda number, status=status: {"status": status}
        )
        assert command.refresh_accountants(["40103900008"])[0]["status"] == status


def test_all_company_numbers_validated_before_network_and_request_is_bounded(monkeypatch):
    monkeypatch.setattr(
        vid, "lookup_company_accountants", lambda number: pytest.fail("must not request")
    )
    with pytest.raises(ValueError):
        command.refresh_accountants(["40103900008", "010100-12345"])
    with pytest.raises(ValueError):
        command.refresh_accountants([])
    with pytest.raises(ValueError):
        command.refresh_accountants([str(40000000000 + i) for i in range(11)])


def test_bounded_batch_respects_lookup_spacing(monkeypatch):
    events = []
    monkeypatch.setattr(command.time, "sleep", lambda seconds: events.append(("wait", seconds)))

    def lookup(number):
        events.append(("lookup", number))
        return {"status": "not_found"}

    monkeypatch.setattr(vid, "lookup_company_accountants", lookup)
    command.refresh_accountants(["40103900008", "40000000001", "40000000001"])
    assert events == [("lookup", "40103900008"), ("wait", 3), ("lookup", "40000000001")]
