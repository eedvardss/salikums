"""Rights requests (GDPR Art. 17 erasure, Art. 21 objection): a suppression list that survives re-imports.

Run:  python -m atlas.suppress add --name "Anna Testiņa" --code '010190-*****' --request-ref 2026-014
      python -m atlas.suppress add --reference officers:40003900010:123 --request-ref 2026-014
      python -m atlas.suppress remove ID | list | apply
See docs/legal/rights-requests.md.

A rule is a name plus context, kept in ``atlas_private.person_suppressions``:
the masked personal code UR publishes (the identifier the person resolver uses),
or one company number. A bare name needs ``--all-namesakes``. Matching person
records are deleted from ``source_records`` and ``atlas_private.person_evidence``,
so every query, MCP tool and graph stops returning them. ``stage_identity``
(the UR importer) and ``publish_source_snapshot`` (professional registers) apply
the list again before each publication, so a re-import cannot bring them back.
Official sanctions lists are not suppressed: that data is published to meet a legal duty.

The same pass drops natural-person roles at political parties and religious
organisations when ``ATLAS_EXCLUDE_SPECIAL_CATEGORY_ROLES=true``.
"""

import argparse
import re
import sys

import psycopg
from psycopg import sql

from .db import psycopg_url
from .people import name_key
from .publication import special_category_roles_excluded

RULES = 'atlas_private.person_suppressions'
EVIDENCE = 'atlas_private.person_evidence'
SPECIAL_CATEGORY_TABLES = ('political_parties', 'religious_affiliations')
MASKED_CODE = re.compile(r'[0-9]{6}-\*{5}')
IDENTIFIER = re.compile(r'[a-z_]+(?:\.[a-z_]+)?')
# One definition of "this evidence row belongs to this rule", shared by every SQL pass.
MATCH = '''e.name_keys && r.name_keys AND (r.masked_code IS NULL OR e.masked_code = r.masked_code)
    AND (r.company_number IS NULL OR e.company_number = r.company_number)'''
CHILD_TABLES = ('professional_status_history', 'professional_affiliations', 'professional_credentials')


class Rule:
    def __init__(self, id, name_keys, masked_code=None, company_number=None, professionals=False):
        self.id, self.name_keys = id, frozenset(name_keys)
        self.masked_code, self.company_number, self.professionals = masked_code, company_number, professionals


def rule_keys(name):
    """Accent-preserving keys for the name in its given order and with the first/last word moved."""
    tokens = name_key(name).split()
    return sorted({' '.join(tokens), ' '.join(tokens[1:] + tokens[:1]), ' '.join(tokens[-1:] + tokens[:-1])})


def matches(rule, record):
    """Python twin of ``MATCH`` for a staged ``person_identity.Evidence`` before keys are resolved."""
    keys = {name_key(record.source_name)}
    if record.forename and record.surname:
        keys |= {name_key(f'{record.forename} {record.surname}'), name_key(f'{record.surname} {record.forename}')}
    return (
        bool(keys & rule.name_keys)
        and (rule.masked_code is None or record.masked_code == rule.masked_code)
        and (rule.company_number is None or record.company_number == rule.company_number)
    )


def ensure_table(conn):
    conn.execute('CREATE SCHEMA IF NOT EXISTS atlas_private')
    conn.execute('REVOKE ALL ON SCHEMA atlas_private FROM PUBLIC')
    conn.execute(f'''CREATE TABLE IF NOT EXISTS {RULES} (
        id serial PRIMARY KEY, label text NOT NULL, name_keys text[] NOT NULL, masked_code text,
        company_number text, professionals boolean NOT NULL DEFAULT false, request_ref text NOT NULL,
        note text, created_at timestamptz NOT NULL DEFAULT now())''')


def load_rules(conn):
    """Every rule; none when the list was never created (nothing was ever suppressed)."""
    if not conn.execute('SELECT to_regclass(%s)', (RULES,)).fetchone()[0]:
        return []
    return [
        Rule(*row)
        for row in conn.execute(
            f'SELECT id,name_keys,masked_code,company_number,professionals FROM {RULES} ORDER BY id'
        )
    ]


