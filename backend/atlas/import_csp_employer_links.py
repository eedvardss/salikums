"""One-off backfill: better employer attribution for the CSP vacancy ads (no scheduler; safe to re-run).

python -m atlas.import_csp_employer_links --dry-run     # fetch, resolve, judge; write nothing to the database
python -m atlas.import_csp_employer_links              # the same, then write; deletes the temporary ad texts
python -m atlas.import_csp_employer_links --judge laya # also ask the Laya model (not better; see the review note)

See ``atlas.csp_employer_links``. Requests to CSP keep the importer's pace (one every 10 s at most, 90 per 15 minutes).
Ad text is read for agency-posted ads only, kept in a temporary file and deleted at the end (``--keep-text`` keeps it).
"""

import argparse
import json
import sys

import psycopg

from . import csp_employer_links as links
from . import csp_vacancies as csp
from . import employer_judge, employer_names
from .db import psycopg_url


def progress(state):
    print(json.dumps(state), file=sys.stderr, flush=True)


def make_scorer(judge_name):
    """The Laya model (about 1 GB, own virtualenv), or None for the rule alone. Excerpts go in pages of 200."""
    if judge_name == 'rules':
        return None
    judge = employer_judge.LayaJudge()

    def scorer(items):
        scores = []
        for start in range(0, len(items), 200):
            scores += judge.score(items[start : start + 200])
            progress({'judged': len(scores), 'of': len(items)})
        return scores

    return scorer


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='decide everything, write nothing to the database',
    )
    parser.add_argument('--judge', choices=('rules', 'laya'), default='rules')
    parser.add_argument(
        '--keep-text',
        action='store_true',
        help='keep the temporary ad texts after the run',
    )
    args = parser.parse_args(argv)
    client = csp.HumanCapitalClient()
    try:
        with psycopg.connect(psycopg_url()) as conn:
            links.ensure_schema(conn)
            conn.commit()
            index = employer_names.load_index(conn)
            plan = links.make_plan(client, conn, index, make_scorer(args.judge), progress=progress)
            links.save_json('plan.json', plan)
            result = {'status': 'planned', 'requests': client.requests, **plan['stats']}
            result['links'] = len(plan['links'])
            result['agency_ads'] = len(plan['updates'])
            if not args.dry_run:
                result['status'] = 'complete'
                result['applied'] = links.apply_plan(client, conn, plan, progress=progress)
                result['requests'] = client.requests
                result['snapshot'] = links.record_snapshot(conn, client.requests, result)
    except (csp.CspError, psycopg.Error, OSError) as error:
        print(json.dumps({'status': 'failed', 'error': str(error)}, ensure_ascii=False, indent=2))
        sys.exit(1)
    finally:
        if not args.keep_text:
            links.cleanup()
    print(json.dumps(result, ensure_ascii=False, default=str, indent=2))


if __name__ == '__main__':
    main()
