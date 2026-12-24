"""Coalesced, bounded production of vector tiles for concurrent requests."""

import threading
from concurrent.futures import Future, ThreadPoolExecutor
from functools import partial

from fastapi import HTTPException

# Fast prepared-file reads never wait behind per-source geometry encoding.
_READ_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="vector-cache-read")


class TileDelivery:
    """Coalesced, bounded tile production: a cache lookup, then an encoder.

    Lookups run in a small shared read pool, so prepared tiles never wait behind
    CPU-bound encoding. Concurrent requests for one tile share a future; at most
    MAX_FLIGHTS tiles and MAX_ENCODING encodings are admitted before 503.
    """

    MAX_FLIGHTS = 4096
    MAX_ENCODING = 1024

    def __init__(self, pool, cache):
        self.pool = pool
        self.cache = cache
        self.lock = threading.Lock()
        self.flights = {}
        self.encoding = 0

    def remembered(self, key):
        return self.cache.get(key)

    def deliver(self, key, lookup, generate):
        """Future of tile bytes: ``lookup()`` may return None, then ``generate()`` runs."""
        with self.lock:
            if key in self.flights:
                return self.flights[key]
            if len(self.flights) >= self.MAX_FLIGHTS:
                raise HTTPException(503, "Karte ir noslogota.")
            future = Future()
            self.flights[key] = future
        future.add_done_callback(partial(self._flight_completed, key))
        try:
            _READ_POOL.submit(lookup).add_done_callback(
                partial(self._flight_looked_up, future, generate)
            )
        except Exception as error:  # noqa: BLE001 - the failure is handed to the waiting request
            future.set_exception(error)
        return future

    @staticmethod
    def _settle_flight(future, source):
        """Hand ``source``'s result or failure to ``future`` unless it is already settled."""
        if future.done():
            return
        try:
            future.set_result(source.result())
        except Exception as error:  # noqa: BLE001 - the failure is handed to the waiting request
            future.set_exception(error)

    def _flight_completed(self, key, result):
        """Remember a successful tile and end the flight either way."""
        try:
            self.cache.put(key, result.result())
        except Exception:  # noqa: BLE001,S110 - the waiting request already holds this failure
            pass  # The awaited future retains the failure for its callers.
        finally:
            with self.lock:
                self.flights.pop(key, None)

    def _flight_encoded(self, future, result):
        with self.lock:
            self.encoding -= 1
        self._settle_flight(future, result)

    def _flight_looked_up(self, future, generate, result):
        """Settle from the cache lookup, or start encoding when it found nothing."""
        try:
            if result.result() is not None:
                self._settle_flight(future, result)
                return
            self._start_encoding(future, generate)
        except Exception as error:  # noqa: BLE001 - the failure is handed to the waiting request
            if not future.done():
                future.set_exception(error)

    def _start_encoding(self, future, generate):
        """Admit one encoding (503 past MAX_ENCODING) and settle ``future`` when it ends."""
        with self.lock:
            if self.encoding >= self.MAX_ENCODING:
                raise HTTPException(503, "Karte ir noslogota.")
            self.encoding += 1
        try:
            generated = self.pool.submit(generate)
        except Exception:
            with self.lock:
                self.encoding -= 1
            raise
        generated.add_done_callback(partial(self._flight_encoded, future))
