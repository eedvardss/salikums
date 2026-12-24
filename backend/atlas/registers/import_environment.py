"""Import official environmental permits and emission data.

python -m atlas.registers.import_environment permits               # VVD permits (CC0): download, validate, publish
python -m atlas.registers.import_environment emissions             # EU ETS + E-PRTR for Latvia (CC BY 4.0), linked to companies
python -m atlas.registers.import_environment rematch               # recompute company links of published installations
python -m atlas.registers.import_environment permits --dry-run     # validate only, no database writes

Every source is downloaded and validated before a database transaction opens. A failure,
or a source losing more than half of its previously published rows (unless --allow-drop),
keeps the previous snapshot. Company links need the permits first (permit numbers and
permit sites are evidence); run ``permits`` before ``emissions`` and after a permit refresh
run ``rematch``. Raw files stay under the ignored .runtime/environment-sources/ directory.
"""

import argparse
import json
import sys
from collections import Counter

import psycopg

from ..core.db import psycopg_url
from . import env_emissions, vvd_permits
from .environment import (
    EnvironmentSnapshotError,
    publish_group,
    relink,
    validate_snapshot,
)
from .environment_match import link_installations

PERMIT_FIELDS = "record_number, family, operator_identifier, operator_name, latitude, longitude"


def published_permits(conn):
    if not conn.execute("SELECT to_regclass('env_permits')").fetchone()[0]:
        return []
    names = [c.strip() for c in PERMIT_FIELDS.split(",")]
    return [
        dict(zip(names, row, strict=True))
        for row in conn.execute(f"SELECT {PERMIT_FIELDS} FROM env_permits")
    ]


def permit_summary(snapshot):
    families = Counter(p["family"] for p in snapshot["permits"])
    return {
        "permits": dict(families),
        "child_rows": len(snapshot["items"]),
        "with_coordinates": sum(p["latitude"] is not None for p in snapshot["permits"]),
        "diagnostics": snapshot["diagnostics"],
    }


def emission_summary(snapshot):
    methods = Counter(i["match_method"] or "unmatched" for i in snapshot["installations"])
    kinds = Counter((i["kind"], bool(i["company_number"])) for i in snapshot["installations"])
    return {
        "installations": len(snapshot["installations"]),
        "emission_rows": len(snapshot["emissions"]),
        "company_links": dict(methods),
        "installations_by_kind_and_link": {
            f"{kind}:{'linked' if linked else 'unlinked'}": n
            for (kind, linked), n in sorted(kinds.items())
        },
        "diagnostics": snapshot["diagnostics"],
    }


def rematch(conn):
    names = (
        "id",
        "kind",
        "name",
        "holder_name",
        "holder_identifier",
        "latitude",
        "longitude",
        "permit_number",
    )
    installations = [
        dict(zip(names, row, strict=True))
        for row in conn.execute(f"SELECT {', '.join(names)} FROM env_installations")
    ]
    link_installations(conn, installations, published_permits(conn))
    with conn.transaction():
        relink(conn, installations)
    return Counter(i["match_method"] or "unmatched" for i in installations)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("group", choices=("permits", "emissions", "rematch"))
    parser.add_argument(
        "--dry-run", action="store_true", help="validate without writing to the database"
    )
    parser.add_argument(
        "--allow-drop",
        action="store_true",
        help="accept a source losing over half of its published rows",
    )
    args = parser.parse_args(argv)
    try:
        with psycopg.connect(psycopg_url()) as conn:
            if args.group == "rematch":
                print(
                    json.dumps(
                        {"status": "rematched", "company_links": dict(rematch(conn))},
                        ensure_ascii=False,
                    )
                )
                return
            if args.group == "permits":
                group, snapshot = "vvd", vvd_permits.fetch_snapshot()
            else:
                group, snapshot = "emissions", env_emissions.fetch_snapshot()
                link_installations(conn, snapshot["installations"], published_permits(conn))
            validate_snapshot(group, snapshot)
            result = {
                "status": "validated",
                **(permit_summary if group == "vvd" else emission_summary)(snapshot),
            }
            if not args.dry_run:
                result["publication"] = publish_group(
                    conn, group, snapshot, allow_drop=args.allow_drop
                )
                result["status"] = "imported"
    except (EnvironmentSnapshotError, ValueError, OSError) as error:
        # The previous published snapshot is untouched.
        print(json.dumps({"status": "failed", "error": str(error)}, ensure_ascii=False))
        sys.exit(1)
    print(json.dumps(result, ensure_ascii=False, default=str, indent=2))


if __name__ == "__main__":
    main()
