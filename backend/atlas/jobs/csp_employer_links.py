"""Better employer attribution for the CSP vacancy ads: brand names, agency-posted ads and ad text.

CSP links an ad to a company by registration number (method 1) or exact registered name (method 2). This module
adds what those two cannot see, as a one-off, re-runnable backfill (no scheduler):

* method 3, **alias**: the employer string of an unlinked ad ("TSTB", "Testel2 SIA", "Testa satiksme" with other quoting)
  is resolved deterministically against registered, former, website and trade-mark names, ``employer_names``;
  the answer is kept per distinct string in ``csp_employer_aliases``;
* method 4, **text**: an ad posted by a staffing or recruitment agency names its client in the text; the client is
  found by exact matching and confirmed by a decision model. The ad then counts for the client (``via_agency`` is the
  agency). An agency ad without a confirmed client is ``intermediated``: it stays on the agency page, apart from its
  hiring counts;
* ss.lv ads that state a registration number are linked by it.

The ad text is read transiently (one request returns a page of texts, matched in memory) and is never stored in the
database; the temporary copy under ``.runtime/csp-employer-links`` is deleted after the run. Text is requested only
for agency-posted ads and for the labelled evaluation sample.
"""

import json
import re
import shutil
import sqlite3
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from psycopg import sql

from ..addresses import search_index
from ..core.paths import RUNTIME
from . import csp_vacancies as csp
from . import employer_names as names

RUNTIME_DIR = RUNTIME / "csp-employer-links"
LOCK = 621932
METHOD_ALIAS = 3
METHOD_TEXT = 4
TEXT_CHARS = 8000
MIN_CAPS_NAME = 5
TEXT_PAGE = 300
ID_PAGE = 9000
ROW_PAGE = 1000

TABLE_DEFINITIONS = {
    # One row per distinct employer string, whichever portal it came from.
    "csp_employer_aliases": """alias_key text PRIMARY KEY, example text NOT NULL, company_number text NOT NULL,
        method smallint NOT NULL, confidence real NOT NULL, evidence text NOT NULL, ads integer NOT NULL,
        resolved_at timestamptz NOT NULL""",
    # Companies treated as staffing or recruitment agencies, and why.
    "csp_agencies": """company_number text PRIMARY KEY, reason text NOT NULL, industry text,
        decided_at timestamptz NOT NULL""",
}
# Employer strings that name an agency's anonymous client or the agency itself, not an employer.
_AGENCY_LABEL = re.compile(
    r"klients$|recruit(ment|ing|ers)\b|personals\b|personal dienst|staffing|workforce|\bhr (partner|fix)\b|"
    r"^(manpower|talent\w*|work in)\b|darba speks"
)
# Offers of work abroad name no Latvian employer.
_ABROAD = re.compile(r"darbsniderland|atranka24|dutchrecruiters|\bb\.?v\.?\b$")

UNLINKED_FIELDS = (
    "coalesce(a.ad->>'employerName', a.ad->>'company', a.ad->>'uznemums') AS emp, a.ad->>'employerId' AS eid, "
    "a.ad->'details'->>'registration_number' AS ss_reg, a.ad->'details'->>'employer_status' AS ss_status, "
    "coalesce(a.ad->>'positionTitle', a.ad->>'title', a.ad->>'profesija', a.ad->'details'->>'profession') AS title"
)
# Image ads (cv.lv) carry a stub description; their text is CSP's OCR of the image in ``img_txt``.
_TEXT_FIELD = (
    "concat_ws(' ', coalesce(a.ad->>'positionContent', a.ad->>'description', a.ad->>'darba_apraksts'), "
    "a.ad->>'img_txt')"
)


def ensure_schema(conn, schema="public"):
    csp.ensure_schema(conn, schema)  # includes the added csp_vacancies columns
    for name, definition in TABLE_DEFINITIONS.items():
        conn.execute(
            sql.SQL("CREATE TABLE IF NOT EXISTS {} ({})").format(
                sql.Identifier(schema, name), sql.SQL(definition)
            )
        )


# --- Queries ---------------------------------------------------------------------

_UNLINKED = (
    "NOT EXISTS (SELECT 1 FROM hc.vacancies_breg b WHERE b.id = vru.id AND b.linking_method IN (1, 2) "
    "AND b.nmk IS NOT NULL) AND NOT (a.src = 4 AND a.ad->'details'->>'employer_status' ILIKE '%fiziska%' "
    "AND a.ad->'details'->>'employer_status' NOT ILIKE '%jur%')"
)


