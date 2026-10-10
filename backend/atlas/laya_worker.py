"""Score yes/no questions with the Laya decision model. Runs in its own virtualenv, never in the backend one.

    .runtime/laya-venv/bin/python backend/atlas/laya_worker.py [--model DIR_OR_HUB] < pairs.jsonl > scores.jsonl

Each input line is ``{"id": ..., "state": "<ad excerpt>", "question": "<yes/no statement>"}``; each output line
``{"id": ..., "p": <probability the answer is yes>}``. Only the standard library and ``laya`` are imported.
"""

import argparse
import json
import sys

HUB = 'convaiinnovations/laya'
SUBFOLDER = 'multilingual'
TRUE = 'yes, the company is the employer the position is advertised for'
FALSE = 'no, the company is only mentioned, or is the recruiting agency itself'


def load(model=None):
    import laya

    if model:
        return laya.load(model)
    return laya.load(HUB, subfolder=SUBFOLDER)


def question(text):
    return {
        'type': 'noul',
        'instructions': text,
        'criteria': {'true': TRUE, 'false': FALSE},
    }


def score(agent, items, batch_size=16, max_len=1024):
    """Probabilities for ``items`` (dicts with state and question)."""
    out = []
    for start in range(0, len(items), batch_size):
        chunk = items[start : start + batch_size]
        for item in chunk:
            result = agent.predict(item['state'], {'q': question(item['question'])}, max_len=max_len)
            out.append(float(result['answers']['q']['noul']))
    return out


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument(
        '--model',
        help='local checkpoint directory; default: the multilingual hub checkpoint',
    )
    parser.add_argument('--batch-size', type=int, default=16)
    args = parser.parse_args(argv)
    items = [json.loads(line) for line in sys.stdin if line.strip()]
    agent = load(args.model)
    for item, p in zip(items, score(agent, items, args.batch_size), strict=True):
        print(json.dumps({'id': item['id'], 'p': p}), flush=True)


if __name__ == '__main__':
    main()
