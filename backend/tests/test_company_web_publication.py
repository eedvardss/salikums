import json

import pytest
from fastapi import HTTPException

from atlas.webpresence import publication as p


def record(reg="40000000001"):
    return {
        "registration_number": reg,
        "decision": "accepted",
        "status": "verified",
        "automatic_rules_version": 1,
        "checked_at": "2026-10-05T10:00:00Z",
        "websites": [
            {
                "url": "https://example.lv",
                "evidence": {
                    "source_url": "https://example.lv/contact",
                    "registration_number": reg,
                    "rule": "named_legal_owner_before_exact_identifier",
                },
            }
        ],
        "phones": [
            {
                "number": "+37167123456",
                "source_url": "https://example.lv/contact",
                "evidence": "private raw excerpt",
            }
        ],
        "address": "not needed",
    }


def test_snapshot_only_publishes_whitelisted_accepted_fields(tmp_path):
    source = tmp_path / "source"
    out = tmp_path / "out"
    p.save_json(source / "companies/accepted.json", record())
    rejected = record("40000000002")
    rejected["decision"] = "abstained"
    p.save_json(source / "companies/rejected.json", rejected)
    result = p.publish([source], out)
    assert result == {"companies": 1, "icons": 0, "with_phone": 1}
    data = json.loads((out / "companies.json").read_text())
    assert set(data) == {"40000000001"}
    assert data["40000000001"]["phones"] == [
        {"number": "+37167123456", "source_url": "https://example.lv/contact"}
    ]
    assert "address" not in data["40000000001"] and "evidence" not in str(data)


@pytest.mark.parametrize(
    "url", ["javascript:alert(1)", "https://user:pass@example.lv", "file:///etc/passwd"]
)
def test_bad_site_never_published(tmp_path, url):
    r = record()
    r["websites"][0]["url"] = url
    p.save_json(tmp_path / "source/companies/a.json", r)
    assert p.publish([tmp_path / "source"], tmp_path / "out")["companies"] == 0


def test_lookup_missing_snapshot_is_optional(tmp_path, monkeypatch):
    monkeypatch.setattr(p, "ROOT", tmp_path)
    assert p.lookup("40000000001") is None
    p.save_json(tmp_path / "companies.json", {"40000000001": {"website": "https://example.lv"}})
    assert p.lookup("40000000001")["website"] == "https://example.lv"
    assert p.lookup("40000000002") is None


def test_icon_path_traversal_rejected(monkeypatch):
    monkeypatch.setattr(p, "require_publication", lambda: None)
    with pytest.raises(HTTPException) as exc:
        p.company_icon("../companies.json")
    assert exc.value.status_code == 404


def test_corrupt_icon_does_not_discard_verified_contacts(tmp_path):
    import hashlib

    source = tmp_path / "source"
    data = b"not a png"
    digest = hashlib.sha256(data).hexdigest()
    icon = source / "icons" / f"{digest}.png"
    icon.parent.mkdir(parents=True)
    icon.write_bytes(data)
    r = record()
    r["websites"][0]["favicon"] = {"path": f"icons/{digest}.png", "sha256": digest}
    p.save_json(source / "companies/a.json", r)
    assert p.publish([source], tmp_path / "out") == {"companies": 1, "icons": 0, "with_phone": 1}


def test_newer_weaker_match_does_not_replace_brand_match(tmp_path):
    original = record()
    p.save_json(tmp_path / "first/companies/a.json", original)
    later = record()
    later["checked_at"] = "2026-10-06T10:00:00Z"
    later["websites"][0]["url"] = "https://other.lv"
    later["websites"][0]["evidence"].update(
        corroboration="registry_address", excerpt="Rekvizīti SIA Example Reģ. nr. 40000000001"
    )
    p.save_json(tmp_path / "later/companies/a.json", later)
    p.publish([tmp_path / "first", tmp_path / "later"], tmp_path / "out")
    assert (
        json.loads((tmp_path / "out/companies.json").read_text())["40000000001"]["website"]
        == "https://example.lv"
    )


def test_publisher_rejects_saved_lottery_distributor_match(tmp_path):
    r = record()
    r["websites"][0]["evidence"].update(
        corroboration="registry_address",
        excerpt="Loterijas preču izplatītājs: SIA Example reģ. nr. 40000000001",
    )
    p.save_json(tmp_path / "source/companies/a.json", r)
    assert p.publish([tmp_path / "source"], tmp_path / "out")["companies"] == 0


def test_name_domain_with_address_publishes_but_never_replaces_a_registration_number_match(
    tmp_path,
):
    weak = record()
    weak["checked_at"] = "2026-10-12T10:00:00Z"
    weak["websites"][0]["url"] = "https://examplelatvia.lv"
    weak["websites"][0]["evidence"].update(
        rule="name_domain_with_address", excerpt="Example, Brīvības iela 1"
    )
    p.save_json(tmp_path / "weak/companies/a.json", weak)
    assert p.publish([tmp_path / "weak"], tmp_path / "only")["companies"] == 1
    p.save_json(tmp_path / "strong/companies/a.json", record())
    p.publish([tmp_path / "strong", tmp_path / "weak"], tmp_path / "both")
    assert (
        json.loads((tmp_path / "both/companies.json").read_text())["40000000001"]["website"]
        == "https://example.lv"
    )
