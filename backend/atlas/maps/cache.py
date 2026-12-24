"""Shared bounded caches, atomic file writes and read-only SQLite reuse for map modules."""

import asyncio
import hashlib
import json
import math
import os
import sqlite3
import tempfile
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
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


GIB = 1024**3


def env_number(name, default):
    """A positive number from the environment; a missing or invalid value keeps ``default``."""
    try:
        value = float(os.environ[name])
    except (KeyError, ValueError):
        return default
    return value if math.isfinite(value) and value > 0 else default


class DiskBudget:
    """Byte and file limits for a directory of stored tiles.

    The store is counted once in the background and then tracked per write, so
    no request walks the directory. Only after a limit is passed are the files
    fetched longest ago removed, ``keep`` files last, until the store is back
    under 95% of its limits.
    """

    def __init__(self, root, pattern, limits, keep=lambda path: False):
        self.root = root  # Callables, so tests and modules can repoint them.
        self.pattern = pattern
        self.limits = limits
        self.keep = keep
        self.bytes = self.files = None
        self._lock = threading.Lock()
        self._prune_lock = threading.Lock()

    def write(self, path, data):
        """Atomically store ``data`` at ``path`` and account for its size."""
        path = Path(path)
        try:
            old = path.stat().st_size
        except OSError:
            old = None
        write_atomic(path, data)
        self.added(len(data) - (old or 0), 0 if old is not None else 1)

    def added(self, size, files=1):
        with self._lock:
            unknown = self.bytes is None
            if not unknown:
                self.bytes += size
                self.files += files
            due = unknown or self._over()
        if due and not self._prune_lock.locked():
            threading.Thread(target=self.prune, kwargs={"wait": False}, daemon=True).start()

    def _over(self):
        max_bytes, max_files = self.limits()
        return self.bytes > max_bytes or self.files > max_files

    def prune(self, wait=True):
        """Recount the store and remove its oldest files beyond the limits."""
        if not self._prune_lock.acquire(blocking=wait):
            return 0
        removed = 0
        try:
            files = []
            for path in Path(self.root()).glob(self.pattern):
                try:
                    stat = path.stat()
                except OSError:
                    continue
                files.append((self.keep(path), stat.st_mtime, stat.st_size, path))
            total, count = sum(item[2] for item in files), len(files)
            max_bytes, max_files = self.limits()
            if total > max_bytes or count > max_files:
                target_bytes, target_files = (
                    max_bytes - max_bytes // 20,
                    max_files - max_files // 20,
                )
                for _, _, size, path in sorted(files, key=lambda item: item[:2]):
                    if total <= target_bytes and count <= target_files:
                        break
                    try:
                        path.unlink()
                    except OSError:
                        continue
                    total -= size
                    count -= 1
                    removed += 1
            with self._lock:
                self.bytes, self.files = total, count
        finally:
            self._prune_lock.release()
        return removed


@dataclass(frozen=True)
class TileStorage:
    """How much a tile cache may keep in memory and on disk."""

    memory_bytes: int
    limits: Callable[[], tuple[int, int]]  # Current (bytes, files) allowed on disk.
    max_tile: int = 2 * 1024 * 1024


@dataclass(frozen=True)
class TileLoading:
    """The fixed pool that fetches tiles, and what a caller hears when it is full."""

    workers: int
    pending: int
    busy: str
    retry_after: float = 30
    name: str = "tiles"


