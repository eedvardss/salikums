"""The last good Rīgas Siltums list of building heating arrears and its place lookup.

``import_heating_arrears`` (a scheduled refresh source) publishes the list; this module only
reads it, so a visitor never triggers a fetch and a failed one leaves the last good list, with
its own date, in place. A building the list does not name is unknown, not EUR 0. The list has
no reuse licence: a public deployment omits it until the operator records the provider's
permission (ATLAS_UTILITY_DEBTS_APPROVED=true).
"""

import json
import logging
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from pathlib import Path

from ...core.paths import RUNTIME
from ...core.publication import source_approved
from .building_identity import building_key

SNAPSHOT_DIR = RUNTIME / "utility-sources/heating-arrears"
ACTIVE = "active.json"
SCHEMA_VERSION = 1
PROVIDER = "Rīgas Siltums"
# The refresh checks daily; after this long without a good check the page says when the last one was.
CHECK_OVERDUE = timedelta(days=3)
_LOG = logging.getLogger(__name__)


@lru_cache(maxsize=2)
def _read(path, _mtime_ns):
    snapshot = json.loads(Path(path).read_text())
    if snapshot["schema_version"] != SCHEMA_VERSION or snapshot["provider"] != PROVIDER:
        raise ValueError("Unknown heating-arrears snapshot format")
    date.fromisoformat(snapshot["as_of"])
    datetime.fromisoformat(snapshot["checked_at"])
    if not isinstance(snapshot["buildings"], dict):
        raise TypeError("Snapshot has no buildings")
    int(snapshot["statistics"]["unplaced_rows"])
    return snapshot


def load():
    """The published list, or None when there is none that can be read."""
    path = SNAPSHOT_DIR / ACTIVE
    try:
        return _read(str(path), path.stat().st_mtime_ns)
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError) as exc:
        _LOG.warning("Heating-arrears list %s unusable (%s): %s", path, type(exc).__name__, exc)
        return None


def _record(snapshot, building):
    return {
        "provider": PROVIDER,
        "kind": "reported-debt",
        "amount": building["amount"],
        "currency": "EUR",
        "asOf": snapshot["as_of"],
        "address": building["address"],
        "sourceUrl": snapshot["source_url"],
        "scope": "building-total",
    }


def lookup(address):
    """The list's answer for one Rīga building; None for other addresses or without approval.

    ``listed`` carries the ``record``; ``not-listed`` also counts the rows that could not be tied
    to one building, because this one may be among them; ``unavailable``: no list is loaded.
    """
    key = building_key(address, require_riga=True)
    if key is None or not source_approved("ATLAS_UTILITY_DEBTS_APPROVED"):
        return None
    snapshot = load()
    if snapshot is None:
        return {"provider": PROVIDER, "status": "unavailable"}
    building = snapshot["buildings"].get(key)
    checked = datetime.fromisoformat(snapshot["checked_at"])
    answer = {
        "provider": PROVIDER,
        "status": "listed" if building else "not-listed",
        "asOf": snapshot["as_of"],
        "sourceUrl": snapshot["source_url"],
        "checkedAt": snapshot["checked_at"],
        "checkOverdue": datetime.now(UTC) - checked > CHECK_OVERDUE,
        "unplacedRows": snapshot["statistics"]["unplaced_rows"],
    }
    return {**answer, "record": _record(snapshot, building)} if building else answer
