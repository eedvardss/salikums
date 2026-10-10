"""Confirm that a company named in a job ad is the employer the position is advertised for.

The Laya decision model (Apache-2.0, about 1 GB) answers one yes/no question about (ad excerpt, candidate company).
It runs through ``laya_worker.py`` in its own virtualenv (``.runtime/laya-venv``), never in the backend one, and
nothing leaves the machine. The checkpoint is the multilingual one fine-tuned on registration-number-linked ads
(``.runtime/laya-employer-ft``) when it exists, else the published zero-shot checkpoint.
"""

import json
import subprocess

from . import open_data

LAYA_PYTHON = open_data.RUNTIME / 'laya-venv/bin/python'
LAYA_WORKER = open_data.RUNTIME.parent / 'backend/atlas/laya_worker.py'
LAYA_CHECKPOINT = open_data.RUNTIME / 'laya-employer-ft'
EXCERPT_CHARS = 1400
WINDOW = 350

QUESTION = (
    'Is the company the employer that will hire for this position (the end employer, the agency client), '
    'and not a partner, supplier, customer, parent group, place or the recruitment agency itself?'
)


def excerpt(body, start=None, end=None, limit=EXCERPT_CHARS):
    """The ad opening plus the text around the first mention (character offsets of ``body``), whitespace collapsed."""
    body = str(body or '')
    half = limit // 2
    if len(body) <= limit or start is None or start < half:
        return ' '.join(body[:limit].split())[:limit]
    around = ' '.join(body[max(start - WINDOW, half) : (end or start) + WINDOW].split())
    return f'{" ".join(body[:half].split())} [...] {around}'[:limit]


def state(company, text):
    return f'Job ad (posted by a recruitment agency for an employer): {text}\nCompany in question: {company}'


class LayaJudge:
    name = 'laya'

    def __init__(self, python=LAYA_PYTHON, worker=LAYA_WORKER, model=None):
        self.python, self.worker = python, worker
        self.model = model or (str(LAYA_CHECKPOINT) if LAYA_CHECKPOINT.exists() else None)

    def score(self, items):
        """``items``: dicts with company and text. One probability per item."""
        lines = [
            json.dumps({'id': n, 'state': state(i['company'], i['text']), 'question': QUESTION})
            for n, i in enumerate(items)
        ]
        command = [str(self.python), str(self.worker)] + (['--model', self.model] if self.model else [])
        done = subprocess.run(command, input='\n'.join(lines), capture_output=True, text=True, check=True)
        scores = {}
        for line in done.stdout.splitlines():
            if line.startswith('{'):
                row = json.loads(line)
                scores[row['id']] = row['p']
        return [scores[n] for n in range(len(items))]
