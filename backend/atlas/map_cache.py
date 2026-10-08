"""Shared bounded caches, atomic file writes and read-only SQLite reuse for map modules."""

from collections import OrderedDict
from concurrent.futures import Future
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
from urllib.request import HTTPRedirectHandler, build_opener

from fastapi import HTTPException


class ByteLRU:
    """Thread-safe LRU bounded by entry count and a running byte total.

    ``size`` maps a stored value to its byte cost, so entries can carry
    metadata such as expiry or fetch times next to their payload.
    """

    def __init__(self, max_entries=None, max_bytes=None, size=len):
        self.max_entries = max_entries
        self.max_bytes = max_bytes
        self.size = size
        self.bytes = 0
        self._items = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key, default=None):
        with self._lock:
            value = self._items.get(key, default)
            if key in self._items:
                self._items.move_to_end(key)
            return value

    def put(self, key, value):
        with self._lock:
            old = self._items.pop(key, None)
            if old is not None:
                self.bytes -= self.size(old)
            self._items[key] = value
            self.bytes += self.size(value)
            while self._items and (
                (self.max_entries is not None and len(self._items) > self.max_entries)
                or (self.max_bytes is not None and self.bytes > self.max_bytes)
            ):
                self.bytes -= self.size(self._items.popitem(last=False)[1])

    __setitem__ = put

    def pop(self, key, default=None):
        with self._lock:
            if key not in self._items:
                return default
            value = self._items.pop(key)
            self.bytes -= self.size(value)
            return value

    def clear(self):
        with self._lock:
            self._items.clear()
            self.bytes = 0

    def __contains__(self, key):
        return key in self._items

    def __len__(self):
        return len(self._items)

    def __iter__(self):
        with self._lock:
            return iter(list(self._items))


class FlightCache:
    """Expiring bytes whose concurrent misses share one ``load()`` call.

    A new load needs one of the shared worker ``slots`` (503 ``busy`` otherwise);
    callers waiting on someone else's load never hold a slot. Failures are
    delivered to every waiter and are never cached.
    """

    def __init__(self, max_entries, max_bytes, slots, busy, wait):
        self.items = ByteLRU(max_entries, max_bytes, size=lambda item: len(item[1]))
        self.flights = {}
        self.lock = threading.Lock()
        self.slots = slots
        self.busy = busy
        self.wait = wait

    def _fresh(self, key):
        item = self.items.get(key)
        if item and item[0] > time.monotonic():
            return item[1]
        return None

    def get(self, key, ttl, load, use_slots=True):
        with self.lock:
            data = self._fresh(key)
            if data is not None:
                return data
            self.items.pop(key)
            flight = self.flights.get(key)
        if flight is not None:
            return flight.result(timeout=self.wait)
        if use_slots and not self.slots.acquire(timeout=1):
            raise HTTPException(503, self.busy)
        try:
            with self.lock:
                data = self._fresh(key)
                if data is not None:
                    return data
                flight = self.flights.get(key)
                owner = flight is None
                if owner:
                    flight = self.flights[key] = Future()
            if not owner:
                return flight.result(timeout=self.wait)
            try:
                data = load()
                self.items.put(key, (time.monotonic() + ttl, data))
                flight.set_result(data)
                return data
            except Exception as exc:
                flight.set_exception(exc)
                raise
            finally:
                with self.lock:
                    self.flights.pop(key, None)
        finally:
            if use_slots:
                self.slots.release()


def write_atomic(path, data, durable=False):
    """Replace ``path`` with bytes or text only after the whole write succeeded.

    ``durable`` also flushes the new content to disk before it becomes visible.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(data.encode() if isinstance(data, str) else data)
            if durable:
                handle.flush()
                os.fsync(handle.fileno())
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def staging_file(directory, prefix, suffix='.sqlite'):
    """A new private empty file beside its destination, so publishing is an atomic rename."""
    descriptor, name = tempfile.mkstemp(prefix=prefix, suffix=suffix, dir=directory)
    os.close(descriptor)
    return Path(name)


def write_json_atomic(path, value):
    write_atomic(path, json.dumps(value))


def encode_snapshot(data, max_bytes, message):
    """Compact UTF-8 JSON of a validated snapshot, refusing oversized output."""
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
    if len(payload) > max_bytes:
        raise ValueError(message)
    return payload


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def stream_download(response, path, max_bytes, too_large, incomplete):
    """Copy a bounded HTTP body to ``path``, checking any declared Content-Length."""
    expected = int(response.headers.get('Content-Length', '0'))
    if expected > max_bytes:
        raise ValueError(too_large)
    size = 0
    with open(path, 'wb') as output:
        while chunk := response.read(1024 * 1024):
            size += len(chunk)
            if size > max_bytes:
                raise ValueError(too_large)
            output.write(chunk)
    if expected and size != expected:
        raise ValueError(incomplete)
    return size


def retry(call, attempts, delay=lambda attempt: attempt + 1):
    """Return ``call()``, retrying any failure with ``delay(attempt)`` seconds of backoff."""
    for attempt in range(attempts):
        try:
            return call()
        except Exception:
            if attempt == attempts - 1:
                raise
            time.sleep(delay(attempt))


class _NoRedirect(HTTPRedirectHandler):
    def __init__(self, message):
        self.message = message

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # None makes urllib raise the redirect as an HTTPError instead.
        if self.message is None:
            return None
        raise ValueError(self.message)


def no_redirect_opener(message=None):
    """urllib opener for fixed official endpoints that must never be redirected."""
    return build_opener(_NoRedirect(message))


class ReadOnlySQLite:
    """Bounded reuse of read-only SQLite connections.

    Opening a connection and parsing its schema costs more than a typical tile
    lookup. Idle connections are kept per file identity, so an atomically
    replaced snapshot is never read through a connection to its predecessor.
    Every checkout ends its read transaction before the connection is reused.
    """

    def __init__(self, idle=4):
        self.idle = idle
        self._pool = {}
        self._lock = threading.Lock()

    @contextmanager
    def connect(self, path, timeout):
        path = str(path)
        stat = os.stat(path)
        identity = (stat.st_dev, stat.st_ino)
        db = None
        with self._lock:
            idle = self._pool.get(path, [])
            while idle:
                candidate_identity, candidate = idle.pop()
                if candidate_identity == identity:
                    db = candidate
                    break
                candidate.close()
        if db is None:
            db = sqlite3.connect(f'file:{path}?mode=ro', uri=True, timeout=timeout, check_same_thread=False)
            db.execute('PRAGMA query_only=ON')
        try:
            yield db
        finally:
            try:
                if db.in_transaction:
                    db.rollback()
                reusable = True
            except sqlite3.Error:
                reusable = False
            with self._lock:
                idle = self._pool.setdefault(path, [])
                if reusable and len(idle) < self.idle:
                    idle.append((identity, db))
                    db = None
            if db is not None:
                db.close()


READ_ONLY = ReadOnlySQLite()
