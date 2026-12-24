"""One-off backfill: better employer attribution for the CSP vacancy ads (no scheduler; safe to re-run).

python -m atlas.jobs.import_csp_employer_links --dry-run     # fetch and resolve; write nothing to the database
python -m atlas.jobs.import_csp_employer_links              # the same, then write; deletes the temporary ad texts

See ``atlas.jobs.csp_employer_links``. Requests to CSP keep the importer's pace (one every 10 s at most, 90 per 15 minutes).
Ad text is read for agency-posted ads only, kept in a temporary file and deleted at the end (``--keep-text`` keeps it).
"""

import argparse
import json
import sys

import psycopg

from ..core.db import psycopg_url
from . import csp_ad_texts, employer_names
from . import csp_employer_links as links
from .csp_client import CspError, HumanCapitalClient


def progress(state):
    print(json.dumps(state), file=sys.stderr, flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="decide everything, write nothing to the database",
    )
    parser.add_argument(
        "--keep-text",
        action="store_true",
        help="keep the temporary ad texts after the run",
    )
    args = parser.parse_args(argv)
    client = HumanCapitalClient()
    try:
        with psycopg.connect(psycopg_url()) as conn:
            links.ensure_schema(conn)
            conn.commit()
            index = employer_names.load_index(conn)
            plan = links.make_plan(client, conn, index, progress=progress)
            csp_ad_texts.save_json("plan.json", plan)
            result = {"status": "planned", "requests": client.requests, **plan["stats"]}
            result["links"] = len(plan["links"])
            result["agency_ads"] = len(plan["updates"])
            if not args.dry_run:
                result["status"] = "complete"
                result["applied"] = links.apply_plan(client, conn, plan, progress=progress)
                result["requests"] = client.requests
                result["snapshot"] = links.record_snapshot(conn, client.requests, result)
    except (CspError, psycopg.Error, OSError) as error:
        print(json.dumps({"status": "failed", "error": str(error)}, ensure_ascii=False, indent=2))
        sys.exit(1)
    finally:
        if not args.keep_text:
            csp_ad_texts.cleanup()
    print(json.dumps(result, ensure_ascii=False, default=str, indent=2))


if __name__ == "__main__":
    main()