def unlinked_query(cursor, size=ID_PAGE):
    """Employer strings (no body, no contacts) of the ads CSP did not link by number or exact name."""
    return (
        f"SELECT vru.id, a.src, {UNLINKED_FIELDS} FROM hc.vacancies_raw_unique vru "
        f"JOIN hc.vacancies_raw_all a ON a.id = vru.raw_id WHERE vru.id > {int(cursor)} AND {_UNLINKED} "
        f"ORDER BY vru.id LIMIT {int(size)}"
    )


def text_query(ids):
    """The start of the ad text of the given CSP ids. Transient: only for agency ads and the evaluation sample."""
    listed = ", ".join(str(int(i)) for i in ids)
    return (
        f"SELECT vru.id, a.src, left({_TEXT_FIELD}, {TEXT_CHARS}) AS body FROM hc.vacancies_raw_unique vru "
        f"JOIN hc.vacancies_raw_all a ON a.id = vru.raw_id WHERE vru.id IN ({listed})"
    )


def rows_query(ids):
    """The structured fields csp_vacancies stores (never the body), for unlinked ads that are now linked."""
    listed = ", ".join(str(int(i)) for i in ids)
    return (
        "SELECT vru.id, vru.ad_id, vru.first_seen::text AS first_seen, vru.last_seen::text AS last_seen, "
        f"NULL AS link_method, NULL AS nmk, 1 AS link_count, {csp.PAGE_FIELDS} "
        "FROM hc.vacancies_raw_unique vru JOIN hc.vacancies_raw_all a ON a.id = vru.raw_id "
        "LEFT JOIN hc.vacancies_llm_res l ON l.id = vru.id AND l.llm_id = 5 "
        f"WHERE vru.id IN ({listed}) ORDER BY vru.id"
    )


def is_agency_label(value):
    """An employer string that names an agency's anonymous client or a recruitment brand."""
    return bool(_AGENCY_LABEL.search(names.fold(value).strip()))


def is_abroad(value):
    return bool(_ABROAD.search(names.fold(value)))


def pages(client, query, size):
    """Rows of a keyset-paged query: ``query(cursor)``; the cursor is the largest id of the previous page."""
    cursor = 0
    while True:
        rows = client.sql(query(cursor))
        yield from rows
        if len(rows) < size:
            return
        cursor = max(int(r["id"]) for r in rows)


def chunks(items, size):
    items = list(items)
    for start in range(0, len(items), size):
        yield items[start : start + size]


def fetch_unlinked(client):
    """All ads CSP left unlinked, with the employer fields. ~20 000 small rows."""
    return list(pages(client, lambda cursor: unlinked_query(cursor), ID_PAGE))


def cleanup():
    """Delete the temporary copies of ad text."""
    shutil.rmtree(RUNTIME_DIR, ignore_errors=True)


def save_json(name, value):
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    (RUNTIME_DIR / name).write_text(json.dumps(value, ensure_ascii=False))


def load_json(name, default=None):
    path = RUNTIME_DIR / name
    return json.loads(path.read_text()) if path.exists() else default


def now():
    return datetime.now(UTC)


# --- Client candidates in an ad text ----------------------------------------------------

STATED_WINDOW = 70  # characters after a name in which a registration number belongs to it
MIN_WEAK_NAME = (
    10  # characters of a name that has no legal form, quotes or registration number beside it
)
# Words near a company name that make it likely to be the client (folded).
_CUES = (
    "klient",
    "sadarbib",
    "darba deve",
    "uznemum",
    "pasutit",
    "darbaspeka",
    "client",
    "employer",
    "partner",
)


@dataclass(frozen=True)
class Candidate:
    number: str
    key: str
    kind: (
        str  # which register name matched, or 'number' for a registration number stated in the text
    )
    start: int
    end: int
    count: int  # mentions of the company in the text
    strong: bool  # legal form, quotes or registration number beside the name


def generic_keys(texts, index):
    """Names that are mostly written in lower case in ad texts are ordinary words, not companies."""
    seen, capitalised = Counter(), Counter()
    for body in texts:
        for mention in names.mentions(body, index):
            seen[mention.key] += 1
            capitalised[mention.key] += mention.capitalised
    return {key for key, n in seen.items() if n >= 4 and capitalised[key] / n < 0.7}


