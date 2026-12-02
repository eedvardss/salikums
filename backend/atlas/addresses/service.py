"""Bounded VZD address search and exact UR registered-address context.

Address points describe the register's address objects, not parcel boundaries
or ownership. Search never geocodes company/address text into guessed points.
"""

import json
import re
import time
from collections import Counter, OrderedDict
from copy import deepcopy
from threading import Lock
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from fastapi import HTTPException
from sqlalchemy import text

from ..core.crawler import USER_AGENT
from ..core.db import engine
from ..core.domain import search_text
from ..core.publication import require_publication
from . import context as addresses
from . import search_index

MAX_SEARCH_RESULTS = 20
MAX_COMPANY_OFFSET = 10_000
MAX_CACHE_ENTRIES = 128
CACHE_SECONDS = 600
FAILURE_CACHE_SECONDS = 30
REGISTER_URL = "https://data.gov.lv/dati/dataset/uz"
_search_cache = OrderedDict()
_search_lock = Lock()
_FIELDS = ("KODS", "TIPS_CD", "STATUSS", "STD", "DAT_BEIG", "DAT_MOD", "DD_N", "DD_E")


def _read_search_json(url):
    parsed = urlparse(url)
    if (
        parsed.scheme != "https"
        or parsed.netloc != "data.gov.lv"
        or parsed.username
        or parsed.password
    ):
        raise addresses.AddressSourceUnavailable("Unexpected source origin")
    if parsed.path != "/dati/api/3/action/datastore_search_sql":
        return addresses.read_source_json(url)
    # Text search can scan the publisher's address index. Give that single
    # bounded action more time; exact-code and licence requests retain 4s.
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=8) as response:
        payload = response.read(512_001)
    if len(payload) > 512_000:
        raise addresses.AddressSourceUnavailable("Oversized source response")
    return json.loads(payload)


def _tokens(query):
    # Only letters/digits survive; SQL operators, quotes, wildcard characters
    # and comments cannot become part of the source query.
    return tuple(dict.fromkeys(re.findall(r"[^\W_]+", search_text(query))))


def _search_sql(tokens, limit):
    normalized = "translate(lower(\"STD\"),'āčēģīķļņšūž','acegiklnsuz')"
    conditions = ["\"STATUSS\"='EKS'", '"TIPS_CD"=108']
    number = next(
        (token for token in tokens if token.isascii() and token.isdigit()), None
    )
    # Exact house number, then suffixes/korpuss, then Rīga, so the bounded source
    # page keeps the likeliest rows; the page is re-ranked locally.
    order = []
    if number:
        order.append(
            f"CASE WHEN ({normalized}) ~ '^[^,]* {number}(,|$)' THEN 0 "
            f"WHEN ({normalized}) ~ '^[^,]* {number}[^[:digit:],]' THEN 1 ELSE 2 END"
        )
    order.append("CASE WHEN \"STD\" LIKE '%, Rīga, %' THEN 0 ELSE 1 END")
    for token in tokens:
        if token.isascii() and token.isdigit():
            # 105 can match 105A, but must not match the postcode LV-1050.
            conditions.append(
                f"({normalized}) ~ '(^|[^[:digit:]]){token}([^[:digit:]]|$)'"
            )
        else:
            conditions.append(f"({normalized}) LIKE '%{token}%'")
    columns = ",".join(f'"{name}"' for name in _FIELDS)
    return (
        f'SELECT {columns} FROM "{addresses.BUILDING_RESOURCE}" WHERE '
        + " AND ".join(conditions)
        + f' ORDER BY {",".join(order)},"STD","KODS" LIMIT {limit + 1}'
    )


def _matches(label, tokens):
    normalized = search_text(label)
    return all(
        (re.search(rf"(?<![0-9]){token}(?![0-9])", normalized) is not None)
        if token.isascii() and token.isdigit()
        else token in normalized
        for token in tokens
    )


def _search_uncached(tokens, limit, reader, *, use_source_cache):
    result = {
        "status": "available",
        "items": [],
        "limit": limit,
        "has_more": False,
        "total": None,
        "source": addresses.source_reference(addresses.utc_now_iso()),
        "notes": [],
    }
    try:
        addresses.verify_source(reader, use_cache=use_source_cache)
        source = addresses.source_action(
            "datastore_search_sql", {"sql": _search_sql(tokens, limit)}, reader
        )
        rows = source.get("records")
        if (
            not isinstance(rows, list)
            or len(rows) > limit + 1
            or any(
                not isinstance(row, dict) or not set(_FIELDS) <= row.keys()
                for row in rows
            )
        ):
            raise addresses.AddressSourceUnavailable("Changed address search schema")
        codes = Counter(addresses.parse_address_code(row["KODS"]) for row in rows)
        skipped = 0
        items = []
        for row in rows:
            code = addresses.parse_address_code(row["KODS"])
            if (
                code is None
                or codes[code] != 1
                or str(row["TIPS_CD"]) != "108"
                or row["STATUSS"] != "EKS"
                or row["DAT_BEIG"] not in (None, "")
                or not isinstance(row["STD"], str)
                or not row["STD"].strip()
                or not _matches(row["STD"], tokens)
            ):
                skipped += 1
                continue
            items.append(
                {
                    **addresses.public_address(row),
                    "map_point": addresses.address_point(row, "address"),
                }
            )
        items.sort(
            key=lambda item: search_index.rank(
                item["label"], tokens, search_index.fallback_prior(item["label"])
            )
        )
        result.update(items=items[:limit], has_more=len(rows) > limit)
        if skipped:
            result["notes"].append(
                "Neapstiprināti vai dublēti avota ieraksti nav parādīti."
            )
        result["notes"].append(
            "Meklēšana rāda ēku un zemes vienību adreses; kopējais rezultātu skaits nav aprēķināts."
        )
        return result
    except (
        addresses.AddressSourceUnavailable,
        OSError,
        ValueError,
        TypeError,
        TimeoutError,
    ):
        result.update(status="unavailable", items=[], has_more=False)
        result["notes"] = ["VZD adrešu meklēšana šobrīd nav pieejama."]
        return result


