"""Explainable metric distributions across comparable other companies."""

import math

METRICS = ('turnover', 'profit_after_tax', 'margin', 'employees')


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def quantile(ordered, fraction):
    """Linear interpolation at (n-1)*p, including singleton populations."""
    if not ordered:
        return None
    position = (len(ordered) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def midrank_percentile(values, own):
    """100 * (values below + half of equal values) / count, rounded to 0.1."""
    if not values or own is None:
        return None
    below = sum(value < own for value in values)
    equal = sum(value == own for value in values)
    return round((below + equal / 2) / len(values) * 100, 1)


def peer_benchmarks(peers, company):
    """Exclude the selected entity; unknown metrics never become zeroes.

    Percentiles describe value position, not quality: 100 * (below + half of
    ties) / known peers. They are independent of table sorting and direction.
    """
    others = [row for row in peers if row['registration_number'] != company['registration_number']]
    metrics = {}
    for metric in METRICS:
        values = sorted(row[metric] for row in others if finite(row.get(metric)))
        own = company.get(metric)
        own = own if finite(own) else None
        percentile = midrank_percentile(values, own)
        q1, q3 = quantile(values, 0.25), quantile(values, 0.75)
        metrics[metric] = {
            'count': len(values),
            'missing_count': len(others) - len(values),
            'q1': q1,
            'median': quantile(values, 0.5),
            'q3': q3,
            'iqr': q3 - q1 if q1 is not None else None,
            'selected_value': own,
            'selected_percentile': percentile,
        }
    return {
        'population_count': len(others),
        'selected_excluded': True,
        'quantile_method': 'linear_n_minus_1',
        'percentile_method': 'midrank',
        'report_basis': 'individual_calendar_year_EUR',
        'metrics': metrics,
    }