def common_tokens(texts, share=0.03):
    """Words found in at least ``share`` of the texts: a name made only of those ("Darba vieta") is no company."""
    texts = list(texts)
    seen = Counter()
    for body in texts:
        seen.update({names.fold(m.group()) for m in names.WORD_TOKEN.finditer(body)})
    return {word for word, n in seen.items() if n >= max(share * len(texts), 5)}


# A brand in capitals is about the employer when company or staff words stand close: "TESTAPP ir …",
# "ar citiem PARAUGFIRMA grāmatvežiem un IT komandu", "TESTKVIST darbinieku ēdnīcā", "klients PARAUGRAPS".
CAPS_CUE_WINDOW = 45
_CAPS_CUE = re.compile(
    r"\b(ir|is|klient\w*|uznemum\w*|company|aicina|komand\w*|darbiniek\w*|koleg\w*|gramatvez\w*|team)\b"
)
CAPS_MAX_ADS = 10  # a brand set in capitals is rare; a word in more ads is a heading or a term (MANAGER, HACCP)
_DICTIONARY = Path("/usr/share/dict/words")


def caps_blocklist(texts):
    """Words a capitalised one-word name must not be: frequent, written in lowercase somewhere, English or a place."""
    seen, lowercase = Counter(), set()
    for body in texts:
        tokens = list(names.WORD_TOKEN.finditer(body))
        seen.update({names.fold(m.group()) for m in tokens})
        # A word written in lowercase somewhere is ordinary language (mākslinieks, talants), not a brand.
        lowercase.update(names.fold(m.group()) for m in tokens if m.group().islower())
    blocked = {word for word, n in seen.items() if n > CAPS_MAX_ADS} | lowercase
    if _DICTIONARY.exists():
        blocked |= {names.fold(word) for word in _DICTIONARY.read_text(errors="ignore").split()}
    return frozenset(blocked | place_words())


def place_words():
    """Settlement and municipality names from the local VZD address index ("Jelgava", "Katlakalns")."""
    path = search_index.INDEX
    if not path.exists():
        return set()
    with sqlite3.connect(path) as db:
        labels = [row[0] for row in db.execute("SELECT label FROM entries")]
    places = set()
    for label in labels:
        for part in label.split(", ")[1:]:
            if not part.startswith("LV-"):
                places.add(names.fold(re.sub(r" (pag|nov)\.$", "", part)))
    return {word for place in places for word in place.split()}


def has_cue(body, start, end):
    window = names.fold(body[max(0, start - 90) : end + 90])
    return any(cue in window for cue in _CUES)


def candidates(
    body,
    index,
    generic,
    exclude=(),
    keep_agencies=False,
    common=frozenset(),
    caps_block=frozenset(),
):
    """Companies named in ``body`` that could be the employer, most mentioned first.

    A name counts when it stands next to a legal form, quotes or a registration number, or is one rare word in
    capitals with a company or staff word close by ("PARAUGFIRMA grāmatvežiem"); a plain name only when it is
    long enough and a word such as "klients" or "sadarbībai" is close by. The decision model then has the last word.
    """
    found = {}

    def add(number, key, kind, start, end, strong):
        if not number or number in exclude or not index.active.get(number):
            return
        if index.is_agency(number) and not keep_agencies:
            return
        old = found.get(number)
        found[number] = (
            Candidate(number, key, kind, start, end, 1, strong)
            if old is None
            else Candidate(
                number,
                old.key,
                old.kind,
                old.start,
                old.end,
                old.count + 1,
                old.strong or strong,
            )
        )

    for mention in names.mentions(body, index):
        if not mention.capitalised or mention.key in generic or set(mention.key.split()) <= common:
            continue
        raw = body[mention.start : mention.end].strip()
        caps = (
            len(raw) >= MIN_CAPS_NAME
            and raw.isupper()
            and not any(c.isspace() for c in raw)
            and names.fold(raw) not in caps_block
            # "(EBITDA)" is a term, "mesh/MANET" a technology and "LIETVEDIS/-E" a job title, not a client.
            and body[mention.start - 1 : mention.start] not in ('(', '/')
            and not body[mention.end : mention.end + 2].startswith(('/', ')'))
            and bool(_CAPS_CUE.search(names.fold(body[max(0, mention.start - CAPS_CUE_WINDOW) : mention.end + CAPS_CUE_WINDOW])))
        )  # fmt: skip
        bare = raw.strip('"“”„«» ')
        # A quoted lone word ("APPLY", "Black") is a label unless it is rare; a legal form beside it still counts.
        quoted = mention.quoted and not (
            not any(c.isspace() for c in bare) and names.fold(bare) in caps_block
        )
        strong = quoted or mention.form or caps
        if not strong and (
            len(mention.key) < MIN_WEAK_NAME or not has_cue(body, mention.start, mention.end)
        ):
            continue
        resolution = index.resolve(mention.key, strict=True)
        stated = names.stated_registration_number(
            body[mention.end : mention.end + STATED_WINDOW].split("\n")[0]
        )
        if stated and stated != resolution.number:
            continue  # the text gives another company's number beside this name
        add(
            resolution.number,
            mention.key,
            resolution.kind,
            mention.start,
            mention.end,
            strong or bool(stated),
        )
    for found_number in names.registration_numbers(body):
        add(
            found_number.number,
            found_number.number,
            "number",
            found_number.start,
            found_number.end,
            True,
        )
    return sorted(found.values(), key=lambda c: (-c.count, c.start))


