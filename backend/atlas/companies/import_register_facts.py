"""Import official register facts (red flags, lists and statuses) keyed on company numbers.

python -m atlas.companies.import_register_facts vid    # VID minimum-wage employers, public-benefit status
python -m atlas.companies.import_register_facts ptac   # PTAC blacklist, decisions, written commitments
python -m atlas.companies.import_register_facts iub    # IUB procurement complaints (buyer and complainant)
python -m atlas.companies.import_register_facts ur     # UR interest representatives (legal entities)
python -m atlas.companies.import_register_facts all --dry-run

Every source of a register is downloaded and validated before a transaction
opens. A failure, or a source losing more than half of its previously published
rows (unless --allow-drop), keeps the previous snapshot. Raw files stay under
the ignored .runtime/register-facts/ directory. VID excise permits go into the
licence storage: ``python -m atlas.registers.import_licences vid``.
"""

import argparse
import json
import sys
from collections import Counter

import psycopg

from ..core.db import engine, psycopg_url
from .publish_register_facts import (
    REGISTERS,
    FactSnapshotError,
    publish_register,
    validate_snapshot,
)


def fetch(register):
    if register == "vid":
        from ..registers.vid_registers import fetch_snapshot

        return fetch_snapshot()
    if register == "ptac":
        from ..registers.ptac_records import fetch_snapshot

        return fetch_snapshot()
    if register == "iub":
        from ..procurement.iub_complaints import exact_name_resolver, fetch_snapshot

        # Name resolution reads the published company register (read only).
        with engine().connect() as conn:
            return fetch_snapshot(exact_name_resolver(conn))
    if register == "ur":
        from .ur_interest_representatives import fetch_snapshot

        return fetch_snapshot()
    raise ValueError(f"Unknown register: {register}")


def summary(snapshot):
    companies = Counter(fact["source_key"] for fact in snapshot["facts"])
    return {
        "sources": {
            s["source_key"]: {
                "rows": s["row_count"],
                "facts": companies[s["source_key"]],
                "source_modified_at": s["source_modified_at"],
                "sha256": s["sha256"],
            }
            for s in snapshot["sources"]
        },
        "diagnostics": snapshot["diagnostics"],
    }


def run(register, dry_run=False, allow_drop=False):
    snapshot = fetch(register)
    validate_snapshot(register, snapshot)
    result = {"register": register, "status": "validated", **summary(snapshot)}
    if not dry_run:
        with psycopg.connect(psycopg_url()) as conn:
            result["publication"] = publish_register(
                conn, register, snapshot, allow_drop=allow_drop
            )
        result["status"] = "imported"
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("register", choices=(*REGISTERS, "all"))
    parser.add_argument(
        "--dry-run", action="store_true", help="validate without writing to the database"
    )
    parser.add_argument(
        "--allow-drop", action="store_true", help="accept a source losing over half of its rows"
    )
    args = parser.parse_args(argv)
    results, failed = [], False
    for register in REGISTERS if args.register == "all" else (args.register,):
        try:
            results.append(run(register, args.dry_run, args.allow_drop))
        except (FactSnapshotError, ValueError, OSError) as error:
            # The previous published snapshot of this register is untouched.
            results.append({"register": register, "status": "failed", "error": str(error)})
            failed = True
    print(json.dumps(results, ensure_ascii=False, default=str, indent=2))
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
