import json
from io import BytesIO

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from pyproj import Transformer

from atlas.maps.context import import_relief as relief
from atlas.maps.context import relief as context_relief
from atlas.maps.tiles import tile_index

# A 12.8 km square in Rīga's LKS-92 coordinates with one cone-shaped hill.
GRID = context_relief.Grid(east0=500016.0, north0=306016.0, cols=640, rows=640, cell=20.0)
HILL = (506016.0, 312016.0)


def terrain_text():
    lines = []
    for i in range(GRID.cols):
        for j in range(GRID.rows):
            east, north = GRID.east0 + i * 20, GRID.north0 + j * 20
            height = max(0.0, 40 - np.hypot(east - HILL[0], north - HILL[1]) / 25)
            lines.append(f"{east + 0.001:.3f} {north - 0.001:.3f} {height:.3f}")
    return ("\n".join(lines) + "\n").encode()


def alpha(data):
    return np.asarray(Image.open(BytesIO(data)).convert("RGBA"))[..., 3]


@pytest.fixture(scope="module")
def heights():
    text = terrain_text()
    # Chunk boundaries inside a line must not matter.
    cuts = [text[i : i + 100003] for i in range(0, len(text), 100003)]
    return relief.read_points(cuts, GRID)


def test_points_land_on_their_cells_with_north_up(heights):
    row, col = GRID.position(*HILL)
    assert heights[round(row), round(col)] == pytest.approx(40, abs=1e-3)
    # North of the hill is a smaller row index and lower ground.
    assert heights[round(row) - 100, round(col)] < heights[round(row), round(col)]
    assert np.isfinite(heights).all()


def test_points_outside_the_grid_or_truncated_input_are_refused():
    with pytest.raises(ValueError, match="outside the grid"):
        relief.read_points([b"100000.0 100000.0 1.0\n"], GRID)
    with pytest.raises(ValueError, match="Malformed|Truncated"):
        relief.read_points([b"506016.001 312015.999 1.0\n506036"], GRID)


def test_tile_shows_the_hill_and_stays_clear_on_flat_ground(heights):
    levels = relief.pyramid(relief.shade_grid(heights, GRID.cell))
    to_lng = Transformer.from_crs(3059, 4326, always_xy=True)
    lng, lat = to_lng.transform(*HILL)
    x, y = tile_index(lng, lat, 13)
    data = relief.render_tile(levels, GRID, 13, x, y)
    opacity = alpha(data)
    assert 0 < (opacity > 0).mean() < 1
    assert opacity.max() > 60
    # Far from the grid nothing is drawn at all.
    assert relief.render_tile(levels, GRID, 13, x + 40, y) is None


def test_overview_tiles_average_instead_of_aliasing(heights):
    levels = relief.pyramid(relief.shade_grid(heights, GRID.cell))
    assert levels[3].shape == (GRID.rows // 8, GRID.cols // 8)
    to_lng = Transformer.from_crs(3059, 4326, always_xy=True)
    x, y = tile_index(*to_lng.transform(*HILL), 10)
    assert relief.render_tile(levels, GRID, 10, x, y) is not None


def test_api_serves_prepared_tiles_heights_and_blank_fallbacks(tmp_path, monkeypatch, heights):
    monkeypatch.setattr(context_relief, "ROOT", tmp_path)
    app = FastAPI()
    app.include_router(context_relief.router)
    client = TestClient(app)
    assert client.get("/api/v1/map/relief/12/2300/1200.png").status_code == 503
    metadata = relief.build(
        None, tmp_path, GRID, [terrain_text()], minzoom=12, maxzoom=12, log=lambda *_: None
    )
    assert metadata["tiles"] >= 1 and metadata["source"]["licence"] == "CC BY 4.0"
    to_lng = Transformer.from_crs(3059, 4326, always_xy=True)
    lng, lat = to_lng.transform(*HILL)
    x, y = tile_index(lng, lat, 12)
    drawn = client.get(f"/api/v1/map/relief/12/{x}/{y}.png")
    assert drawn.status_code == 200 and alpha(drawn.content).any()
    assert not alpha(client.get("/api/v1/map/relief/12/1/1.png").content).any()
    # Outside the prepared zoom range the overlay is simply clear.
    assert not alpha(client.get(f"/api/v1/map/relief/15/{x * 8}/{y * 8}.png").content).any()
    assert client.get("/api/v1/map/relief/3/1/1.png").status_code == 400
    # The hill top is read back from the stored 20 m grid; outside the grid there is no height.
    assert client.get(f"/api/v1/map/relief/elevation?lng={lng}&lat={lat}").json() == {
        "elevation": 40.0
    }
    assert client.get("/api/v1/map/relief/elevation?lng=26.5&lat=57.5").status_code == 404
    assert (
        json.loads(client.get("/api/v1/map/relief/metadata").content)["cells"]
        == GRID.cols * GRID.rows
    )


def test_overviews_shrink_children_into_coarser_tiles(tmp_path):
    import io
    import sqlite3

    import numpy as np
    from PIL import Image

    from atlas.maps.context import import_relief as relief

    path = tmp_path / "tiles.sqlite"
    db = sqlite3.connect(path)
    db.execute(
        "CREATE TABLE tiles(z INTEGER, x INTEGER, y INTEGER, data BLOB NOT NULL, PRIMARY KEY(z,x,y)) WITHOUT ROWID"
    )
    rgba = np.zeros((256, 256, 4), dtype=np.uint8)
    rgba[:128, :, :3], rgba[:128, :, 3] = 34, 200  # dark shadow on the upper half
    db.execute("INSERT INTO tiles VALUES(8, 146, 76, ?)", (relief.palette_png(rgba),))
    db.commit()
    db.close()
    assert relief.add_overviews(path, low=5, top=8) == 3
    db = sqlite3.connect(path)
    rows = {(z, x, y): data for z, x, y, data in db.execute("SELECT z, x, y, data FROM tiles")}
    assert set(rows) == {(8, 146, 76), (7, 73, 38), (6, 36, 19), (5, 18, 9)}
    with Image.open(io.BytesIO(rows[(7, 73, 38)])) as image:
        alpha = np.asarray(image.convert("RGBA"))[..., 3]
    assert alpha.any() and alpha.shape == (256, 256)