def short_name(full):
    """The quoted part of a registered name, else the name without its legal form."""
    quoted = re.findall(r'["“„«]\s*([^"”“»]+?)\s*["”“»]', full or "")
    return quoted[-1] if quoted else (full or "").strip()


# --- Classifying the unlinked ads -------------------------------------------------------

MIN_ALIAS_CONFIDENCE = 0.85
SS_REGISTRATION_CONFIDENCE = 0.95


def classify(row, index):
    """What to do with one unlinked ad: ('alias'|'registration'|'agency'|'skip', company number, detail).

    ``agency`` carries the agency's company number when the employer string resolves to one, else None.
    """
    employer = (row.get("emp") or "").strip()
    if row["src"] == 4:
        return _classify_stated_number(row, index)
    if not employer:
        return "skip", None, "no_employer"
    if is_abroad(employer):
        return "skip", None, "abroad"
    return _classify_employer_name(employer, index)


def _classify_stated_number(row, index):
    """An ss.lv ad: the registration number it states, when that is an active company."""
    number = names.stated_registration_number(row.get("ss_reg"))
    if not number or number not in index.active:
        return "skip", None, "no_employer"
    return ("agency", number, None) if index.is_agency(number) else ("registration", number, None)


def _classify_employer_name(employer, index):
    """An ad's employer string resolved to a company, or recognised as an unnamed staffing agency."""
    resolution = index.resolve(employer)
    if resolution.number:
        return _classify_resolution(resolution, index)
    if is_agency_label(employer):
        return "agency", None, None
    return "skip", None, resolution.reason


def _classify_resolution(resolution, index):
    if index.is_agency(resolution.number):
        return "agency", resolution.number, resolution
    if resolution.confidence >= MIN_ALIAS_CONFIDENCE:
        return "alias", resolution.number, resolution
    return "skip", None, "weak_alias"


def alias_rows(rows, decisions):
    """One alias per distinct employer string that was resolved to a company (not agencies, not number-stated)."""
    found = {}
    for row, (action, number, detail) in zip(rows, decisions, strict=True):
        if action != "alias":
            continue
        key = names.normalise_name(row["emp"])
        entry = found.setdefault(
            key,
            {
                "alias_key": key,
                "example": row["emp"].strip()[:200],
                "company_number": number,
                "ads": 0,
            },
        )
        entry.update(
            method=METHOD_ALIAS,
            confidence=detail.confidence,
            evidence=f"{detail.kind}:{detail.reason}",
        )
        entry["ads"] += 1
    return list(found.values())


# --- Agency ads: find the client in the text ---------------------------------------------


def sole_client(found):
    """The candidate of an ad that names exactly one company, beside a legal form, quotes or a registration number.

    A text that names several companies (a list of partners, a parent group) leaves the client unknown.
    """
    return found[0] if len(found) == 1 and found[0].strong else None


def load_texts():
    texts = {}
    path = RUNTIME_DIR / "text.jsonl"
    if path.exists():
        for line in path.open():
            row = json.loads(line)
            texts[row["id"]] = row["body"]
    return texts


