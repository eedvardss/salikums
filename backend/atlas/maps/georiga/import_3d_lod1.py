"""LOD1 city model -> a vector layer of building footprints with their published heights."""

import math
import time

import numpy as np
from shapely.ops import transform

from ..vector.snapshot import publish_snapshot
from . import models_3d as g
from .import_3d_report import human, log, now, save_report


class CityModel:
    """Streams the model's footprints while counting them and the map blocks they cover."""

    def __init__(self, path, layer_metadata):
        self.path = path
        self.layer_metadata = layer_metadata
        self.stats = {"buildings": 0, "skipped": 0, "height_mismatch": 0}
        self.blocks = set()

    def features(self):
        with g.open_citygml(self.path) as stream:
            for item in g.iter_city_objects(stream):
                feature = self._feature(item)
                if feature:
                    yield feature
        # Layer metadata is written after the last feature: coverage is known now.
        self.layer_metadata["coverage"] = g.coverage_runs(self.blocks, g.BLOCK)

    def _feature(self, item):
        """One building's vector feature, or None (counted) without a footprint or height."""
        height, base = item.attributes.get("BLDGHEIGHT"), item.attributes.get("BASEELEV")
        footprint = _lod1_footprint(item.triangles)
        if footprint is None or not isinstance(height, (int, float)) or height <= 0:
            self.stats["skipped"] += 1
            return None
        measured = item.triangles[..., 2].max() - item.triangles[..., 2].min()
        if abs(measured - height) > 1.0:
            self.stats["height_mismatch"] += 1
        self.stats["buildings"] += 1
        centre = footprint.centroid
        self.blocks.add((math.floor(centre.x / g.BLOCK), math.floor(centre.y / g.BLOCK)))
        objectid = item.attributes.get("OBJECTID")
        return {
            "kind": "georigaLod1",
            "source_id": str(objectid if objectid is not None else self.stats["buildings"]),
            "geometry": transform(g.TO_MERCATOR.transform, footprint),
            "properties": {
                "height": round(float(height), 1),
                "base": round(float(base), 1) if isinstance(base, (int, float)) else None,
                "objectid": objectid if isinstance(objectid, int) else None,
                "area": round(footprint.area),
            },
        }


def import_lod1(dry_run=False):
    package = g.ckan_resources("lod1")
    if len(package["resources"]) != 1:
        raise ValueError("Expected one city-wide LOD1 CityGML resource")
    resource = package["resources"][0]
    if dry_run:
        log(
            dataset="lod1",
            source=human(resource["size"] or 0),
            unpacked="≈2.4 GB CityGML (streamed from the zip, never extracted)",
            estimated_output="≈60 MB vector store",
        )
        return None
    started = time.monotonic()
    path, sha = g.download(resource, g.SOURCES / "lod1")
    layer_metadata = {
        "complete": True,
        "geometryType": "polygon",
        "sourceUrl": g.PAGES["lod1"],
        "attribution": g.ATTRIBUTION,
        "sourceModified": resource["modified"],
        "sourceSha256": sha,
        "sourceSize": resource["size"],
        "fetchedAt": now(),
    }
    model = CityModel(path, layer_metadata)
    result = publish_snapshot(g.LOD1_PATH, {"georigaLod1": layer_metadata}, model.features())
    report = {
        "dataset": "lod1",
        **result,
        **model.stats,
        "source": {**resource, "sha256": sha},
        "output_bytes": g.LOD1_PATH.stat().st_size,
        "seconds": round(time.monotonic() - started),
        "created": now(),
    }
    save_report(report)
    return report


def _lod1_footprint(triangles):
    """Ground plate of a block model: the union of its downward faces."""
    normal = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    length = np.linalg.norm(normal, axis=1)
    usable = length > 1e-6
    down = usable & (normal[:, 2] < -g.UP * length)
    chosen = (
        triangles[down]
        if down.any()
        else triangles[usable & (np.abs(normal[:, 2]) >= g.UP * length)]
    )
    return g.triangle_footprint(chosen) if len(chosen) else None