def drop_staged(conn, records, evidence, source_table):
    """Delete suppressed (and, if switched on, special-category) people from a staged import.

    Runs before identities are resolved, so removed records cannot shape anyone's
    group. Returns the references removed from ``evidence`` and ``source_table``.
    """
    rules = load_rules(conn)
    special = set()
    if special_category_roles_excluded():
        special = {
            row[0]
            for row in conn.execute(
                f'SELECT DISTINCT company_number FROM {source_table} WHERE table_name = ANY(%s)',
                (list(SPECIAL_CATEGORY_TABLES),),
            )
        }
    dropped = [r.reference for r in records if r.company_number in special or any(matches(x, r) for x in rules)]
    if dropped:
        conn.execute(
            f'''DELETE FROM {source_table} s USING {evidence} e WHERE e.reference = ANY(%s)
                AND s.company_number=e.company_number AND s.table_name=e.table_name AND s.source_id=e.source_id''',
            (dropped,),
        )
        conn.execute(f'DELETE FROM {evidence} WHERE reference = ANY(%s)', (dropped,))
    return set(dropped)


def apply_live(conn, evidence=EVIDENCE, records='source_records'):
    """Delete matching people from the published tables; returns counts and affected companies."""
    if not all(IDENTIFIER.fullmatch(name) for name in (evidence, records)):
        raise ValueError('Invalid table name')
    ensure_table(conn)
    special = ''
    if special_category_roles_excluded():
        special = f'''UNION SELECT e.company_number,e.table_name,e.source_id FROM {evidence} e
            WHERE e.company_number IN (SELECT company_number FROM {records} WHERE table_name IN
                ({','.join(repr(t) for t in SPECIAL_CATEGORY_TABLES)}))'''
    conn.execute(f'''CREATE TEMP TABLE suppressed_occurrences ON COMMIT DROP AS
        SELECT e.company_number,e.table_name,e.source_id FROM {evidence} e JOIN {RULES} r ON {MATCH} {special}''')
    companies = sorted(
        row[0] for row in conn.execute('SELECT DISTINCT company_number FROM suppressed_occurrences')
    )
    join = 'x.company_number=v.company_number AND x.table_name=v.table_name AND x.source_id=v.source_id'
    result = {
        'source_records': conn.execute(
            f'DELETE FROM {records} x USING suppressed_occurrences v WHERE {join}'
        ).rowcount,
        'person_evidence': conn.execute(
            f'DELETE FROM {evidence} x USING suppressed_occurrences v WHERE {join}'
        ).rowcount,
        'professional_profiles': apply_professionals(conn),
    }
    conn.execute('DROP TABLE suppressed_occurrences')
    return result, companies


def apply_professionals(conn, schema='public'):
    """Delete professional profiles (and their children) named by a rule marked ``professionals``."""
    if not any(rule.professionals for rule in load_rules(conn)):
        return 0
    if not conn.execute('SELECT to_regclass(%s)', (f'{schema}.professional_profiles',)).fetchone()[0]:
        return 0
    profiles = sql.Identifier(schema, 'professional_profiles')
    victims = sql.SQL(
        'SELECT p.reference FROM {} p JOIN {} r ON r.professionals AND p.name_keys && r.name_keys'
    ).format(profiles, sql.SQL(RULES))
    for table in CHILD_TABLES:
        conn.execute(
            sql.SQL('DELETE FROM {} WHERE profile_reference IN ({})').format(sql.Identifier(schema, table), victims)
        )
    return conn.execute(sql.SQL('DELETE FROM {} WHERE reference IN ({})').format(profiles, victims)).rowcount


def purge_caches():
    """Clear this process's cached copies; HTTP responses and the web app keep none (fetch is no-store)."""
    from . import company_web_publication, discovery

    company_web_publication._read.cache_clear()
    discovery._options_cache.clear()