def ensure_texts(client, ids, texts, progress=None):
    """Fetch the texts that are missing and append them to the temporary store."""
    todo = [i for i in dict.fromkeys(ids) if i not in texts]
    if not todo:
        return texts
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    with (RUNTIME_DIR / "text.jsonl").open("a") as store:
        for batch in chunks(todo, TEXT_PAGE):
            for row in client.sql(text_query(batch)):
                texts[int(row["id"])] = row["body"] or ""
                store.write(
                    json.dumps(
                        {"id": int(row["id"]), "body": row["body"] or ""},
                        ensure_ascii=False,
                    )
                    + "\n"
                )
            for missing in batch:  # no row came back: remember, so the page is not asked for again
                texts.setdefault(missing, "")
            if progress:
                progress({"requests": client.requests, "texts": len(texts)})
    return texts


def attribute(ads, texts, index, generic, common, caps_block=frozenset()):
    """Find the client of each agency ad. ``ads``: [(csp id, agency number or None)].

    Returns ({csp id: (client number, 1.0) or None}, number of ads with one candidate); ads without a text are
    absent. The sole-candidate rule decides alone.
    """
    outcome, attributed = {}, 0
    for ad_id, agency in ads:
        body = texts.get(ad_id)
        if not body:
            continue
        found = candidates(
            body,
            index,
            generic,
            exclude={agency} if agency else (),
            common=common,
            caps_block=caps_block,
        )
        sole = sole_client(found)
        outcome[ad_id] = (sole.number, 1.0) if sole else None
        attributed += bool(sole)
    return outcome, attributed


# --- Plan: decide everything first, write afterwards ---------------------------------------------


def agency_ads_in_db(conn, index):
    """CSP-linked ads of agencies without a client yet, set-aside ones included: [(record number, agency number)]."""
    rows = conn.execute(
        "SELECT record_number, company_number FROM csp_vacancies "
        "WHERE via_agency IS NULL AND link_method IN (1, 2)"
    )
    return [(number, company) for number, company in rows if index.is_agency(company)]


# Wording that shows an ad is placed for someone else: placement licences, "our client", staff leasing.
_INTERMEDIARY = re.compile(
    r"klient|darbiekartosan|darbaiekartosan|darba iekartosan|darbaspeka nodrosin|personala atlas|sadarbibas partner|"
    r"nodarbinatibas agentur|licenc|lic\.? ?nr|recruit|staffing|partnerim|darbinieku nom|darbaspeka|darba speka"
)
DIRECT_MIN_ADS = 20  # texts needed before a register entry "agency" is doubted
DIRECT_MAX_SHARE = 0.15


def direct_hirers(existing, texts):
    """Registered as agencies, yet at most 15 % of at least 20 ads word an intermediary: they hire for themselves."""
    seen, signal = Counter(), Counter()
    for number, agency in existing:
        body = texts.get(int(number))
        if body:
            seen[agency] += 1
            signal[agency] += bool(_INTERMEDIARY.search(names.fold(body)))
    return {a for a, n in seen.items() if n >= DIRECT_MIN_ADS and signal[a] / n < DIRECT_MAX_SHARE}


def known_direct_hirers(conn):
    if not conn.execute("SELECT to_regclass('csp_agencies')").fetchone()[0]:
        return set()
    return {
        row[0]
        for row in conn.execute("SELECT company_number FROM csp_agencies WHERE reason = 'direct'")
    }


def _unlinked_ads(client):
    """The ads CSP left unlinked, from the run cache or fetched (and cached) now."""
    unlinked = load_json("unlinked.json")
    if unlinked is None:
        unlinked = fetch_unlinked(client)
        save_json("unlinked.json", unlinked)
    return unlinked


def _decision_links(unlinked, decisions):
    """(links of alias- and registration-resolved ads, skipped ads counted by reason)."""
    links, skipped = [], Counter()
    for row, (action, number, detail) in zip(unlinked, decisions, strict=True):
        if action == "alias":
            links.append(
                {
                    "id": row["id"],
                    "number": number,
                    "method": METHOD_ALIAS,
                    "confidence": detail.confidence,
                }
            )
        elif action == "registration":
            links.append(
                {
                    "id": row["id"],
                    "number": number,
                    "method": 1,
                    "confidence": SS_REGISTRATION_CONFIDENCE,
                }
            )
        elif action == "skip":
            skipped[detail] += 1
    return links, skipped


def _agency_ad_link(ad_id, agency, label, got):
    """The client found in an agency ad's text, else the known agency itself as intermediary, else None."""
    if got:
        return {'id': ad_id, 'number': got[0], 'method': METHOD_TEXT, 'confidence': got[1], 'via_agency': agency,
                'via_label': label}  # fmt: skip
    if agency:  # a known agency, no confirmed client
        return {'id': ad_id, 'number': agency, 'method': METHOD_ALIAS, 'confidence': 1.0, 'via_label': label,
                'intermediated': True}  # fmt: skip
    return None


