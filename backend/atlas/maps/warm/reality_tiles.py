"""Pre-bake GEO RĪGA 3D tiles so first paint never waits on conversion.

    PYTHONPATH=backend backend/.venv/bin/python -m atlas.maps.warm.reality_tiles --max-level 7

Works level by level across every scene (coarse detail everywhere first, then
finer), nearest the old town first. Existing prepared files are skipped, so it
can be interrupted and resumed. Upstream concurrency is bounded by map_reality.
"""

import argparse
import math
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from ..georiga import reality as r

OLD_TOWN = (24.105, 56.9475)


def distance(scene):
    b = scene["bounds"]
    return math.hypot((b[0] + b[2]) / 2 - OLD_TOWN[0], (b[1] + b[3]) / 2 - OLD_TOWN[1])


def entry_levels(max_level):
    """Levels whose node JSON a client requests: root, then every SUBTREE_DEPTH+1."""
    return {0, *range(r.ROOT_DEPTH + 1, max_level + 2, r.SUBTREE_DEPTH + 1)}


def bake(scene, node_id, kind):
    name = f"lod-{node_id}.b3dm" if kind == "lod" else f"{node_id}.{kind}"
    key = r.cache_key(scene["id"], r.revision(scene), name)
    make = {
        "json": lambda: r.tileset(scene, node_id),
        "b3dm": lambda: r.prepare_or_empty(scene, node_id),
        "lod": lambda: r.prepare_or_empty(scene, node_id, True),
    }[kind]
    r.cached(key, make)


def _parser():
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-level", type=int, default=7)
    parser.add_argument("--min-level", type=int, default=0)
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--scene", action="append", help="limit to scene ids")
    parser.add_argument("--nearest", type=int, help="only the N scenes nearest the old town")
    return parser


def _selected_scenes(args):
    """Scenes to bake, nearest the old town first."""
    scenes = sorted(
        (s for s in r.SCENES.values() if not args.scene or s["id"] in args.scene), key=distance
    )
    if args.nearest:
        scenes = scenes[: args.nearest]
    return scenes


def _node(scene, node_id):
    return scene, node_id, r.source_json(scene["id"], f"nodes/{node_id}")


def _walk_level(pool, scenes, frontier):
    """Node metadata for the whole level (cheap, parallel); return nodes, next frontier, failures."""
    walk = [pool.submit(_node, s, n) for s in scenes for n in frontier[s["id"]]]
    next_frontier = {s["id"]: [] for s in scenes}
    nodes = []
    failed = 0
    for future in as_completed(walk):
        try:
            scene, node_id, node = future.result()
        except Exception as exc:  # noqa: BLE001 - one failing item must not stop the run
            failed += 1
            print(f"metadata failed: {exc}", file=sys.stderr, flush=True)
            continue
        nodes.append((scene, node_id, node))
        next_frontier[scene["id"]] += [c["id"] for c in node["children"]]
    return nodes, next_frontier, failed


def _submit_bakes(pool, nodes, entry_level):
    """Submit every file a level's nodes need; map each future to its (scene id, node id)."""
    jobs = {}
    for scene, node_id, node in sorted(nodes, key=lambda item: distance(item[0])):
        if node.get("geometryData"):
            jobs[pool.submit(bake, scene, node_id, "b3dm")] = (scene["id"], node_id)
        if node_id == "root" and r.overview_sources(scene["id"]):
            jobs[pool.submit(bake, scene, node_id, "lod")] = (scene["id"], node_id)
        if entry_level:
            jobs[pool.submit(bake, scene, node_id, "json")] = (scene["id"], node_id)
    return jobs


def _await_bakes(jobs, done, failed, started):
    """Wait for a level's files with progress lines; return the updated done and failed totals."""
    for future in as_completed(jobs):
        try:
            future.result()
        except Exception as exc:  # noqa: BLE001 - one failing item must not stop the run
            failed += 1
            print(f"failed {jobs[future]}: {exc}", file=sys.stderr, flush=True)
        done += 1
        if done % 250 == 0:
            print(
                f"  {done} files, {failed} failed, {done / (time.monotonic() - started):.1f}/s",
                flush=True,
            )
    return done, failed


def main(argv=None):
    args = _parser().parse_args(argv)
    scenes = _selected_scenes(args)
    frontier = {s["id"]: ["root"] for s in scenes}
    entries = entry_levels(args.max_level)
    started = time.monotonic()
    done = failed = 0
    with ThreadPoolExecutor(args.workers) as pool:
        for level in range(args.max_level + 1):
            nodes, next_frontier, walk_failed = _walk_level(pool, scenes, frontier)
            failed += walk_failed
            jobs = _submit_bakes(pool, nodes, level in entries) if level >= args.min_level else {}
            print(f"level {level}: {len(nodes)} nodes, {len(jobs)} files to ensure", flush=True)
            done, failed = _await_bakes(jobs, done, failed, started)
            frontier = next_frontier
    print(f"done: {done} files, {failed} failed in {time.monotonic() - started:.0f}s")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