def _search_local(tokens, limit):
    """Ranked search in the local VZD snapshot index; None when it is not built."""
    try:
        rows, has_more, info = search_index.search(
            tokens, limit, _matches, search_index.INDEX
        )
    except search_index.IndexUnavailable:
        return None
    return {
        "status": "available",
        "limit": limit,
        "has_more": has_more,
        "total": None,
        "items": [
            {
                **addresses.public_address(row),
                "map_point": addresses.address_point(row, "address"),
            }
            for row in rows
        ],
        "source": addresses.source_reference(info.get("snapshot_imported_at")),
        "notes": [
            (
                "Meklēšana rāda ēku un zemes vienību adreses no VZD adrešu reģistra kopijas; "
                "kopējais rezultātu skaits nav aprēķināts."
            )
        ],
    }


def search_addresses(query="", limit=20, *, read_json=None):
    require_publication()
    if (
        not isinstance(query, str)
        or len(query) > 120
        or isinstance(limit, bool)
        or not isinstance(limit, int)
        or not 1 <= limit <= MAX_SEARCH_RESULTS
    ):
        raise HTTPException(422, "Nederīgs adreses meklējums.")
    tokens = _tokens(query.strip())
    if len(tokens) > 8:
        raise HTTPException(422, "Adreses meklējumā ir pārāk daudz vārdu.")
    if len("".join(tokens)) < 3:
        return {
            "status": "available",
            "items": [],
            "limit": limit,
            "has_more": False,
            "total": None,
            "source": addresses.source_reference(),
            "notes": ["Ievadi vismaz 3 rakstzīmes."],
        }
    if read_json is not None:
        return _search_uncached(tokens, limit, read_json, use_source_cache=False)
    key = (tokens, limit)
    now = time.monotonic()
    with _search_lock:
        cached = _search_cache.get(key)
        if cached and cached[0] > now:
            _search_cache.move_to_end(key)
            return deepcopy(cached[1])
        if cached:
            del _search_cache[key]
    result = _search_local(tokens, limit) or _search_uncached(
        tokens, limit, _read_search_json, use_source_cache=True
    )
    ttl = FAILURE_CACHE_SECONDS if result["status"] == "unavailable" else CACHE_SECONDS
    with _search_lock:
        _search_cache[key] = (time.monotonic() + ttl, deepcopy(result))
        _search_cache.move_to_end(key)
        while len(_search_cache) > MAX_CACHE_ENTRIES:
            _search_cache.popitem(last=False)
    return result


def get_address(address_code, limit=20, offset=0):
    require_publication()
    code = addresses.parse_address_code(address_code)
    if code is None:
        raise HTTPException(422, "Nederīgs Valsts adrešu reģistra kods.")
    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or not 1 <= limit <= 50
        or isinstance(offset, bool)
        or not isinstance(offset, int)
        or not 0 <= offset <= MAX_COMPANY_OFFSET
    ):
        raise HTTPException(422, "Nederīga lapošanas izvēle.")
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout='4s'"))
        params = {"code": code, "limit": limit, "offset": offset}
        total = conn.execute(
            text("SELECT count(*) FROM companies WHERE data->>'addressid'=:code"),
            params,
        ).scalar_one()
        rows = conn.execute(
            text("""SELECT registration_number,
            coalesce(nullif(data->>'name_in_quotes',''), name) AS name, status, address
            FROM companies WHERE data->>'addressid'=:code
            ORDER BY status='active' DESC, name, registration_number LIMIT :limit OFFSET :offset"""),
            params,
        ).mappings()
        companies = [dict(row) for row in rows]
        observed = conn.execute(
            text("SELECT observed_at FROM snapshots WHERE id=1")
        ).scalar_one_or_none()
    # Release the DB transaction before any external source lookup. This also
    # retains exact registered companies when the official point is unavailable.
    resolution = addresses.cached_address(code)
    next_offset = offset + len(companies)
    remaining = bool(companies) and next_offset < total
    has_more = remaining and next_offset <= MAX_COMPANY_OFFSET
    limited = remaining and not has_more
    notes = [
        *resolution["notes"],
        "Uzņēmumi atlasīti pēc precīzi vienāda UR adreses koda.",
        "Juridiskā adrese norāda reģistrācijas vietu, nevis īpašumtiesības vai darbības vietu.",
    ]
    if limited:
        notes.append(
            "Šajā skatā sasniegta adresē reģistrēto uzņēmumu lapošanas robeža."
        )
    return {
        **resolution,
        "registered_companies": {
            "items": companies,
            "total": total,
            "limit": limit,
            "offset": offset,
            "has_more": has_more,
            "next_offset": next_offset if has_more else None,
            "limited": limited,
        },
        "registration_source": {
            "publisher": "Uzņēmumu reģistrs",
            "url": REGISTER_URL,
            "snapshot_at": observed.isoformat() if observed else None,
        },
        "notes": notes,
    }
