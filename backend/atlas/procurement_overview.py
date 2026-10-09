"""Procurement counts shown on a company overview: tenders and bids, awards outside EIS, catalogue orders."""

from . import award_activity, catalogue_activity
from .procurement_activity import activity_counts


def counts(conn, registration_number):
    """Merged counts; a source that is not imported contributes nothing. None when none is."""
    result = activity_counts(conn, registration_number) or {}
    awards = award_activity.counts(conn, registration_number)
    if awards is not None:
        result["awards"] = awards
    result.update(catalogue_activity.counts(conn, registration_number) or {})
    return result or None
