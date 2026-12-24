"""Import Latvian trademarks and designs owned by companies (Patentu valde, CC0).

python -m atlas.registers.import_ip_rights             # download, match owners to companies, publish atomically
python -m atlas.registers.import_ip_rights --dry-run   # download, parse and match only

Both registers are downloaded, parsed and matched before a database transaction
opens. A failure, or a register losing more than half of its previously published
rows (unless --allow-drop), keeps the previous snapshot. The raw XML files stay
under the ignored .runtime/ip-sources/lrpv/ directory (the newest copy only).
"""

import argparse
import json
import sys

import psycopg

from ..core.db import psycopg_url
from .ip_rights import IpSnapshotError, publish, validate_snapshot
from .lrpv_ip import fetch_snapshot


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="validate without writing to the database"
    )
    parser.add_argument(
        "--allow-drop",
        action="store_true",
        help="accept a register losing over half of its published rows",
    )
    args = parser.parse_args(argv)
    try:
        with psycopg.connect(psycopg_url()) as conn:
            snapshot = fetch_snapshot(conn)
            validate_snapshot(snapshot)
            result = {
                "status": "validated",
                "sources": {
                    s["source_key"]: {
                        k: s[k]
                        for k in ("source_row_count", "row_count", "source_modified_at", "sha256")
                    }
                    for s in snapshot["sources"]
                },
                "diagnostics": snapshot["diagnostics"],
            }
            if not args.dry_run:
                result["publication"] = publish(conn, snapshot, allow_drop=args.allow_drop)
                result["status"] = "imported"
    except (IpSnapshotError, ValueError, OSError) as error:
        # The previous published snapshot is untouched.
        print(json.dumps({"status": "failed", "error": str(error)}, ensure_ascii=False))
        sys.exit(1)
    print(json.dumps(result, ensure_ascii=False, default=str, indent=2))


if __name__ == "__main__":
    main()
