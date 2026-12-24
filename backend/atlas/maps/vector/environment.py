"""Native vectors from the existing, source-validated environmental snapshots.

Imports run explicitly, never on the navigation/request path. The 2024 pollution
period and Riga-only building coverage remain attached to the local snapshot.
"""

from collections import defaultdict
from datetime import UTC, datetime

from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

from ...core.paths import RUNTIME
from ..context import environment as source
from .snapshot import publish_snapshot
from .store import VectorStore, prepared_router

KINDS = ("pollutionHistorical", "degradedBuildings")
PATH = RUNTIME / "map-vectors/environment.sqlite"
store = VectorStore(PATH, KINDS, "/api/v1/map/environment/vector")
router = prepared_router("/api/v1/map/environment/vector", store)


def import_snapshots(path=PATH):
    metadata, features = {}, []
    for kind in KINDS:
        snapshot = source.read_snapshot(kind)
        if snapshot is None:
            raise ValueError(f"Missing validated source snapshot: {kind}")
        records = snapshot[1]
        grouped = defaultdict(list)
        for record in records:
            grouped[record.id].append(record)
        metadata[kind] = {
            "complete": True,
            "geometryType": "point" if kind == "pollutionHistorical" else "polygon",
            "sourceUrl": source.SOURCES[kind],
            "fetchedAt": datetime.fromtimestamp(source.snapshot_fetched_at(kind), UTC).isoformat(),
            "sourcePeriod": "2024-10" if kind == "pollutionHistorical" else None,
            "coverage": "Latvia" if kind == "pollutionHistorical" else "Riga",
            "attribution": (
                "LVĢMC / VVD · 2024-10 · CC0"
                if kind == "pollutionHistorical"
                else "Rīgas pašvaldība / GEO RĪGA · CC BY 4.0"
            ),
            "sourceRecordCount": len(records),
        }
        for source_id, parts in grouped.items():
            if kind == "pollutionHistorical":
                geometry = unary_union([Point(record.coordinates[0]) for record in parts])
                color = "#b42318" if parts[0].category == "Piesārņota vieta" else "#bc7416"
            else:
                geometry = unary_union(
                    [Polygon(record.coordinates, record.holes) for record in parts]
                )
                color = "#ac2323"
            features.append(
                {
                    "kind": kind,
                    "source_id": source_id,
                    "geometry": geometry,
                    "properties": {"category": parts[0].category, "color": color},
                }
            )
    return publish_snapshot(path, metadata, features)


if __name__ == "__main__":
    import json

    print(json.dumps(import_snapshots()))
