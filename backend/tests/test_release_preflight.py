"""Public preflight must reject unsafe configuration without exposing secrets."""
import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "release_preflight", Path(__file__).resolve().parents[2] / "scripts/check_public_release.py"
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def configured(tmp_path):
    evidence = tmp_path / "review.md"
    evidence.write_text("Synthetic release evidence for this test only.")
    return {
        "ATLAS_PUBLIC_MODE": "true",
        "ATLAS_PUBLIC_LAUNCH_APPROVED": "true",
        "ATLAS_PERSON_PUBLICATION_APPROVED": "true",
        "ATLAS_OPERATOR_NAME": "Example Operator",
        "ATLAS_OPERATOR_ADDRESS": "Example registered address",
        "ATLAS_OPERATOR_EMAIL": "operator@example.invalid",
        "ATLAS_PRIVACY_EMAIL": "privacy@example.invalid",
        "ATLAS_RELEASE_REVIEW_FILE": str(evidence),
        "DATABASE_URL": "postgresql+psycopg://example:synthetic-test-password@db.example.invalid/atlas",
    }


@pytest.mark.parametrize("url", [
    "postgresql+psycopg://atlas:atlas%2Dlocal%2Ddev@db.example.invalid/atlas",
    "postgresql://atlas:atlas-local-dev@db.example.invalid/atlas",
    "https://example:synthetic-test-password@db.example.invalid/atlas",
    "postgresql://example:synthetic-test-password@db.example.invalid:invalid/atlas",
    "postgresql://example:synthetic-test-password@[invalid/atlas",
    "postgresql://example:synthetic-test-password@db.example.invalid/",
    "postgresql:///atlas",
])
def test_database_configuration_cannot_bypass_preflight(tmp_path, url):
    config = configured(tmp_path)
    config["DATABASE_URL"] = url
    problems = module.blockers(config)
    assert any("DATABASE_URL" in problem for problem in problems)
    assert url not in " ".join(problems)
    assert "synthetic-test-password" not in " ".join(problems)


def test_operator_person_approval_and_font_evidence_are_independent(tmp_path):
    config = configured(tmp_path)
    assert module.blockers(config) == []
    config["ATLAS_FONT_LICENSED"] = "true"
    assert any("ATLAS_FONT_LICENSE_EVIDENCE" in problem for problem in module.blockers(config))
    config["ATLAS_FONT_LICENSE_EVIDENCE"] = config["ATLAS_RELEASE_REVIEW_FILE"]
    assert module.blockers(config) == []
    config["ATLAS_PERSON_PUBLICATION_APPROVED"] = "yes"
    config["ATLAS_OPERATOR_EMAIL"] = "not an email"
    problems = module.blockers(config)
    assert any("ATLAS_PERSON_PUBLICATION_APPROVED" in problem for problem in problems)
    assert any("ATLAS_OPERATOR_EMAIL" in problem for problem in problems)


@pytest.mark.parametrize("approval", [None, "", "false"])
def test_company_only_launch_needs_no_person_approval(tmp_path, approval):
    config = configured(tmp_path)
    config.pop("ATLAS_PERSON_PUBLICATION_APPROVED")
    if approval is not None:
        config["ATLAS_PERSON_PUBLICATION_APPROVED"] = approval
    assert module.blockers(config) == []
    config["ATLAS_PUBLIC_LAUNCH_APPROVED"] = "false"
    assert any("ATLAS_PUBLIC_LAUNCH_APPROVED" in problem for problem in module.blockers(config))