def _fresh_agency_links(fresh, rows_by_id, outcome, index, skipped):
    """(links of unlinked agency ads, the agencies seen with their reasons)."""
    links, agencies = [], {}
    for ad_id, agency in fresh:
        label = (rows_by_id[ad_id].get("emp") or "").strip()[:120] or None
        if agency:
            agencies[agency] = index.agency_reason(agency)
        link = _agency_ad_link(ad_id, agency, label, outcome.get(ad_id))
        if link:
            links.append(link)
        else:
            skipped["agency_label_without_client"] += 1
    return links, agencies


def _stored_agency_updates(existing, outcome, index):
    """(updates of stored agency ads: the client found, else intermediated; the agencies with their reasons)."""
    updates, agencies = [], {}
    for record_number, agency in existing:
        agencies[agency] = index.agency_reason(agency)
        label = short_name(index.display.get(agency, ""))
        got = outcome.get(int(record_number))
        if got:
            updates.append(
                {'record_number': record_number, 'number': got[0], 'confidence': got[1], 'via_agency': agency,
                 'via_label': label}
            )  # fmt: skip
        else:
            updates.append(
                {
                    "record_number": record_number,
                    "intermediated": True,
                    "via_label": label,
                }
            )
    return updates, agencies


def make_plan(client, conn, index, *, progress=None):
    """Resolve the unlinked ads and the agency ads; nothing is written to the database."""
    unlinked = _unlinked_ads(client)
    index.direct = known_direct_hirers(conn)
    existing = agency_ads_in_db(conn, index)
    texts = ensure_texts(client, [int(n) for n, _ in existing], load_texts(), progress)
    direct = direct_hirers(existing, texts)
    index.direct |= direct
    existing = [(n, agency) for n, agency in existing if agency not in direct]
    decisions = [classify(row, index) for row in unlinked]
    rows_by_id = {row["id"]: row for row in unlinked}
    fresh = [
        (row["id"], d[1]) for row, d in zip(unlinked, decisions, strict=True) if d[0] == "agency"
    ]
    texts = ensure_texts(client, [i for i, _ in fresh], texts, progress)
    generic, common = generic_keys(texts.values(), index), common_tokens(texts.values())
    outcome, judged = attribute(
        [(int(n), a) for n, a in existing] + fresh,
        texts,
        index,
        generic,
        common,
        caps_block=caps_blocklist(texts.values()),
    )
    links, skipped = _decision_links(unlinked, decisions)
    fresh_links, fresh_agencies = _fresh_agency_links(fresh, rows_by_id, outcome, index, skipped)
    updates, stored_agencies = _stored_agency_updates(existing, outcome, index)
    agencies = {**fresh_agencies, **stored_agencies}
    return {
        "aliases": alias_rows(unlinked, decisions),
        "links": links + fresh_links,
        "updates": updates,
        "agencies": [
            {"company_number": n, "reason": r, "industry": index.industry.get(n)}
            for n, r in sorted({**agencies, **dict.fromkeys(direct, "direct")}.items())
        ],
        "stats": {
            "unlinked": len(unlinked),
            "judged": judged,
            "skipped": dict(skipped),
        },
    }


# --- Apply: additive writes ---------------------------------------------------------------------

_NEW_COLUMNS = ("link_confidence", "via_agency", "via_label", "intermediated")


def store_links(conn, records, fetched_at):
    """Insert ads CSP left unlinked. An ad already stored by CSP's own link is left alone."""
    columns = (*csp.VACANCY_COLUMNS, *_NEW_COLUMNS)
    names_sql = sql.SQL(",").join(map(sql.Identifier, columns))
    changes = sql.SQL(",").join(
        sql.SQL("{0}=EXCLUDED.{0}").format(sql.Identifier(c)) for c in columns[1:]
    )
    with conn.cursor() as cursor:
        cursor.executemany(
            sql.SQL(
                "INSERT INTO csp_vacancies ({n}, fetched_at) VALUES ({p}, %s) ON CONFLICT (id) DO UPDATE SET {c}, "
                "fetched_at=EXCLUDED.fetched_at WHERE csp_vacancies.link_method >= 3"
            ).format(
                n=names_sql,
                p=sql.SQL(",").join(sql.Placeholder() * len(columns)),
                c=changes,
            ),
            [(*(r.get(c) for c in columns), fetched_at) for r in records],
        )


