"""WO-01: generate 24 illustrative field rectangles in the chosen village box.

Run after science.ground:  .venv/Scripts/python -m science.fields

Boundaries, crops, values and farmer names are illustrative, not surveyed.
height_m is the real Copernicus GLO-30 height above nearby low ground.
"""
import json
import math

import numpy as np
from scipy import ndimage

from science.ground import CROP_MIN_FRAC, SEARCH_KM, VILLAGE, cropland_on, km_bounds, read_dem
from science.terrain import height_above_low_ground, smooth_dem

VILLAGE_NAME = "Kotputli"      # chosen in data/village/candidates.json
CENTRE = (27.70, 76.20)        # search centre used by science.ground for this candidate
SEED = 20230115                # fixed random seed (ASSUMPTION)
N_FIELDS = 24
AREA_RANGE_M2 = (1500, 2500)   # work order WO-01
ASPECT_RANGE = (1.0, 2.0)      # length / width (ASSUMPTION)
GAP_M = 10.0                   # gap between fields, a field path (ASSUMPTION)
PER_ROW = 6                    # fields.cluster_per_row
ROW_HEIGHT_M = 45.0            # fields.cluster_row_height_m
SEARCH_STEP_M = 10.0           # fields.cluster_search_step_m
POINT = (27.6782, 76.22962)    # forecast.point
CROP_SHARE_POTATO = 0.25       # share of potato fields (ASSUMPTION)
VALUE_INR_PER_M2 = {"mustard": 9.0, "potato": 20.0}   # ASSUMPTION, mustard matches section 5 example
NAMES = ["Ramesh", "Suresh", "Kamla", "Mahendra", "Geeta", "Bhanwar", "Santosh", "Rukmini",
         "Hanuman", "Sita", "Mohan", "Prem", "Laxmi", "Ramprasad", "Kailash", "Saroj",
         "Gopal", "Bhagwati", "Shankar", "Manju", "Jagdish", "Pushpa", "Om Prakash", "Dhapu"]