class StoredTiles:
    """Tiles kept on disk and always answered from there at once.

    A copy older than ``refresh_after`` seconds is still returned immediately;
    its replacement is fetched in the background and a failed refresh keeps it.
    Blank provider tiles are stored like any other, so empty areas are not asked
    again. Concurrent misses and refreshes of one key share a single ``load``;
    loads run on a fixed pool with a bounded queue.
    """

    def __init__(self, root, refresh_after, validate, storage, loading):
        self.root = Path(root)
        self.refresh_after = refresh_after
        self.validate = validate
        self.busy = loading.busy
        self.max_tile = storage.max_tile
        self.retry_after = loading.retry_after
        self.memory = ByteLRU(max_bytes=storage.memory_bytes, size=lambda item: len(item[0]))
        self.budget = DiskBudget(lambda: self.root, "*/*/*/*.png", storage.limits)
        self.flights = {}
        self.retry = {}
        self._lock = threading.Lock()
        self._pending = threading.BoundedSemaphore(loading.pending)
        self._pool = ThreadPoolExecutor(
            max_workers=loading.workers, thread_name_prefix=loading.name
        )

    def path(self, key):
        *parts, last = key
        return self.root.joinpath(*map(str, parts), f"{last}.png")

    def clear(self):
        self.memory.clear()
        with self._lock:
            self.retry.clear()

    def stale(self, fetched):
        return time.time() - fetched > self.refresh_after

    def stored(self, key):
        """``(data, fetched_at)`` from memory or disk, or None; never the network."""
        cached = self.memory.get(key)
        if cached is not None:
            return cached
        try:
            path = self.path(key)
            stat = path.stat()
            if stat.st_size > self.max_tile:
                return None
            cached = (self.validate(path.read_bytes()), min(stat.st_mtime, time.time()))
        except (OSError, ValueError):
            return None
        self.memory.put(key, cached)
        return cached

    def save(self, key, data, fetched=None):
        fetched = time.time() if fetched is None else fetched
        with suppress(
            OSError
        ):  # A read-only cache disk must not discard a valid official response.
            self.budget.write(self.path(key), data)
        self.memory.put(key, (data, fetched))
        return data, fetched

    def schedule(self, key, load):
        """Start (or join) the single load of ``key``; None while backing off or full."""
        with self._lock:
            if key in self.flights:
                return self.flights[key]
            if self.retry.get(key, 0) > time.monotonic() or not self._pending.acquire(
                blocking=False
            ):
                return None
            future = self.flights[key] = Future()

        def run():
            try:
                future.set_result(self.save(key, self.validate(load())))
            except Exception as error:  # noqa: BLE001 - the failure is handed to the waiting request
                with self._lock:
                    if len(self.retry) > 4096:
                        self.retry.clear()
                    self.retry[key] = time.monotonic() + self.retry_after
                future.set_exception(error)
            finally:
                with self._lock:
                    self.flights.pop(key, None)
                self._pending.release()

        try:
            self._pool.submit(run)
        except RuntimeError:
            with self._lock:
                self.flights.pop(key, None)
            self._pending.release()
            return None
        return future

    def _found(self, key, cached, load):
        if self.stale(cached[1]):
            self.schedule(key, load)  # Never on the request path.
        return cached

    def get(self, key, load, timeout=30):
        """Blocking lookup for scripts and sync routes."""
        cached = self.stored(key)
        if cached is not None:
            return self._found(key, cached, load)
        future = self.schedule(key, load)
        if future is None:
            raise HTTPException(503, self.busy)
        return future.result(timeout=timeout)

    async def aget(self, key, load, timeout=30):
        """Like ``get`` without holding a worker thread while the source renders."""
        cached = self.memory.get(key)
        if cached is None:
            cached = await asyncio.to_thread(self.stored, key)
        if cached is not None:
            return self._found(key, cached, load)
        future = self.schedule(key, load)
        if future is None:
            raise HTTPException(503, self.busy)
        pending = asyncio.wrap_future(future)
        # Observe failures even when every browser waiter has gone away, and do
        # not let one cancelled request cancel the shared load or its disk write.
        pending.add_done_callback(lambda done: None if done.cancelled() else done.exception())
        return await asyncio.wait_for(asyncio.shield(pending), timeout)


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


def staging_file(directory, prefix, suffix=".sqlite"):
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
    with open(path, "rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def stream_download(response, path, max_bytes, too_large, incomplete):
    """Copy a bounded HTTP body to ``path``, checking any declared Content-Length."""
    expected = int(response.headers.get("Content-Length", "0"))
    if expected > max_bytes:
        raise ValueError(too_large)
    size = 0
    with open(path, "wb") as output:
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
            return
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
            db = sqlite3.connect(
                f"file:{path}?mode=ro", uri=True, timeout=timeout, check_same_thread=False
            )
            db.execute("PRAGMA query_only=ON")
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