def add_rule(conn, name, *, request_ref, masked_code=None, company_number=None, professionals=False,
             all_namesakes=False, note=None, reference=None):  # fmt: skip
    """Insert a rule and apply it at once. ``reference`` (a person_ref) fills name and context from UR evidence."""
    keys = set()
    if reference:
        row = conn.execute(
            f'SELECT source_name,masked_code,company_number,name_keys FROM {EVIDENCE} WHERE reference=%s',
            (reference,),
        ).fetchone()
        if row is None:
            raise ValueError('Unknown person reference')
        name, code, company, keys = row[0], row[1], row[2], set(row[3])
        masked_code = masked_code or code
        company_number = company_number or (None if masked_code else company)
    if len(name_key(name).split()) < 2:
        raise ValueError('Give the full name (at least two words)')
    if masked_code and not MASKED_CODE.fullmatch(masked_code):
        raise ValueError('The masked code looks like 010190-*****')
    if company_number and not re.fullmatch(r'[0-9]{11}', company_number):
        raise ValueError('The company number has 11 digits')
    if not (masked_code or company_number or all_namesakes):
        raise ValueError('Add --code or --company, or --all-namesakes to remove every person with this name')
    if not request_ref.strip():
        raise ValueError('A request reference is required')
    ensure_table(conn)
    rule_id = conn.execute(
        f'''INSERT INTO {RULES} (label,name_keys,masked_code,company_number,professionals,request_ref,note)
            VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id''',
        (name, sorted(keys | set(rule_keys(name))), masked_code, company_number, professionals, request_ref, note),
    ).fetchone()[0]
    counts, companies = apply_live(conn)
    return rule_id, counts, companies


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest='command', required=True)
    add = commands.add_parser('add', help='suppress a person and apply it now')
    add.add_argument('--name', help='full name as UR publishes it, with diacritics')
    add.add_argument('--reference', help='a person_ref from the site; fills name, code and company')
    add.add_argument('--code', help='masked personal code, e.g. 010190-*****')
    add.add_argument('--company', help='limit to one company (11 digits)')
    add.add_argument('--all-namesakes', action='store_true', help='every person with this exact name')
    add.add_argument('--professionals', action='store_true', help='also remove professional-register profiles by name')
    add.add_argument('--request-ref', required=True, help='your case reference for the request')
    add.add_argument('--note')
    remove = commands.add_parser('remove', help='delete a rule (data returns with the next import)')
    remove.add_argument('id', type=int)
    commands.add_parser('list', help='show the rules')
    commands.add_parser('apply', help='re-apply all rules and ATLAS_EXCLUDE_SPECIAL_CATEGORY_ROLES to published data')
    args = parser.parse_args(argv)
    with psycopg.connect(psycopg_url()) as conn:
        if args.command == 'add':
            if not (args.name or args.reference):
                parser.error('--name or --reference is required')
            try:
                rule_id, counts, companies = add_rule(
                    conn, args.name or '', request_ref=args.request_ref, masked_code=args.code,
                    company_number=args.company, professionals=args.professionals,
                    all_namesakes=args.all_namesakes, note=args.note, reference=args.reference,
                )  # fmt: skip
            except ValueError as error:
                parser.exit(2, f'{error}\n')
            print(f'Rule {rule_id} added. Removed: {counts}')
            if not any(counts.values()):
                print('Nothing matched now. Check the spelling (diacritics) and the code.')
        elif args.command == 'remove':
            ensure_table(conn)
            if not conn.execute(f'DELETE FROM {RULES} WHERE id=%s', (args.id,)).rowcount:
                parser.exit(1, 'No such rule\n')
            print('Rule removed. Removed people return only with the next import.')
            companies = []
        elif args.command == 'list':
            ensure_table(conn)
            for row in conn.execute(
                f'SELECT id,label,masked_code,company_number,professionals,request_ref,created_at::date FROM {RULES} ORDER BY id'
            ):
                print(*row, sep='\t')
            companies = []
        else:
            counts, companies = apply_live(conn)
            print(f'Applied. Removed: {counts}')
    if companies:
        purge_caches()
        print('Purge any HTTP/CDN cache for: ' + ' '.join(f'/company/{c}' for c in companies[:50]), file=sys.stderr)


if __name__ == '__main__':
    main()
