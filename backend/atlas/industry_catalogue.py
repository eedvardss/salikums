"""Official CSP code-name lookup; does not infer a company's NACE revision."""

import csv
from functools import lru_cache
from importlib.resources import files

from .domain import search_text

SOURCE_URL = 'https://data.gov.lv/dati/dataset/nace21'
CLASSIFICATION = 'NACE 2.1'


@lru_cache
def catalogue():
    with files('atlas').joinpath('data/nace21.csv').open(encoding='utf-8-sig', newline='') as f:
        return {
            r['Code'].replace('.', ''): {'code': r['Code'], 'name': ' '.join(r['Name'].split())}
            for r in csv.DictReader(f)
            if r['Code'].replace('.', '').isdigit()
        }


@lru_cache
def search_entries():
    """(code, name, accent-folded name) for every catalogue entry, folded once."""
    return tuple((code, item['name'], search_text(item['name'])) for code, item in catalogue().items())


def industry_options(counts):
    """Include available leaf codes and broader divisions/groups for prefix search."""
    known = catalogue()
    totals = {}
    for row in counts:
        code = row['industry'].replace('.', '')
        totals[code] = totals.get(code, 0) + row['count']
    options = []
    for code in sorted(set(known) | set(totals)):
        count = sum(n for c, n in totals.items() if c.startswith(code))
        if count:
            options.append(
                {
                    'industry': code,
                    'code': known.get(code, {}).get('code', code),
                    'name': known.get(code, {}).get('name'),
                    'count': count,
                }
            )
    # A single-child group with the identical title adds no useful choice.
    return [
        o
        for o in options
        if not any(
            other['industry'] != o['industry']
            and other['industry'].startswith(o['industry'])
            and o['name']
            and other['name'] == o['name']
            and other['count'] == o['count']
            for other in options
        )
    ]
