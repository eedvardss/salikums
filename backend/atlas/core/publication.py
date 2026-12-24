"""Request-time publication gates shared by REST and MCP.

These switches record an operator's separate approval decisions. They do not
replace a lawful basis, source-reuse rights, a DPIA, or a working rights process.
Local development stays usable; a declared public deployment fails closed.

A public deployment without ``ATLAS_PERSON_PUBLICATION_APPROVED=true`` runs in
company-only mode: company data stays available, natural persons are not
published (see ``person_publication_enabled``).
"""

import math
import os

_OFF = {"", "false", "0", "no", "off"}
_ON = {"true", "1", "yes", "on"}


class PublicationUnavailable(RuntimeError):
    """Publication is disabled, without exposing query text or source records."""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__("Datu publicēšana vēl nav iespējota.")


def require_publication(*, person: bool = False, professional: bool = False) -> None:
    """Check current environment before opening a database or calling a service.

    In public mode, launch approval is always required. Professional responses
    also contain personal data, so they require both publication approvals. Each
    approval must explicitly be ``true``; an unset or malformed value is denied.
    No environment values are cached, allowing approval revocation to take effect
    on the next call in this process.
    """
    mode = os.environ.get("ATLAS_PUBLIC_MODE", "").strip().lower()
    if mode in _OFF:
        return
    if mode not in _ON:
        raise PublicationUnavailable("public_mode_configuration")

    requirements = [("ATLAS_PUBLIC_LAUNCH_APPROVED", "public_launch")]
    if person or professional:
        requirements.append(("ATLAS_PERSON_PUBLICATION_APPROVED", "person_publication"))
    if professional:
        requirements.append(("ATLAS_PROFESSIONAL_REUSE_APPROVED", "professional_reuse"))
    for variable, reason in requirements:
        if os.environ.get(variable, "").strip().lower() != "true":
            raise PublicationUnavailable(reason)


def person_publication_enabled() -> bool:
    """Whether natural persons may be published: always locally, else only once approved.

    Company-only mode is a declared public deployment without the person approval.
    Callers drop person data instead of failing, so the rest of a response stays
    available. Read from the environment on every call, like ``require_publication``.
    """
    mode = os.environ.get("ATLAS_PUBLIC_MODE", "").strip().lower()
    if mode in _OFF:
        return True
    return (
        mode in _ON
        and os.environ.get("ATLAS_PERSON_PUBLICATION_APPROVED", "").strip().lower() == "true"
    )


def source_approved(variable: str) -> bool:
    """Whether a source without a confirmed reuse licence may be shown.

    Local development keeps such sources visible. A declared public deployment
    shows them only after the operator records the publisher's permission as
    ``<variable>=true``; an unset or malformed value is denied.
    """
    mode = os.environ.get("ATLAS_PUBLIC_MODE", "").strip().lower()
    if mode in _OFF:
        return True
    return os.environ.get(variable, "").strip().lower() == "true"


# Owner decisions recorded as switches; the defaults keep the current behaviour.
DEFAULT_WAGE_MIN_EMPLOYEES = 3


def wage_min_employees() -> int:
    """Smallest average headcount for which a wage estimate is shown.

    ``ATLAS_WAGE_MIN_EMPLOYEES`` (default 3). A smaller group hides the estimate,
    so a raised value is the stricter setting. A decimal ("5.0", "4.5") rounds up,
    never down to a weaker minimum; other invalid values use the default.
    """
    try:
        return max(1, math.ceil(float(os.environ.get("ATLAS_WAGE_MIN_EMPLOYEES", "").strip())))
    except (ValueError, OverflowError):
        return DEFAULT_WAGE_MIN_EMPLOYEES


def special_category_roles_excluded() -> bool:
    """Whether roles at political parties and religious organisations are kept out of people data.

    ``ATLAS_EXCLUDE_SPECIAL_CATEGORY_ROLES=true`` (default off: roles are shown).
    Such roles can reveal GDPR Art. 9 data once aggregated on a person profile.
    Applied when person data is imported or by ``python -m atlas.persons.suppress apply``.
    """
    return os.environ.get("ATLAS_EXCLUDE_SPECIAL_CATEGORY_ROLES", "").strip().lower() in _ON


def fixture_layers_allowed() -> bool:
    """Whether map layers built from clearly labelled synthetic test data may be served.

    Only for local development: ``ATLAS_ALLOW_FIXTURE_LAYERS=true`` and no public
    mode. A declared public deployment never serves fixture data, whatever the switch says.
    """
    if os.environ.get("ATLAS_PUBLIC_MODE", "").strip().lower() not in _OFF:
        return False
    return os.environ.get("ATLAS_ALLOW_FIXTURE_LAYERS", "").strip().lower() == "true"
