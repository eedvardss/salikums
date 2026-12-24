"""Explicit EIS document lineage within one verified procurement/lot/party context.

EIS document IDs alone are not unique awards. A document can repeat across lots,
suppliers, source years and buyer/supplier roles. Never join on a title or sum
document amounts into payments. Every retained source occurrence stays traceable.
"""

import argparse
import hashlib
import json
import re
from collections import defaultdict

import psycopg
from fastapi import HTTPException
from sqlalchemy import text

from ..core.db import engine, psycopg_url
from ..core.publication import require_publication
from . import documents

MAX_OCCURRENCES = 5_000
REFERENCE = re.compile(r"([0-9]{11}):([A-Za-z0-9_-]+:[0-9]+)")
_SELECT = f"SELECT r.source_id, r.data, {documents.PARTY_COLUMNS} {documents.FROM}"
_PROCUREMENT_ID = documents.source_field("Iepirkuma_ID")
_LOT = f"coalesce({documents.source_field('Iepirkuma_dalas_nr')}, '')"
# Created by every snapshot import (atlas.companies.import_ur.INDEXES); serves the lineage lookup.
PROCUREMENT_CONTEXT_INDEX = (
    "source_records_eis_procurement_context",
    "source_records",
    f"(({documents.source_field('Iepirkuma_ID', alias=None)})) WHERE table_name='eis_contracts'",
)
_EXCLUDED_STATE_KEYS = frozenset(
    {"id", "history_reference", "role", "company", "source_id", "source_file"}
)
COVERAGE_NOTE = (
    "Istorija savieno tikai avotā norādītus dokumentu ID un saistītā līguma ID "
    "viena iepirkuma, daļas un UR kopijā pārbaudītu darījuma pušu ietvaros. "
    "Vienādi nosaukumi neveido saiti. Vienāda dokumenta lomu kopijas tiek "
    "apvienotas skatā, saglabājot visus avota ierakstus. Atšķirīgi publicētie "
    "stāvokļi paliek atsevišķi; dokumenta summa nav saņemtais maksājums. "
    "Šī vietējā EIS kopija var neietvert visus grozījumus vai aktuālo izpildi."
)


TRUNCATED_WARNING = (
    "Avota konteksts pārsniedz 5 000 ierakstus; pilnu dokumentu saiti nevar apstiprināt."
)
NO_CONTEXT_WARNING = "Nav visu pārbaudīto pušu vai dokumenta identifikatoru; parādīts tikai izvēlētais avota ieraksts."
CONFLICT_WARNING = (
    "Dokumentam ir pretrunīgi saistītie ID; saite nav droši nosakāma "
    "un parādīts tikai izvēlētais ieraksts."
)
STATES_WARNING = (
    "Vienam dokumenta ID ir vairāki publicēti stāvokļi; "
    "tie saglabāti atsevišķi bez pieņēmuma par gala summu."
)


def _same_context(item, anchor):
    """Same procurement, lot, buyer and supplier as the anchor occurrence."""
    return (
        item["procurement_id"] == anchor["procurement_id"]
        and (item["lot_number"] or "") == (anchor["lot_number"] or "")
        and item["buyer"] == anchor["buyer"]
        and item["supplier"] == anchor["supplier"]
    )


def _document_graph(rows):
    """Undirected document -> related-document links, plus documents with conflicting parents."""
    by_document = defaultdict(list)
    for item in rows:
        if item["document_id"]:
            by_document[item["document_id"]].append(item)
    graph = defaultdict(set)
    conflicting = set()
    for document, copies in by_document.items():
        parents = {item["related_document_id"] for item in copies if item["related_document_id"]}
        if len(parents) > 1:
            conflicting.add(document)
            continue
        if parents:
            parent = next(iter(parents))
            if parent != document and parent in by_document:
                graph[document].add(parent)
                graph[parent].add(document)
    return graph, conflicting


def _connected(start, graph):
    """Documents reachable from ``start`` through the graph (including ``start``)."""
    connected = {start}
    pending = [start]
    while pending:
        document = pending.pop()
        for neighbour in graph[document]:
            if neighbour not in connected:
                connected.add(neighbour)
                pending.append(neighbour)
    return connected


def _lineage_rows(anchor, rows, warnings):
    """Occurrences linked to the anchor's document; only the anchor when the links conflict."""
    graph, conflicting = _document_graph(rows)
    connected = _connected(anchor["document_id"], graph)
    if connected & conflicting:
        warnings.append(CONFLICT_WARNING)
        return [anchor]
    return [item for item in rows if item["document_id"] in connected]


def _occurrence(item):
    return {
        "id": item["id"],
        "role": item["role"],
        "company": item["company"],
        "source_id": item["source_id"],
        "source_file": item["source_file"],
        "source_url": item["source_url"],
    }


