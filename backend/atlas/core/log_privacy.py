"""Keep search text out of server logs: request URLs are logged without their query string.

Searches travel in query strings (``?q=<name>``), so a normal access log would
hold the names people looked up. Importing ``atlas.api`` installs the filter on
uvicorn's access logger; nothing else in the app logs request URLs.
"""

import logging


class StripQueryString(logging.Filter):
    """uvicorn.access formats ``(client, method, full_path, http_version, status)``."""

    def filter(self, record):
        args = record.args
        if (
            isinstance(args, tuple)
            and len(args) >= 3
            and isinstance(args[2], str)
            and "?" in args[2]
        ):
            record.args = (*args[:2], args[2].partition("?")[0], *args[3:])
        return True


def install(name="uvicorn.access"):
    logger = logging.getLogger(name)
    if not any(isinstance(f, StripQueryString) for f in logger.filters):
        logger.addFilter(StripQueryString())
