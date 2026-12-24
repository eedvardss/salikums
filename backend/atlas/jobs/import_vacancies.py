"""Import NVA vacancies (data.gov.lv dataset ``vakances``, CC0, refreshed daily).

python -m atlas.jobs.import_vacancies             # download, validate, store, append to the snapshot log
python -m atlas.jobs.import_vacancies --dry-run   # validate only

Run it daily: every run appends one snapshot, which is what builds the monthly
open-vacancy history. The file is downloaded and validated before a transaction
opens; a failure, or a file with less than half the previous vacancies (unless
--allow-drop), keeps the stored data. Raw files stay under .runtime/nva-vacancies/.
"""

import argparse
import json
import sys
from collections import Counter

import psycopg

from ..core.db import psycopg_url
from ..registers.licences import LicenceSnapshotError
from .nva_vacancies import fetch_snapshot
from .vacancies import publish, validate_snapshot


def run(dry_run=False, allow_drop=False):
    snapshot = fetch_snapshot()
    validate_snapshot(snapshot)
    source = snapshot["sources"][0]
    result = {
        "status": "validated",
        "vacancies": source["row_count"],
        "employers": len(Counter(v["company_number"] for v in snapshot["vacancies"])),
        "source_modified_at": source["source_modified_at"],
        "sha256": source["sha256"],
        "diagnostics": snapshot["diagnostics"],
    }
    if not dry_run:
        with psycopg.connect(psycopg_url()) as conn:
            result["publication"] = publish(conn, snapshot, allow_drop=allow_drop)
        result["status"] = "imported"
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="validate without writing to the database"
    )
    parser.add_argument(
        "--allow-drop", action="store_true", help="accept a file with under half the previous rows"
    )
    args = parser.parse_args(argv)
    try:
        result = run(args.dry_run, args.allow_drop)
    except (LicenceSnapshotError, ValueError, OSError) as error:
        print(json.dumps({"status": "failed", "error": str(error)}, ensure_ascii=False, indent=2))
        sys.exit(1)
    print(json.dumps(result, ensure_ascii=False, default=str, indent=2))


if __name__ == "__main__":
    main()
