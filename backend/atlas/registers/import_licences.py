"""Import official company licence/permit registers into the shared licence tables.

python -m atlas.registers.import_licences ptac             # download, validate, publish atomically
python -m atlas.registers.import_licences ptac --dry-run   # download and validate only
python -m atlas.registers.import_licences vid              # VID excise-goods special permits (~220 MB CSV)
python -m atlas.registers.import_licences zva              # ZVA pharmacies, wholesalers, manufacturers (with premises)
python -m atlas.registers.import_licences pvd              # PVD food, feed and veterinary establishments
python -m atlas.registers.import_licences sprk             # SPRK regulated energy, water, waste, post, e-communications

Latvijas Banka, IAUI/VID gambling and ATD licence lists have no open reuse licence
(reviewed 2026-10-10) and are not importable.

Every source of the register is downloaded and validated before a database
transaction opens. A failure, or a source losing more than half of its
previously published rows (unless --allow-drop), keeps the previous snapshot.
Raw files stay under the ignored .runtime/licence-sources/ directory.
"""

import argparse
import json
import sys
from collections import Counter

import psycopg

from ..core.db import psycopg_url
from .licences import LicenceSnapshotError, publish_register, validate_snapshot


def fetch(register):
    if register == "ptac":
        from .ptac_licences import fetch_snapshot

        return fetch_snapshot()
    if register == "vid":
        from .vid_registers import fetch_excise_snapshot

        return fetch_excise_snapshot()
    if register == "zva":
        from .zva_licences import fetch_snapshot

        return fetch_snapshot()
    if register == "pvd":
        from .pvd_licences import fetch_snapshot

        return fetch_snapshot()
    if register == "sprk":
        from .sprk_licences import fetch_snapshot

        return fetch_snapshot()
    raise ValueError(f"Unknown licence register: {register}")


def summary(snapshot):
    statuses = Counter((r["family"], r["status_label"]) for r in snapshot["licences"])
    lv = Counter(r["family"] for r in snapshot["licences"] if r["holder_country"] == "LV")
    return {
        "sources": {
            s["source_key"]: {
                "rows": s["row_count"],
                "lv_holder_records": lv[s["family"]],
                "source_modified_at": s["source_modified_at"],
                "sha256": s["sha256"],
                "statuses": {
                    label: n
                    for (family, label), n in sorted(statuses.items())
                    if family == s["family"]
                },
            }
            for s in snapshot["sources"]
        },
        "diagnostics": snapshot["diagnostics"],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("register", choices=("ptac", "vid", "zva", "pvd", "sprk"))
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
        snapshot = fetch(args.register)
        validate_snapshot(args.register, snapshot)
        result = {"status": "validated", **summary(snapshot)}
        if not args.dry_run:
            with psycopg.connect(psycopg_url()) as conn:
                result["publication"] = publish_register(
                    conn, args.register, snapshot, allow_drop=args.allow_drop
                )
            result["status"] = "imported"
    except (LicenceSnapshotError, ValueError, OSError) as error:
        # The previous published snapshot is untouched.
        print(json.dumps({"status": "failed", "error": str(error)}, ensure_ascii=False))
        sys.exit(1)
    print(json.dumps(result, ensure_ascii=False, default=str, indent=2))


if __name__ == "__main__":
    main()
