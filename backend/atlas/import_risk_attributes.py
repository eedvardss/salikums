"""Names and categories of the specially protected nature territories (OZOLS layer 4).

PYTHONPATH=backend backend/.venv/bin/python -m atlas.import_risk_attributes
The geometry snapshot (``map_vector_nature``) keeps only OBJECTID. The risk card
needs the public name, category and Natura 2000 site code, so this stores those
attributes (no geometry, ~900 rows) beside it. Existing snapshots are untouched.
"""

import json
from datetime import UTC, datetime
from pathlib import Path

from .import_nature_vectors import BASE, LAYERS, fetch
from .map_cache import write_atomic

PATH = Path(__file__).resolve().parents[2] / ".runtime/map-risk/protected-areas-v1.json"
SOURCE_URL = f"{BASE}/{LAYERS['protectedAreas']}"


def build(path=PATH):
    layer = LAYERS["protectedAreas"]
    ids = fetch(layer, {"f": "json", "where": "1=1", "returnIdsOnly": "true"})["objectIds"]
    rows = {}
    for start in range(0, len(ids), 200):
        chunk = ids[start : start + 200]
        data = fetch(
            layer,
            {
                "f": "json",
                "where": "1=1",
                "objectIds": ",".join(map(str, chunk)),
                "outFields": "OBJECTID,NAME,CATEGORY,SITE_CODE",
                "returnGeometry": "false",
            },
        )
        for feature in data["features"]:
            a = feature["attributes"]
            rows[str(a["OBJECTID"])] = [
                a.get("NAME"),
                a.get("CATEGORY"),
                a.get("SITE_CODE"),
            ]
    if len(rows) != len(ids):
        raise ValueError("Incomplete protected-area attributes")
    snapshot = {
        "source": SOURCE_URL,
        "publisher": "Dabas aizsardzības pārvalde (OZOLS)",
        "termsUrl": "https://ozols.gov.lv/pub",
        "fetchedAt": datetime.now(UTC).isoformat(),
        "areas": rows,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(path, json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")))
    return {"count": len(rows)}


if __name__ == "__main__":
    print(json.dumps(build()))
