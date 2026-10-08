"""Refresh the official Latvian CSP NACE 2.1 reference dictionary; never infer company revisions."""

import csv
import hashlib
import io
import json
from datetime import UTC, datetime
from pathlib import Path
from urllib.request import urlopen

URL = 'https://data.gov.lv/dati/lv/dataset/955fc5d0-408b-4242-8f41-d74ac0b26c79/resource/2ee9a054-6cce-4919-9921-41b269494da3/download/nace_21.csv'
ROOT = Path(__file__).resolve().parents[1] / 'backend/atlas/data'
if __name__ == '__main__':
    with urlopen(URL, timeout=30) as response:
        payload = response.read()
    rows = list(csv.DictReader(io.StringIO(payload.decode('utf-8-sig'))))
    if (
        len(rows) < 900
        or not all(r.get('Code') and r.get('Name') for r in rows)
        or len({r['Code'] for r in rows}) != len(rows)
    ):
        raise ValueError('Unexpected dictionary schema or coverage; previous file retained')
    target = ROOT / 'nace21.csv'
    temporary = target.with_suffix('.tmp')
    temporary.write_bytes(payload)
    temporary.replace(target)
    (ROOT / 'nace21-source.json').write_text(
        json.dumps(
            {
                'publisher': 'Centrālā statistikas pārvalde',
                'classification': 'NACE 2.1',
                'licence': 'CC0 1.0',
                'source_url': URL,
                'retrieved_at': datetime.now(UTC).isoformat(),
                'sha256': hashlib.sha256(payload).hexdigest(),
                'rows': len(rows),
            },
            ensure_ascii=False,
            indent=2,
        )
        + '\n'
    )
    print(f'Published {len(rows)} dictionary entries.')
