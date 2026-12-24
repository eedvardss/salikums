"""Lossless category coverage for forest overview; original detail remains intact."""

import asyncio
import gzip
import hashlib
import json
from collections import OrderedDict

import mapbox_vector_tile
from fastapi import HTTPException
from shapely import make_valid, union_all
from shapely.geometry import MultiPolygon, shape

from .. import tiles as maps_tiles
from .store import VectorStore, tile_bounds

VERSION = "forest-category-coverage-2"
OVERVIEW_MAXZOOM = 9


def polygons(geometry):
    if geometry.is_empty:
        return []
    if geometry.geom_type == "Polygon":
        return [geometry]
    return [p for g in getattr(geometry, "geoms", ()) for p in polygons(g)]


def dissolve_tile(payload):
    """Union category coverage without removing components, holes or vertices.

    Different fill-color runs remain in their original painter order. All current
    inventory categories use one fill color, but future styles cannot reorder
    overlapping differently colored geometry through this optimization.
    """
    layer = mapbox_vector_tile.decode(gzip.decompress(payload))["forestStands"]
    groups = OrderedDict()
    previous = object()
    run = -1
    for feature in layer["features"]:
        props = feature["properties"]
        color = props.get("color")
        if color != previous:
            run += 1
            previous = color
        grouped = {
            k: props[k] for k in ("category", "category_code", "color", "kind") if k in props
        }
        code = props.get("category_code", props.get("category", "unknown"))
        grouped.update(
            overview=True,
            grouped=True,
            representation="category-coverage",
            source_id=f"overview:{code}:{run}",
        )
        geometry = shape(feature["geometry"])
        if not geometry.is_valid:
            geometry = make_valid(geometry)
        groups.setdefault((run, json.dumps(grouped, sort_keys=True)), []).extend(polygons(geometry))
    features = []
    for index, ((_, properties), geometries) in enumerate(groups.items()):
        geometry = MultiPolygon(polygons(union_all(geometries)))
        if not geometry.is_empty:
            features.append(
                {"id": index, "geometry": geometry, "properties": json.loads(properties)}
            )
    raw = mapbox_vector_tile.encode(
        [{"name": "forestStands", "features": features}],
        default_options={"extents": layer["extent"]},
    )
    return gzip.compress(raw, compresslevel=3, mtime=0)


def country_tiles(bounds):
    return maps_tiles.country_tiles(bounds, 4, OVERVIEW_MAXZOOM)


class ForestOverview(VectorStore):
    def __init__(self, native):
        super().__init__(
            native.path,
            ("forestStands",),
            "/api/v1/map/context-vector/forest-overview",
            maxzoom=native.maxzoom,
        )
        self.native = native

    def generation(self, snapshot):
        return hashlib.sha256(f"{self.native.generation(snapshot)}:{VERSION}".encode()).hexdigest()[
            :16
        ]

    def _prepared(self, generation, bounds):
        """The ready marker lists every country file with its exact size."""
        ready = json.loads(self.path.with_suffix(".forest-overview.ready.json").read_text())
        if not (
            ready.get("complete") is True
            and ready.get("generation") == generation
            and ready.get("minzoom") == 4
            and ready.get("maxzoom") == OVERVIEW_MAXZOOM
            and ready.get("files")
        ):
            return False
        files = ready["files"]
        if len(files) != len(expected := set(country_tiles(bounds))):
            return False
        if {(f["z"], f["x"], f["y"]) for f in files} != expected:
            return False
        return all(
            self.tile_file(generation, f["z"], f["x"], f["y"]).stat().st_size == f["bytes"]
            for f in files
        )

    def manifest(self):
        result = super().manifest()
        try:
            prepared = self._prepared(result.get("generation"), result.get("bounds"))
        except (OSError, ValueError, KeyError, TypeError):
            prepared = False
        result["available"] = bool(result.get("complete") and prepared)
        result["overviewPrepared"] = prepared
        result["layers"] = [
            {
                **layer,
                "available": result["available"],
                "representation": "category-coverage",
                "overviewMaxzoom": OVERVIEW_MAXZOOM,
                "exactGeometryMinzoom": OVERVIEW_MAXZOOM + 1,
            }
            for layer in result.get("layers", [])
        ]
        return result

    def encode(self, db, z, x, y):
        if z > OVERVIEW_MAXZOOM:
            return self.native.encode(db, z, x, y)
        metadata = dict(db.execute("SELECT key,value FROM metadata"))
        return dissolve_tile(
            self.native.tile(self.native.generation(metadata["generation"]), z, x, y)
        )

    def native_generation(self, generation):
        with self.connect() as db:
            db.execute("BEGIN")
            metadata = dict(db.execute("SELECT key,value FROM metadata"))
            if (
                metadata.get("complete") != "true"
                or self.generation(metadata.get("generation", "")) != generation
            ):
                raise HTTPException(404, "Datu versija ir mainījusies.")
            return self.native.generation(metadata["generation"])

    def tile(self, generation, z, x, y):
        tile_bounds(z, x, y, self.maxzoom)
        if z > OVERVIEW_MAXZOOM:
            return self.native.tile(self.native_generation(generation), z, x, y)
        return super().tile(generation, z, x, y)

    async def tile_response(self, generation, z, x, y):
        tile_bounds(z, x, y, self.maxzoom)
        if z > OVERVIEW_MAXZOOM:
            native_generation = await asyncio.to_thread(self.native_generation, generation)
            return await self.native.tile_response(native_generation, z, x, y)
        return await super().tile_response(generation, z, x, y)
