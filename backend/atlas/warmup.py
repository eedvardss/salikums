"""Fill the per-process caches of the landing pages once the API starts.

Rankings, discovery, funding and procurement overviews aggregate the whole snapshot on
their first request (up to a few seconds) and then serve from memory. Warming them in a
background thread keeps that wait off the first visitor; a failure here only logs, and
the request path computes the value as before.
"""

import logging
import threading

from .companies import discovery, rankings
from .funding import overview as funding_overview
from .procurement import documents as procurement_documents

log = logging.getLogger(__name__)

WARMERS = (
    ("rankings", rankings.options),
    ("discovery", discovery.options),
    ("funding", funding_overview.overview),
    ("procurement", lambda: procurement_documents.search("", "", "all", 20, 0)),
)


def warm():
    for name, load in WARMERS:
        try:
            load()
        except Exception as error:  # noqa: BLE001 - warming is best effort; requests retry on their own
            log.warning("Cache warm-up of %s skipped: %s", name, error)


def start():
    thread = threading.Thread(target=warm, name="cache-warmup", daemon=True)
    thread.start()
    return thread
