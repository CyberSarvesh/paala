"""Checks data/village/fields.geojson against the section 5 contract."""
import json
import math
from itertools import combinations
from pathlib import Path

import pytest

PATH = Path(__file__).resolve().parents[2] / "data" / "village" / "fields.geojson"
KEYS = {"field_id", "farmer", "crop", "area_m2", "height_m", "value_inr", "missed_last"}


@pytest.fixture(scope="module")
def fc():
    return json.loads(PATH.read_text(encoding="utf-8"))


def ring_m(ring, lat0):
    kx = 111320 * math.cos(math.radians(lat0))
    return [((x - ring[0][0]) * kx, (y - ring[0][1]) * 110574) for x, y in ring]


def shoelace(pts):
    return 0.5 * sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(pts, pts[1:]))


def overlap(a, b):
    """Separating axis test for two convex rings."""
    for ring in (a, b):
        for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
            nx, ny = y2 - y1, x1 - x2
            pa = [x * nx + y * ny for x, y in a]
            pb = [x * nx + y * ny for x, y in b]
            if max(pa) <= min(pb) or max(pb) <= min(pa):
                return False
    return True


def test_fields_are_the_plots_traced_from_the_photo(fc):
    traced = json.loads((PATH.parent / "traced_plots.json").read_text(encoding="utf-8"))
    assert len(traced["plots"]) == 24
    lat = [p[1] for f in fc["features"] for p in f["geometry"]["coordinates"][0]]
    assert len({round(v, 7) for v in lat}) > 48, "traced edges are tilted, not a grid of rectangles"


def bbox(ring):
    xs, ys = zip(*ring)
    return min(xs), min(ys), max(xs), max(ys)


def test_24_fields_matching_contract(fc):
    assert fc["type"] == "FeatureCollection"
    feats = fc["features"]
    assert len(feats) == 24
    ids = [f["properties"]["field_id"] for f in feats]
    assert ids == [f"F{i:02d}" for i in range(1, 25)]
    for f in feats:
        p = f["properties"]
        assert set(p) == KEYS
        assert "(fictional)" in p["farmer"]
        assert p["crop"] in {"mustard", "potato"}
        assert isinstance(p["missed_last"], bool)
        assert isinstance(p["area_m2"], int) and isinstance(p["value_inr"], int)
        assert isinstance(p["height_m"], float) and p["height_m"] >= 0


def test_geometry_valid_area_and_no_overlap(fc):
    boxes = []
    for f in fc["features"]:
        g = f["geometry"]
        assert g["type"] == "Polygon" and len(g["coordinates"]) == 1
        ring = g["coordinates"][0]
        assert ring[0] == ring[-1] and len(ring) == 5
        a = shoelace(ring_m(ring, ring[0][1]))
        assert a > 0, "exterior ring must be counterclockwise (RFC 7946)"
        assert 1000 <= a <= 7000
        assert abs(a - f["properties"]["area_m2"]) <= 0.01 * a
        boxes.append(ring)
    for i, j in combinations(range(len(boxes)), 2):
        assert not overlap(boxes[i], boxes[j]), (i + 1, j + 1)


def test_one_connected_cluster_within_500_m_of_the_pump(fc):
    lon0, lat0 = fc["pump_lonlat"]
    kx, ky = 111320 * math.cos(math.radians(lat0)), 110574
    boxes = [bbox([((x - lon0) * kx, (y - lat0) * ky) for x, y in f["geometry"]["coordinates"][0]])
             for f in fc["features"]]
    for x0, y0, x1, y1 in boxes:  # the farthest corner of every field
        assert math.hypot(max(abs(x0), abs(x1)), max(abs(y0), abs(y1))) <= 500

    def gap(a, b):
        return math.hypot(max(a[0] - b[2], b[0] - a[2], 0), max(a[1] - b[3], b[1] - a[3], 0))

    seen, todo = {0}, [0]
    while todo:
        i = todo.pop()
        for j in range(len(boxes)):
            if j not in seen and gap(boxes[i], boxes[j]) <= 30:   # a road runs between plots
                seen.add(j)
                todo.append(j)
    assert len(seen) == 24
