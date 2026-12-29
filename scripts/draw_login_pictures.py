#!/usr/bin/env python3
"""Draw the two pictures of the login pages from public registers (both CC BY 4.0).

Latvia: one dot per cell of a 3.6 km grid, larger where more companies are registered. No names.
Riga: the outlines of the buildings in the centre, and those of the Central Market's pavilions.
Needs the imported data in .runtime; run it with the backend's Python from the project folder.
"""

import collections
import csv
import itertools
import math
import sqlite3
from pathlib import Path

from pyproj import Transformer
from shapely import from_wkb

RUNTIME = Path(".runtime")
PAGES = Path("login/pages")
GREEN, INK = "#1d6b55", "#1b1d20"

CELL = 3600
ROW = CELL * math.sqrt(3) / 2
TO_METRES = Transformer.from_crs(4326, 3059, always_xy=True)
TO_MAP = Transformer.from_crs(4326, 3857, always_xy=True)

RIGA = (24.0815, 56.9335, 24.1485, 56.9635)
# Smaller ones are sheds and kiosks, which only blur the picture.
SMALLEST_BUILDING = 30
PAVILIONS = (
    "01000040071053",
    "01000040071060",
    "01000040071063",
    "01000040071065",
    "01000040071074",
)


def read_only(name):
    return sqlite3.connect(f"file:{RUNTIME / name}?mode=ro", uri=True)


def companies_by_address():
    """{address code: active companies}; a flat counts for its building."""
    db = read_only("address-register/addresses.sqlite")
    points = {code: (x, y) for code, x, y in db.execute("SELECT code,lng,lat FROM address_points")}
    parents = dict(db.execute("SELECT code,json_extract(data,'$.VKUR_CD') FROM addresses"))
    companies = collections.Counter()
    with open(RUNTIME / "ur-source/register.csv", encoding="utf-8-sig") as file:
        for row in csv.DictReader(file, delimiter=";"):
            if row["terminated"] or row["closed"].strip():
                continue
            code = row["addressid"]
            code = code if code in points else parents.get(code)
            if code in points:
                companies[code] += 1
    return points, companies


def draw_latvia():
    points, companies = companies_by_address()
    cells = collections.Counter()
    xs, ys = TO_METRES.transform(*zip(*points.values(), strict=True))
    for code, x, y in zip(points, xs, ys, strict=True):
        row = round(y / ROW)
        # Every second row is moved by half a cell, like a honeycomb.
        cells[round(x / CELL - row % 2 / 2) + row % 2 / 2, row] += companies[code]
    west, north = min(x for x, _ in cells) - 1, max(y for _, y in cells) + 1
    width = max(x for x, _ in cells) - west + 1
    height = (north - min(y for _, y in cells) + 1) * ROW / CELL
    dots = "".join(
        f'<circle cx="{(x - west) * 10:.0f}" cy="{(north - y) * ROW / CELL * 10:.0f}" '
        f'r="{min(4.7, 0.9 + 0.62 * math.log1p(count)):.1f}"/>'
        for (x, y), count in cells.items()
    )
    save("original/latvia.svg", width * 10, height * 10, f'<g fill="{GREEN}">{dots}</g>')


def ring_path(ring, place):
    points = [place(x, y) for x, y in ring.coords]
    points = [p for p, before in zip(points, [None, *points], strict=False) if p != before]
    if len(points) < 4:
        return ""
    steps = itertools.pairwise(points[:-1])
    moves = " ".join(f"{x2 - x1} {y2 - y1}" for (x1, y1), (x2, y2) in steps)
    return f"M{points[0][0]} {points[0][1]}l{moves}z"


def outline(shape, place):
    polygons = getattr(shape, "geoms", [shape])
    return "".join(ring_path(r, place) for p in polygons for r in (p.exterior, *p.interiors))


def draw_riga():
    west, south = TO_MAP.transform(*RIGA[:2])
    east, north = TO_MAP.transform(*RIGA[2:])
    metres = math.cos(math.radians((RIGA[1] + RIGA[3]) / 2))

    def place(x, y):
        return round((x - west) * metres), round((north - y) * metres)

    rows = read_only("cadastre.sqlite").execute(
        "SELECT f.reference,f.geometry FROM spatial s JOIN features f ON f.id=s.id "
        "WHERE f.kind='buildings' AND s.minx<=? AND s.maxx>=? AND s.miny<=? AND s.maxy>=?",
        (east, west, north, south),
    )
    buildings, pavilions, area = "", "", 0
    for reference, raw in rows:
        shape = from_wkb(raw)
        size = shape.area * metres**2
        if reference in PAVILIONS:
            pavilions += outline(shape.simplify(3), place)
            area += size
        elif size >= SMALLEST_BUILDING:
            buildings += outline(shape.simplify(2.5), place)
    width, height = place(east, south)
    save("darbgalds/riga.svg", width, height, f'<path fill="{INK}" d="{buildings}"/>')
    print(f"Pavilions for login.html, {area:.0f} m², in {width}×{height}:\n{pavilions}")


def save(name, width, height, content):
    picture = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.0f} {height:.0f}">'
    (PAGES / name).write_text(f"{picture}{content}</svg>\n", encoding="utf-8")


if __name__ == "__main__":
    draw_latvia()
    draw_riga()
