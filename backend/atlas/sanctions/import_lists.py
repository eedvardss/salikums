"""Import official sanctions lists into the sanctions tables.

python -m atlas.sanctions.import_lists                  # every list
python -m atlas.sanctions.import_lists eu_fsf ofac_sdn  # selected lists
python -m atlas.sanctions.import_lists --dry-run        # download and validate only

Each list is downloaded, archived (.runtime/sanctions-sources/), parsed and
validated, then published in its own transaction. A list that fails, or loses
over half of its previously published entries (unless --allow-drop), keeps
its last good version; the other lists are still refreshed. Exit status 1 if
any list failed.
"""

import argparse
import json
import sys
from collections import Counter

import psycopg

from ..core.db import psycopg_url
from .lists import SOURCES, fetch_source
from .names import entry_keys
from .store import SanctionsSnapshotError, publish_source, validate


def describe(snapshot):
    source, entries = snapshot["source"], snapshot["entries"]
    kinds = Counter(kind for entry in entries for kind, _, _ in entry_keys(entry))
    return {
        "version": source["version"],
        "source_published_at": source["source_published_at"],
        "entries": len(entries),
        "subject_types": dict(Counter(e["subject_type"] for e in entries)),
        "match_keys": dict(kinds),
        "sha256": source["sha256"],
    }


def import_list(key, *, dry_run=False, allow_drop=False):
    """Fetch one list and publish it (or, on a dry run, only validate it); returns its report.

    The snapshot is validated exactly once: by ``validate`` on a dry run, otherwise by
    ``publish_source``, which refuses an invalid snapshot before touching the database.
    """
    snapshot = fetch_source(key)
    if dry_run:
        validate(snapshot)
        return {"status": "validated", **describe(snapshot)}
    with psycopg.connect(psycopg_url()) as conn:
        publication = publish_source(conn, snapshot, allow_drop=allow_drop)
    return {"status": "imported", **describe(snapshot), "publication": publication}


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("sources", nargs="*", metavar="list", help=", ".join(SOURCES))
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="validate without writing to the database",
    )
    parser.add_argument(
        "--allow-drop",
        action="store_true",
        help="accept a list losing over half of its entries",
    )
    args = parser.parse_args(argv)
    unknown = [key for key in args.sources if key not in SOURCES]
    if unknown:
        parser.error(
            f"unknown list {', '.join(unknown)}; choose from {', '.join(SOURCES)}"
        )
    results, failed = {}, False
    for key in args.sources or SOURCES:
        try:
            results[key] = import_list(key, dry_run=args.dry_run, allow_drop=args.allow_drop)
        except (SanctionsSnapshotError, ValueError, OSError) as error:
            # The previously published version of this list is untouched.
            results[key] = {"status": "failed", "error": str(error)}
            failed = True
    print(json.dumps(results, ensure_ascii=False, default=str, indent=2))
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
