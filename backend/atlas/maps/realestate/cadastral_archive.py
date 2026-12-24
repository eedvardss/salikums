"""Single municipal members read out of the national VZD ZIP archives.

HTTP Range + ETag pinning avoids the national downloads: only the ZIP directory and
one member are transferred, within fixed budgets.
"""

import io
import re
import struct
import time
import zipfile
from urllib.request import Request

from ...core.crawler import USER_AGENT
from ..cache import no_redirect_opener

BASE = "https://data.gov.lv/dati/dataset/be841486-4af9-4d38-aa14-6502a2ddb517/resource/"
RESOURCES = {
    "parcel": ("1618f19a-c818-4966-8183-a2e3c108597a", "Parcel"),
    "building": ("9fe29b57-07cd-4458-b22c-b0b9f2bc8915", "Building"),
    "valuation": ("35a2dbfa-e4b9-41d5-88d0-e1393115dcb1", "Valuation"),
    "encumbrance": ("ca8a415c-a894-427f-b14d-d1e44c582620", "Encumbrance"),
    "property": ("931e6299-61ba-477b-ba8d-f0fb30db9667", "Property"),
    "ownership": ("a0d801da-8eb0-4426-9087-50e8139bce39", "Ownership"),
    "premisegroup": ("5d8b1cfa-1e67-4b77-a6ac-b4e37eba0d7e", "PremiseGroup"),
    "mark": ("9417c9f2-5961-492d-8606-ca84a5b41386", "Mark"),
}
MAX_COMPRESSED = 64 * 1024 * 1024
MAX_EXPANDED = 1400 * 1024 * 1024
_HTTP = no_redirect_opener("Unexpected cadastral source redirect")


def _range(url, value, etag=None, budget=65536):
    headers = {"Range": value, "User-Agent": USER_AGENT}
    if etag:
        headers["If-Match"] = etag
    started = time.monotonic()
    with _HTTP.open(Request(url, headers=headers), timeout=12) as reply:
        if reply.status != 206:
            raise ValueError("Source does not support bounded ranges")
        match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", reply.headers.get("Content-Range", ""))
        if not match or int(match[2]) - int(match[1]) + 1 > budget:
            raise ValueError("Invalid source range")
        token = reply.headers.get("ETag", "")
        if not token or (etag and token != etag):
            raise ValueError("Source changed during read")
        chunks = []
        size = 0
        while True:
            chunk = reply.read(min(65536, budget + 1 - size))
            if not chunk:
                break
            size += len(chunk)
            if size > budget or time.monotonic() - started > 45:
                raise ValueError("Cadastral download budget exceeded")
            chunks.append(chunk)
        if size != int(match[2]) - int(match[1]) + 1:
            raise ValueError("Truncated source range")
        return b"".join(chunks), token, tuple(map(int, match.groups()))


def open_archive(resource):
    rid, stem = RESOURCES[resource]
    url = f"{BASE}{rid}/download/{stem.lower()}.zip"
    tail, etag, span = _range(url, "bytes=-65536")
    pos = tail.rfind(b"PK\x05\x06")
    if pos < 0 or pos + 22 > len(tail):
        raise ValueError("Missing ZIP directory")
    footer = struct.unpack("<4s4H2LH", tail[pos : pos + 22])
    _, disk, central_disk, on_disk, count, size, start, comment = footer
    if (
        disk
        or central_disk
        or on_disk != count
        or not 1 <= count <= 300
        or size > 100_000
        or comment
    ):
        raise ValueError("Unsupported ZIP directory")
    if start + size > span[2] - 22:
        raise ValueError("Invalid ZIP directory range")
    central, _, actual = _range(url, f"bytes={start}-{start + size - 1}", etag, 100_000)
    if actual != (start, start + size - 1, span[2]):
        raise ValueError("Wrong directory range")
    # Rebase central-directory offset only; local member offsets remain original.
    rebased = struct.pack("<4s4H2LH", *footer[:6], 0, 0)
    with zipfile.ZipFile(io.BytesIO(central + rebased)) as archive:
        infos = archive.infolist()
    return url, etag, span[2], infos


def read_member(url, etag, total, info):
    if info.compress_type != zipfile.ZIP_DEFLATED or info.flag_bits & 1:
        raise ValueError("Unsupported member encoding")
    if not 0 < info.compress_size <= MAX_COMPRESSED or not 0 < info.file_size <= MAX_EXPANDED:
        raise ValueError("Municipal packet exceeds budget")
    raw, _, span = _range(url, f"bytes={info.header_offset}-{info.header_offset + 29}", etag, 30)
    if span != (info.header_offset, info.header_offset + 29, total):
        raise ValueError("Wrong member header range")
    header = struct.unpack("<4s5H3I2H", raw)
    if header[0] != b"PK\x03\x04" or header[3] != 8:
        raise ValueError("Invalid member header")
    start = info.header_offset + 30 + header[-2] + header[-1]
    end = start + info.compress_size - 1
    if end >= total:
        raise ValueError("Invalid member extent")
    compressed, _, actual = _range(url, f"bytes={start}-{end}", etag, MAX_COMPRESSED)
    if actual != (start, end, total):
        raise ValueError("Wrong member range")
    return compressed
