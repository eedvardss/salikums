"""Local SQLite indexes of single municipal VZD packets, built on first use.

The spatial index supplies an object's official municipal packet, never a name or
prefix guess. Only allowlisted facts are indexed, and an index is swapped in whole.
"""

import json
import os
import re
import sqlite3
import threading
import time
import uuid
import xml.etree.ElementTree as ET
import zlib
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime

from fastapi import HTTPException

from ...core.paths import RUNTIME
from ..vector import cadastre
from .cadastral_archive import MAX_EXPANDED, RESOURCES, open_archive, read_member
from .cadastral_records import NS, cadastral_record, iso_date

SOURCE = "https://data.gov.lv/dati/dataset/kadastra-informacijas-sistemas-atvertie-dati"

# Bump when a resource's retained facts change, so cached indexes rebuild.
VERSIONS = {"building": 2}
ROOT = RUNTIME / "cadastral-profiles"
MAX_SECONDS = 120
TTL = 24 * 3600
_LOCK = threading.Lock()
_FLIGHTS = {}
_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="cadastral-profile")
_WORKERS = threading.BoundedSemaphore(2)
PACKET_METADATA = ("PreparedDate", "PacketId", "FilePartCount", "FilePartNr", "ATVK")
MAX_RECORDS = 4_000_000


class _PacketReader:
    """Streams one inflated municipal XML packet into the facts table within its budgets."""

    def __init__(self, info, resource, db):
        self.info = info
        self.resource = resource
        self.db = db
        self.parser = ET.XMLPullParser(events=("start", "end"))
        self.expanded = self.checksum = self.count = 0
        self.started = time.monotonic()
        self.stack = []
        self.metadata = {}
        self.prior_tail = b""
        self.root_tag = NS + RESOURCES[resource][1] + "FullData"
        self.expected_item = RESOURCES[resource][1] + "ItemData"

    def feed(self, raw):
        self._account(raw)
        self.parser.feed(raw)
        for event, element in self.parser.read_events():
            if event == "start":
                self._open(element)
            else:
                self._close(element)

    def _account(self, raw):
        """Track size and CRC, enforce the expansion/time budgets and refuse DTDs."""
        self.expanded += len(raw)
        self.checksum = zlib.crc32(raw, self.checksum)
        if (
            self.expanded > min(self.info.file_size, MAX_EXPANDED)
            or time.monotonic() - self.started > MAX_SECONDS
        ):
            raise ValueError("Municipal XML budget exceeded")
        scan = self.prior_tail + raw
        self.prior_tail = scan[-16:]
        if b"<!DOCTYPE" in scan or b"<!ENTITY" in scan:
            raise ValueError("DTD is not allowed")

    def _open(self, element):
        if not self.stack and element.tag != self.root_tag:
            raise ValueError("Wrong source XML schema")
        self.stack.append(element)

    def _close(self, element):
        tag = element.tag.removeprefix(NS)
        if len(self.stack) == 2 and tag in PACKET_METADATA:
            self.metadata[tag] = element.text or ""
        if tag == self.expected_item:
            record = cadastral_record(self.resource, element)
            for kind, ref, facts in [record] if isinstance(record, tuple) else record or []:
                self._store(kind, ref, facts)
            self.stack[-2].remove(element)
            element.clear()
        self.stack.pop()

    def _store(self, kind, ref, facts):
        payload = json.dumps(facts, ensure_ascii=False, allow_nan=False)
        try:
            self.db.execute("INSERT INTO facts VALUES(?,?,?)", (kind, ref, payload))
        except sqlite3.IntegrityError:
            # VZD repeats a few identical building records in Riga.
            # Deduplicate exact public facts only; never pick a winner
            # when two source records disagree about the same object.
            prior = self.db.execute(
                "SELECT value FROM facts WHERE kind=? AND reference=?", (kind, ref)
            ).fetchone()
            if prior is None or json.loads(prior[0]) != facts:
                raise ValueError("Conflicting cadastral records") from None
        self.count += 1
        if self.count > MAX_RECORDS:
            raise ValueError("Municipal record budget exceeded")


def _inflate(compressed, inflater, feed):
    """Inflate raw-deflate bytes in bounded steps, passing each piece to feed."""
    for offset in range(0, len(compressed), 65536):
        chunk = compressed[offset : offset + 65536]
        while chunk:
            feed(inflater.decompress(chunk, 2 * 1024 * 1024))
            chunk = inflater.unconsumed_tail
    feed(inflater.flush())


def _parse_packet(compressed, info, resource, region, db):
    reader = _PacketReader(info, resource, db)
    inflater = zlib.decompressobj(-15)
    _inflate(compressed, inflater, reader.feed)
    reader.parser.close()
    if (
        not inflater.eof
        or inflater.unused_data
        or reader.expanded != info.file_size
        or reader.checksum != info.CRC
    ):
        raise ValueError("Corrupt or truncated municipal packet")
    _check_packet_identity(reader.metadata, region)
    return reader.metadata


