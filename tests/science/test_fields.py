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
        assert 1500 <= a <= 2500
        assert abs(a - f["properties"]["area_m2"]) <= 0.01 * a
        boxes.append(bbox(ring))
    for (a, b) in combinations(boxes, 2):
        assert a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]


def test_heights_spread_from_low_to_high(fc):
    h = [f["properties"]["height_m"] for f in fc["features"]]
    assert min(h) < 2.0
    assert max(h) - min(h) >= 5.0