def build():
    rng = np.random.default_rng(SEED)
    cand = json.loads((VILLAGE / "candidates.json").read_text())
    row = next(c for c in cand["candidates"] if c["name"] == VILLAGE_NAME)
    bw_, bs_, be_, bn_ = row["bounds"]

    # Height above low ground on the full search area, so the box edge does not fake low ground
    dem, tr = read_dem(km_bounds(*CENTRE, SEARCH_KM))
    dem = smooth_dem(dem)
    crop = cropland_on(dem.shape, tr, VILLAGE_NAME) >= CROP_MIN_FRAC
    hag = height_above_low_ground(dem)

    lat0 = (bs_ + bn_) / 2
    kx, ky = 111320 * math.cos(math.radians(lat0)), 110574.0

    def to_px(lon, lat):  # fractional (row, col) of a lon/lat point
        return (lat - tr.f) / tr.e - 0.5, (lon - tr.c) / tr.a - 0.5

    def sample(lon0, lat0_, wm, hm, arr, order=1):
        xs = lon0 + (np.arange(5) + 0.5) / 5 * wm / kx
        ys = lat0_ + (np.arange(5) + 0.5) / 5 * hm / ky
        X, Y = np.meshgrid(xs, ys)
        r, c = to_px(X, Y)
        return ndimage.map_coordinates(arr, [r.ravel(), c.ravel()], order=order, mode="nearest")

    # Pool of random cropland rectangles inside the box
    pool = []
    for _ in range(20000):
        area = rng.uniform(*AREA_RANGE_M2)
        asp = rng.uniform(*ASPECT_RANGE)
        wm, hm = (math.sqrt(area * asp), math.sqrt(area / asp)) if rng.random() < 0.5 else \
                 (math.sqrt(area / asp), math.sqrt(area * asp))
        lon0 = rng.uniform(bw_, be_ - wm / kx)
        la0 = rng.uniform(bs_, bn_ - hm / ky)
        if sample(lon0, la0, wm, hm, crop.astype(float), order=0).mean() < 1.0:
            continue  # every sample point must be on WorldCover cropland
        h = float(np.nanmean(sample(lon0, la0, wm, hm, np.nan_to_num(hag, nan=0.0))))
        pool.append((h, lon0, la0, wm, hm))
    if len(pool) < 200:
        raise RuntimeError(f"only {len(pool)} cropland rectangles found")
    hs = np.array([p[0] for p in pool])

    # Targets evenly spread from low to high ground, then nearest free rectangle to each
    targets = np.linspace(np.percentile(hs, 1), np.percentile(hs, 99), N_FIELDS)
    chosen = []

    def clear(p):
        _, lon0, la0, wm, hm = p
        gx, gy = GAP_M / kx, GAP_M / ky
        for _, l2, a2, w2, h2 in chosen:
            if not (lon0 + wm / kx + gx <= l2 or l2 + w2 / kx + gx <= lon0 or
                    la0 + hm / ky + gy <= a2 or a2 + h2 / ky + gy <= la0):
                return False
        return True

    for t in targets:
        for i in np.argsort(np.abs(hs - t)):
            if clear(pool[i]):
                chosen.append(pool[i])
                break
    if len(chosen) != N_FIELDS:
        raise RuntimeError(f"placed {len(chosen)} fields")

    # Neutral ids: north to south, then west to east. The scattered draw above only fixes each
    # field's size and crop; the fields are then laid side by side as one cluster round the pump.
    chosen.sort(key=lambda p: (-round(p[2], 3), p[1]))
    crops = ["potato" if i < round(CROP_SHARE_POTATO * N_FIELDS) else "mustard" for i in range(N_FIELDS)]
    rng.shuffle(crops)
    pump, rects = cluster([p[3] * p[4] for p in chosen], lambda r: sample(*r, crop.astype(float), order=0).mean() == 1.0,
                          kx, ky)
    chosen = [(float(np.nanmean(sample(*r, np.nan_to_num(hag, nan=0.0)))), *r) for r in rects]
    feats = []
    for i, ((h, lon0, la0, wm, hm), crop_name) in enumerate(zip(chosen, crops)):
        lon1, la1 = lon0 + wm / kx, la0 + hm / ky
        ring = [[lon0, la0], [lon1, la0], [lon1, la1], [lon0, la1], [lon0, la0]]
        ring = [[round(x, 7), round(y, 7)] for x, y in ring]
        area = int(round(((ring[1][0] - ring[0][0]) * kx) * ((ring[2][1] - ring[1][1]) * ky)))
        feats.append({"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [ring]},
                      "properties": {"field_id": f"F{i + 1:02d}", "farmer": f"{NAMES[i]} (fictional)",
                                     "crop": crop_name, "area_m2": area, "height_m": round(h, 1),
                                     "value_inr": int(round(area * VALUE_INR_PER_M2[crop_name], -2)),
                                     "missed_last": False}})
    fc = {"type": "FeatureCollection",
          "name": f"paala_{VILLAGE_NAME.lower()}_illustrative_fields",
          "pump_lonlat": pump,
          "features": feats}
    (VILLAGE / "fields.geojson").write_text(json.dumps(fc, indent=1, ensure_ascii=False), encoding="utf-8")
    picture(dem, hag, tr, row["bounds"], feats)
    return feats


def cluster(areas, on_cropland, kx, ky):
    """Rows of PER_ROW fields, GAP_M apart, round a pump at the centre.

    The pump goes at the point nearest the forecast point where every field is wholly on cropland.
    Returns (pump [lon, lat], [(lon, lat, width_m, height_m)] in the order of `areas`).
    """
    rows = [areas[i:i + PER_ROW] for i in range(0, len(areas), PER_ROW)]
    widths = [[a / ROW_HEIGHT_M for a in row] for row in rows]
    total_w = max(sum(w) + GAP_M * (len(w) - 1) for w in widths)
    total_h = len(rows) * ROW_HEIGHT_M + GAP_M * (len(rows) - 1)
    offsets = []  # south-west corner of each field, metres from the pump
    for r, row in enumerate(widths):
        x, y = -total_w / 2, total_h / 2 - (r + 1) * ROW_HEIGHT_M - r * GAP_M
        for w in row:
            offsets.append((x, y, w, ROW_HEIGHT_M))
            x += w + GAP_M
    steps = range(-100, 101)
    tries = sorted(((i * SEARCH_STEP_M, j * SEARCH_STEP_M) for i in steps for j in steps),
                   key=lambda d: (math.hypot(*d), d))
    for dx, dy in tries:
        lon, lat = POINT[1] + dx / kx, POINT[0] + dy / ky
        rects = [(lon + x / kx, lat + y / ky, w, h) for x, y, w, h in offsets]
        if all(on_cropland(r) for r in rects):
            return [round(lon, 7), round(lat, 7)], rects
    raise RuntimeError("no all-cropland cluster within 1 km of the forecast point")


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
                 f"24 illustrative fields, heights {min(hs):.1f} to {max(hs):.1f} m")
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
