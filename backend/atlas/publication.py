"""Request-time publication gates shared by REST and MCP.

These switches record an operator's separate approval decisions. They do not
replace a lawful basis, source-reuse rights, a DPIA, or a working rights process.
Local development stays usable; a declared public deployment fails closed.
"""

import os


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
    if mode in {"", "false", "0", "no", "off"}:
        return
    if mode not in {"true", "1", "yes", "on"}:
        raise PublicationUnavailable("public_mode_configuration")

    requirements = [("ATLAS_PUBLIC_LAUNCH_APPROVED", "public_launch")]
    if person or professional:
        requirements.append(("ATLAS_PERSON_PUBLICATION_APPROVED", "person_publication"))
    if professional:
        requirements.append(("ATLAS_PROFESSIONAL_REUSE_APPROVED", "professional_reuse"))
    for variable, reason in requirements:
        if os.environ.get(variable, "").strip().lower() != "true":
            raise PublicationUnavailable(reason)


def source_approved(variable: str) -> bool:
    """Whether a source without a confirmed reuse licence may be shown.

    Local development keeps such sources visible. A declared public deployment
    shows them only after the operator records the publisher's permission as
    ``<variable>=true``; an unset or malformed value is denied.
    """
    mode = os.environ.get("ATLAS_PUBLIC_MODE", "").strip().lower()
    if mode in {"", "false", "0", "no", "off"}:
        return True
    return os.environ.get(variable, "").strip().lower() == "true"
