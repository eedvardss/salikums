"""Labelled pairs and metrics for the employer decision model.

The labels come from ads CSP linked by registration number (method 1), whose employer is therefore known:

* ``positive`` — the ad text names its true employer;
* ``mention`` — the same text names another company (a partner, customer, parent, supplier): a hard negative;
* ``similar`` — the ad paired with a similarly named company that is not in its text;
* ``agency`` — an ad posted by a staffing agency paired with that agency, which is by definition not the employer.

Pairs are judged exactly as in production: ad excerpt plus candidate company, no poster, no hint of the label.
"""

import random
from collections import defaultdict

from . import csp_employer_links as links
from . import employer_judge as judge
from . import employer_names as names

THRESHOLDS = (0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.98)


def first_token_index(index):
    """First word of a registered company's folded name -> numbers (active, not agencies)."""
    by_word = defaultdict(list)
    for key, owners in index.names.items():
        for number, kind in owners.items():
            if kind == 'name' and index.active.get(number) and not index.is_agency(number):
                by_word[key.split()[0]].append(number)
    return by_word


def pair(kind, ad_id, number, label, index, text, start=None, end=None):
    return {
        'kind': kind,
        'ad': ad_id,
        'number': number,
        'label': label,
        'company': links.short_name(index.display.get(number, '')),
        'text': judge.excerpt(text, start, end),
    }


def labelled_pairs(sample, texts, index, generic, common, *, agency_ads=(), similar_every=4, seed=7):
    """``sample``: [{'id', 'nmk'}] method-1 ads; ``texts``: id -> body; ``agency_ads``: [(id, agency number)]."""
    rng = random.Random(seed)
    by_word = first_token_index(index)
    out = []
    for row in sample:
        ad_id, truth, body = int(row['id']), row['nmk'], texts.get(int(row['id']))
        if not body or truth not in index.active or index.is_agency(truth):
            continue
        found = links.candidates(body, index, generic, common=common)
        for candidate in found:
            kind = 'positive' if candidate.number == truth else 'mention'
            out.append(
                pair(
                    kind,
                    ad_id,
                    candidate.number,
                    int(kind == 'positive'),
                    index,
                    body,
                    candidate.start,
                    candidate.end,
                )
            )
        if any(c.number == truth for c in found) and ad_id % similar_every == 0:
            word = (names.normalise_name(index.display[truth]) or ' ').split()[0]
            rivals = [n for n in by_word.get(word, ()) if n != truth and n not in {c.number for c in found}]
            if rivals:
                out.append(pair('similar', ad_id, rng.choice(rivals), 0, index, body))
    for ad_id, agency in agency_ads:
        body = texts.get(ad_id)
        if not body:
            continue
        for candidate in links.candidates(body, index, generic, keep_agencies=True, common=common):
            if candidate.number == agency:
                out.append(
                    pair(
                        'agency',
                        ad_id,
                        agency,
                        0,
                        index,
                        body,
                        candidate.start,
                        candidate.end,
                    )
                )
    return out


def metrics(pairs, scores, thresholds=THRESHOLDS):
    """Accuracy and precision/recall of 'is the employer' at each threshold, overall and for the hard negatives."""
    rows = []
    for threshold in thresholds:
        predicted = [score >= threshold for score in scores]
        tp = sum(1 for p, y in zip(predicted, pairs, strict=True) if p and y['label'])
        fp = sum(1 for p, y in zip(predicted, pairs, strict=True) if p and not y['label'])
        fn = sum(1 for p, y in zip(predicted, pairs, strict=True) if not p and y['label'])
        correct = sum(1 for p, y in zip(predicted, pairs, strict=True) if p == bool(y['label']))
        rows.append(
            {
                'threshold': threshold,
                'precision': round(tp / (tp + fp), 4) if tp + fp else None,
                'recall': round(tp / (tp + fn), 4) if tp + fn else None,
                'accuracy': round(correct / len(pairs), 4),
                'accepted': tp + fp,
                'false_positives': fp,
            }
        )
    return rows