def _check_packet_identity(metadata, region):
    if metadata.get("ATVK") != region or not iso_date(metadata.get("PreparedDate", "")):
        raise ValueError("Wrong municipal packet identity")
    if metadata.get("FilePartCount") != "1" or metadata.get("FilePartNr") != "1":
        raise ValueError("Multi-part municipal packet not supported")


def _cache_path(resource, region):
    if resource not in RESOURCES or not re.fullmatch(r"\d{7}", region):
        raise ValueError("Invalid municipal identity")
    return ROOT / f"{resource}-{region}.sqlite"


def _indexed_source(path):
    """The source record of an already built index, or {}."""
    if not path.exists():
        return {}
    with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as db:
        return json.loads(db.execute("SELECT value FROM metadata").fetchone()[0])


def _municipal_member(resource, region, members):
    stem = RESOURCES[resource][1]
    matches = [
        member
        for member in members
        if re.fullmatch(rf"{stem}/{region}_\d{{8}}_\d+/[A-Fa-f0-9-]+\.xml", member.filename)
    ]
    if len(matches) != 1:
        raise ValueError("Missing or ambiguous municipal packet")
    return matches[0]


def _build_index(path, compressed, info, resource, region, etag):
    """Parse a packet into a new SQLite index and swap it in only when complete."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix("." + uuid.uuid4().hex + ".tmp")
    try:
        with closing(sqlite3.connect(temp)) as db:
            db.executescript(
                "CREATE TABLE facts(kind TEXT, reference TEXT, value TEXT, PRIMARY KEY(kind,reference)); CREATE TABLE metadata(value TEXT);"
            )
            meta = _parse_packet(compressed, info, resource, region, db)
            source = {
                "name": "Valsts zemes dienests",
                "url": SOURCE,
                "licence": "CC-BY-4.0",
                "preparedAt": meta["PreparedDate"],
                "fetchedAt": datetime.now(UTC).isoformat(),
                "etag": etag,
                "version": VERSIONS.get(resource, 1),
            }
            db.execute("INSERT INTO metadata VALUES(?)", (json.dumps(source),))
            db.commit()
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def _ensure_index(resource, region):
    """Path of a current index, checking the source at most once per TTL."""
    path = _cache_path(resource, region)
    prior = _indexed_source(path)
    current = bool(prior) and prior.get("version", 1) == VERSIONS.get(resource, 1)
    if current and time.time() - path.stat().st_mtime < TTL:
        return path
    url, etag, total, members = open_archive(resource)
    if current and prior.get("etag") == etag:
        os.utime(path, None)
        return path
    info = _municipal_member(resource, region, members)
    compressed = read_member(url, etag, total, info)
    _build_index(path, compressed, info, resource, region, etag)
    return path


def _shared_index(resource, region):
    key = (resource, region)
    with _LOCK:
        future = _FLIGHTS.get(key)
        if future is None:
            if not _WORKERS.acquire(blocking=False):
                raise ValueError("Cadastral imports busy")

            def task():
                try:
                    return _ensure_index(resource, region)
                finally:
                    _WORKERS.release()

            future = _POOL.submit(task)
            _FLIGHTS[key] = future
    try:
        return future.result(timeout=150)
    finally:
        if future.done():
            with _LOCK:
                if _FLIGHTS.get(key) is future:
                    del _FLIGHTS[key]


def _query_index(resource, region, sql, params):
    path = _shared_index(resource, region)
    with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as db:
        rows = db.execute(sql, params).fetchall()
        source = json.loads(db.execute("SELECT value FROM metadata").fetchone()[0])
    source.pop("etag", None)
    source.pop("version", None)
    return rows, source


def load_facts(resource, region, kind, reference):
    rows, source = _query_index(
        resource, region, "SELECT value FROM facts WHERE kind=? AND reference=?", (kind, reference)
    )
    return json.loads(rows[0][0]) if rows else {}, source


def lookup_facts(resource, region, kind, references):
    """Exact facts for several references of one kind: {reference: facts}."""
    references = sorted(set(references))[:1000]
    marks = ",".join("?" * len(references))
    rows, source = _query_index(
        resource,
        region,
        f"SELECT reference, value FROM facts WHERE kind=? AND reference IN ({marks})",
        (kind, *references),
    )
    return {ref: json.loads(value) for ref, value in rows}, source


def child_facts(resource, region, kind, parent, limit=1000):
    """Rows keyed "<parent>:<child>" by the source's explicit relation."""
    rows, source = _query_index(
        resource,
        region,
        "SELECT reference, value FROM facts WHERE kind=? AND reference>? AND reference<? ORDER BY reference LIMIT ?",
        (kind, parent + ":", parent + ";", limit),
    )
    return [(ref.split(":", 1)[1], json.loads(value)) for ref, value in rows], source


def region_of(kind, reference):
    """The municipality whose packet holds the object, from the spatial index only."""
    with cadastre.connect() as db:
        rows = db.execute(
            "SELECT DISTINCT region FROM features WHERE kind=? AND reference=? LIMIT 2",
            ("parcels" if kind == "parcel" else "buildings", reference),
        ).fetchall()
    if len(rows) != 1:
        raise HTTPException(404, "Kadastra objekta pašvaldība nav viennozīmīgi noteikta.")
    return rows[0][0]
