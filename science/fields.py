"""WO-01: the 24 plots traced from satellite imagery (data/village/traced_plots.json), with heights and areas.

Run after science.ground:  .venv/Scripts/python -m science.fields

Outlines are traced by eye, not surveyed. Crops, values and farmer names are invented.
height_m is the real Copernicus GLO-30 height above nearby low ground.
"""
import json
import math

import numpy as np
from scipy import ndimage

from science.ground import SEARCH_KM, VILLAGE, km_bounds, read_dem
from science.terrain import height_above_low_ground, smooth_dem

VILLAGE_NAME = "Kotputli"      # chosen in data/village/candidates.json
CENTRE = (27.70, 76.20)        # search centre used by science.ground for this candidate
SEED = 20230115                # fixed random seed (ASSUMPTION)
N_FIELDS = 24
CROP_SHARE_POTATO = 0.25       # share of potato fields (ASSUMPTION)
VALUE_INR_PER_M2 = {"mustard": 9.0, "potato": 20.0}   # ASSUMPTION, mustard matches section 5 example
NAMES = ["Ramesh", "Suresh", "Kamla", "Mahendra", "Geeta", "Bhanwar", "Santosh", "Rukmini",
         "Hanuman", "Sita", "Mohan", "Prem", "Laxmi", "Ramprasad", "Kailash", "Saroj",
         "Gopal", "Bhagwati", "Shankar", "Manju", "Jagdish", "Pushpa", "Om Prakash", "Dhapu"]


def build():
    rng = np.random.default_rng(SEED)
    cand = json.loads((VILLAGE / "candidates.json").read_text())
    row = next(c for c in cand["candidates"] if c["name"] == VILLAGE_NAME)
    _, bs_, _, bn_ = row["bounds"]

    # Height above low ground on the full search area, so the box edge does not fake low ground
    dem, tr = read_dem(km_bounds(*CENTRE, SEARCH_KM))
    dem = smooth_dem(dem)
    hag = height_above_low_ground(dem)

    lat0 = (bs_ + bn_) / 2
    kx, ky = 111320 * math.cos(math.radians(lat0)), 110574.0

    def to_px(lon, lat):  # fractional (row, col) of a lon/lat point
        return (lat - tr.f) / tr.e - 0.5, (lon - tr.c) / tr.a - 0.5

    def sample(ring, arr):  # 5 x 5 points spread inside a four-cornered ring
        u = (np.arange(5) + 0.5) / 5
        U, V = np.meshgrid(u, u)
        p0, p1, p2, p3 = (np.array(ring[i]) for i in range(4))
        pts = ((1 - U) * (1 - V))[..., None] * p0 + (U * (1 - V))[..., None] * p1 \
            + (U * V)[..., None] * p2 + ((1 - U) * V)[..., None] * p3
        r, c = to_px(pts[..., 0], pts[..., 1])
        return ndimage.map_coordinates(arr, [r.ravel(), c.ravel()], order=1, mode="nearest")

    crops = ["potato" if i < round(CROP_SHARE_POTATO * N_FIELDS) else "mustard" for i in range(N_FIELDS)]
    rng.shuffle(crops)
    traced = json.loads((VILLAGE / "traced_plots.json").read_text(encoding="utf-8"))
    pump = traced["anchor_lonlat"]
    rings = [to_ring(traced, inset(quad)) for quad in traced["plots"]]
    rings.sort(key=lambda r: (-round(np.mean([p[1] for p in r[:4]]), 3), np.mean([p[0] for p in r[:4]])))
    feats = []
    for i, (ring, crop_name) in enumerate(zip(rings, crops)):
        m = [((x - ring[0][0]) * kx, (y - ring[0][1]) * ky) for x, y in ring]
        area = int(round(0.5 * sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(m, m[1:]))))
        h = float(np.nanmean(sample(ring, np.nan_to_num(hag, nan=0.0))))
        feats.append({"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [ring]},
                      "properties": {"field_id": f"F{i + 1:02d}", "farmer": f"{NAMES[i]} (fictional)",
                                     "crop": crop_name, "area_m2": area, "height_m": round(h, 1),
                                     "value_inr": int(round(area * VALUE_INR_PER_M2[crop_name], -2)),
                                     "missed_last": False}})
    fc = {"type": "FeatureCollection",
          "name": f"paala_{VILLAGE_NAME.lower()}_traced_plots",
          "pump_lonlat": pump,
          "features": feats}
    (VILLAGE / "fields.geojson").write_text(json.dumps(fc, indent=1, ensure_ascii=False), encoding="utf-8")
    picture(dem, hag, tr, row["bounds"], feats)
    return feats