def _state_events(rows):
    """Distinct published document states (role copies collapsed), in date order."""
    states = {}
    for item in rows:
        # Do not collapse an amount/date/identifier difference. A source role
        # copy can collapse only if every published document field is equal.
        state = {key: value for key, value in item.items() if key not in _EXCLUDED_STATE_KEYS}
        fingerprint = json.dumps(state, ensure_ascii=False, sort_keys=True)
        if fingerprint not in states:
            states[fingerprint] = {
                **state,
                "id": hashlib.sha256(fingerprint.encode()).hexdigest()[:24],
                "source_occurrences": [],
            }
        states[fingerprint]["source_occurrences"].append(_occurrence(item))
    return sorted(
        states.values(),
        key=lambda item: (
            item["published_on"] or item["signed_on"] or "9999-12-31",
            item["document_id"] or "",
            item["id"],
        ),
    )


def _has_repeated_document(events):
    state_counts = defaultdict(int)
    for event in events:
        state_counts[event["document_id"]] += 1
    return any(count > 1 for count in state_counts.values())


def build_history(anchor, candidates, *, truncated=False):
    """Pure lineage/projection step, also used by regression tests."""
    anchor_id = anchor["id"]
    by_occurrence = {item["id"]: item for item in candidates if _same_context(item, anchor)}
    by_occurrence[anchor_id] = anchor
    rows = list(by_occurrence.values())
    has_context = bool(
        anchor["procurement_id"]
        and anchor["document_id"]
        and anchor["buyer"]
        and anchor["supplier"]
    )
    warnings = []
    if truncated:
        warnings.append(TRUNCATED_WARNING)
    if not has_context:
        warnings.append(NO_CONTEXT_WARNING)
    rows = _lineage_rows(anchor, rows, warnings) if has_context and not truncated else [anchor]
    events = _state_events(rows)
    if _has_repeated_document(events):
        warnings.append(STATES_WARNING)
    return {
        "reference": anchor_id,
        "anchor": anchor,
        "events": events,
        "source_occurrence_count": len(rows),
        "document_count": len({item["document_id"] for item in rows if item["document_id"]}),
        "state_count": len(events),
        "truncated": truncated,
        "warnings": warnings,
        "coverage_note": COVERAGE_NOTE,
    }


def history(reference):
    require_publication()
    match = REFERENCE.fullmatch(reference or "")
    if not match or len(reference) > 200:
        raise ValueError("Invalid procurement occurrence reference")
    params = {"company": match.group(1), "source_id": match.group(2)}
    where = f" WHERE r.table_name='eis_contracts' AND {documents.ASSOCIATION}"
    with engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout='8s'"))
        anchor_query = _SELECT + where + " AND r.company_number=:company AND r.source_id=:source_id"
        row = conn.execute(text(anchor_query), params).mappings().one_or_none()
        if row is None:
            raise HTTPException(404, "Iepirkuma avota ieraksts nav atrasts.")
        anchor = documents.present(row)
        candidates = [anchor]
        truncated = False
        if (
            anchor["buyer"]
            and anchor["supplier"]
            and anchor["procurement_id"]
            and anchor["document_id"]
        ):
            params.update(
                procurement_id=anchor["procurement_id"],
                lot=anchor["lot_number"] or "",
                buyer=anchor["buyer"]["registration_number"],
                supplier=anchor["supplier"]["registration_number"],
                limit=MAX_OCCURRENCES + 1,
            )
            context_query = f"""{_SELECT} {where}
                AND {_PROCUREMENT_ID}=:procurement_id AND {_LOT}=:lot
                AND buyer.registration_number=:buyer AND supplier.registration_number=:supplier
                ORDER BY r.source_id,r.company_number LIMIT :limit"""
            rows = conn.execute(text(context_query), params).mappings().all()
            truncated = len(rows) > MAX_OCCURRENCES
            candidates = [documents.present(item) for item in rows[:MAX_OCCURRENCES]]
        result = build_history(anchor, candidates, truncated=truncated)
        observed_at = conn.execute(
            text("SELECT observed_at FROM snapshots WHERE id=1")
        ).scalar_one_or_none()
    return {
        **result,
        "snapshot_at": observed_at.isoformat() if observed_at else None,
        "source_url": documents.SOURCE_URL,
    }


def prepare_index():
    """Add the lineage index to an import made before the importer created it."""
    name, table, definition = PROCUREMENT_CONTEXT_INDEX
    with psycopg.connect(psycopg_url()) as conn:
        conn.execute(f"CREATE INDEX IF NOT EXISTS {name} ON {table} {definition}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepare-index", action="store_true", required=True)
    parser.parse_args()
    prepare_index()