def build_records(rows, links, as_of):
    """csp_vacancies records for the fetched rows of ``links`` (dicts with id, number, method, ...)."""
    by_id = {int(link["id"]): link for link in links}
    records, dropped = [], Counter()
    for row in rows:
        link = by_id[int(row["id"])]
        # An agency states its own number on ss.lv, which says nothing about the client it found.
        stated = row if link["method"] == 1 else {**row, "ss_reg": None}
        record, reason = csp.normalise(
            {
                **stated,
                "nmk": link["number"],
                "link_method": link["method"],
                "link_count": 1,
            },
            as_of,
        )
        if record is None:
            dropped[reason] += 1
            continue
        records.append(
            {
                **record,
                "link_confidence": round(link["confidence"], 3),
                "via_agency": link.get("via_agency"),
                "via_label": link.get("via_label"),
                "intermediated": bool(link.get("intermediated")),
            }
        )
    return records, dropped


def apply_plan(client, conn, plan, *, progress=None, schema="public"):
    """Write aliases, the agency list, the decisions about CSP-linked agency ads and the newly linked ads."""
    fetched_at = now()
    ensure_schema(conn, schema)
    as_of = {
        portal: day for portal, day in conn.execute("SELECT portal, as_of FROM csp_vacancy_portals")
    }
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
        with conn.cursor() as cursor:
            cursor.executemany(
                """INSERT INTO csp_employer_aliases (alias_key, example, company_number, method, confidence, evidence,
                ads, resolved_at) VALUES (%(alias_key)s, %(example)s, %(company_number)s, %(method)s, %(confidence)s,
                %(evidence)s, %(ads)s, now()) ON CONFLICT (alias_key) DO UPDATE SET example=EXCLUDED.example,
                company_number=EXCLUDED.company_number, method=EXCLUDED.method, confidence=EXCLUDED.confidence,
                evidence=EXCLUDED.evidence, ads=EXCLUDED.ads, resolved_at=EXCLUDED.resolved_at""",
                plan["aliases"],
            )
            cursor.executemany(
                """INSERT INTO csp_agencies (company_number, reason, industry, decided_at)
                VALUES (%(company_number)s, %(reason)s, %(industry)s, now()) ON CONFLICT (company_number)
                DO UPDATE SET reason=EXCLUDED.reason, industry=EXCLUDED.industry, decided_at=EXCLUDED.decided_at""",
                plan["agencies"],
            )
            cursor.executemany(
                """UPDATE csp_vacancies SET company_number=coalesce(%(number)s::text, company_number),
                link_method=CASE WHEN %(number)s::text IS NULL THEN link_method ELSE 4 END,
                link_confidence=%(confidence)s, via_agency=%(via_agency)s, via_label=%(via_label)s,
                intermediated=%(intermediated)s WHERE source_key=%(source)s AND record_number=%(record_number)s""",
                [
                    {
                        "number": None,
                        "confidence": None,
                        "via_agency": None,
                        "intermediated": False,
                        "source": csp.SOURCE_KEY,
                        **update,
                    }
                    for update in plan["updates"]
                ],
            )
    stored, dropped = 0, Counter()
    for batch in chunks(plan["links"], ROW_PAGE):
        rows = client.sql(rows_query([link["id"] for link in batch]))
        records, lost = build_records(rows, batch, as_of)
        dropped.update(lost)
        with conn.transaction():
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
            store_links(conn, records, fetched_at)
        stored += len(records)
        if progress:
            progress({"requests": client.requests, "stored": stored})
    return {
        "stored": stored,
        "dropped": dict(dropped),
        "updated": len(plan["updates"]),
        "aliases": len(plan["aliases"]),
    }


def record_snapshot(conn, requests, result):
    """Append the snapshot-log row and per-employer counts that follow the new attribution."""
    as_of = {
        portal: day for portal, day in conn.execute("SELECT portal, as_of FROM csp_vacancy_portals")
    }
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (csp.LOCK,))
        return csp.finish(
            conn,
            mode="attribution",
            as_of=as_of,
            requests=requests,
            pulled=result["unlinked"],
            stored=result["applied"]["stored"],
            diagnostics=result["skipped"],
            acquired_at=now(),
        )