def inset(quad, px=3.0):
    """Pull each corner towards the middle: the bund between neighbouring plots (about 1.5 m)."""
    cx, cy = sum(x for x, _ in quad) / 4, sum(y for _, y in quad) / 4
    return [(x - (x - cx) / math.hypot(x - cx, y - cy) * px, y - (y - cy) / math.hypot(x - cx, y - cy) * px)
            for x, y in quad]


def to_ring(traced, quad):
    """Traced pixel corners (web mercator, at the traced zoom) to a closed counterclockwise lon/lat ring."""
    size = 256 * 2 ** traced["zoom"]
    lon, lat = traced["anchor_lonlat"]
    ax = (lon + 180) / 360 * size - traced["anchor_pixel"][0]
    ay = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * size - traced["anchor_pixel"][1]
    pts = [[round((ax + x) / size * 360 - 180, 7),
            round(math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (ay + y) / size)))), 7)] for x, y in quad]
    turn = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]))
    if turn < 0:
        pts.reverse()
    return pts + [pts[0]]


def picture(dem, hag, tr, bounds, feats):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon

    pts = [pt for f in feats for pt in f["geometry"]["coordinates"][0]]
    xs, ys = zip(*pts)
    w, s, e, n = min(xs) - 0.002, min(ys) - 0.002, max(xs) + 0.002, max(ys) + 0.002
    extent = (tr.c, tr.c + dem.shape[1] * tr.a, tr.f + dem.shape[0] * tr.e, tr.f)
    fig, ax = plt.subplots(figsize=(9, 8), dpi=120)
    im = ax.imshow(hag, extent=extent, cmap="viridis", vmin=0, vmax=np.nanpercentile(hag, 99))
    for f in feats:
        ring = f["geometry"]["coordinates"][0]
        p = f["properties"]
        ax.add_patch(Polygon(ring, closed=True, fill=False, ec="white", lw=1.2))
        ax.text(ring[0][0], ring[2][1], f"{p['field_id']} {p['height_m']:.1f}m",
                color="white", fontsize=6.5, va="bottom")
    ax.set_xlim(w, e)
    ax.set_ylim(s, n)
    ax.set_aspect(1 / math.cos(math.radians((s + n) / 2)))
    ax.set_xlabel("longitude")
    ax.set_ylabel("latitude")
    hs = [f["properties"]["height_m"] for f in feats]
    ax.set_title(f"{VILLAGE_NAME}: height above low ground within 500 m (Copernicus GLO-30)\n"
                 f"24 traced plots, heights {min(hs):.1f} to {max(hs):.1f} m")
    fig.colorbar(im, ax=ax, label="height above low ground (m)")
    fig.tight_layout()
    fig.savefig(VILLAGE / "fields_height.png")
    plt.close(fig)


if __name__ == "__main__":
    fs = build()
    hs = [f["properties"]["height_m"] for f in fs]
    for f in fs:
        p = f["properties"]
        print(p["field_id"], p["farmer"], p["crop"], p["area_m2"], p["height_m"], p["value_inr"])
    print(f"height min {min(hs)} m, max {max(hs)} m")
