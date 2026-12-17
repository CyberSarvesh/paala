"""WO-01: download ground data, score candidate villages, pick one.

Run:  .venv/Scripts/python -m science.ground

Downloads (all cached in data/cache/, never substituted):
  - Copernicus GLO-30 DEM tiles, AWS Open Data bucket copernicus-dem-30m
  - ESA WorldCover 2021 v200 land cover (cropland = class 40), AWS Open Data bucket esa-worldcover
  - Open-Meteo historical forecast, 14 to 19 Jan 2023, hourly
Writes data/village/candidates.json with one row per candidate.
"""
import json
import math
from pathlib import Path

import numpy as np
import requests
import rasterio

from science.site import field_relief, score_site
from science.terrain import height_above_low_ground, smooth_dem

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data" / "cache"
VILLAGE = ROOT / "data" / "village"

DEM_URL = ("https://copernicus-dem-30m.s3.amazonaws.com/"
           "Copernicus_DSM_COG_10_N{lat:02d}_00_E{lon:03d}_00_DEM/"
           "Copernicus_DSM_COG_10_N{lat:02d}_00_E{lon:03d}_00_DEM.tif")
WC_URL = ("https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
          "ESA_WorldCover_10m_2021_v200_N{lat:02d}E{lon:03d}_Map.tif")
OM_URL = "https://historical-forecast-api.open-meteo.com/v1/forecast"
CROPLAND_CLASS = 40

BOX_KM = 3.0            # village box, section 6 WO-01
SEARCH_KM = 9.0         # search area around each candidate centre (ASSUMPTION)
SEARCH_STEP_KM = 0.5    # box search step (ASSUMPTION)
CROP_MIN_FRAC = 0.5     # a 30 m pixel is cropland if over half its 10 m WorldCover pixels are (ASSUMPTION)

# name, lat, lon, why
CANDIDATES = [
    ("Kotputli", 27.70, 76.20, "field frost reported 16 Jan 2023 (Scroll)"),
    ("Jhunjhunu foothills", 28.13, 75.40, "Aravalli foothills, director's check point"),
    ("Sikar foothills", 27.62, 75.50, "Aravalli foothills near Khandela (ASSUMPTION: point picked by eye)"),
    ("Fatehpur plains", 27.99, 74.95, "-4.7 C reported 15 Jan 2023 (Outlook), flat"),
]
NIGHTS = ["2023-01-14", "2023-01-15", "2023-01-16", "2023-01-17", "2023-01-18"]
FROST_NIGHTS = {"Fatehpur plains": "2023-01-14", "Kotputli": "2023-01-15"}


def _download(url, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.stat().st_size > 0:
        return path
    r = requests.get(url, timeout=120, stream=True)
    r.raise_for_status()
    tmp = path.with_suffix(path.suffix + ".part")
    with open(tmp, "wb") as f:
        for chunk in r.iter_content(1 << 20):
            f.write(chunk)
    tmp.replace(path)
    return path


def km_bounds(lat, lon, km):
    dlat = km / 2 / 110.574
    dlon = km / 2 / (111.320 * math.cos(math.radians(lat)))
    return lon - dlon, lat - dlat, lon + dlon, lat + dlat


def dem_tile(lat, lon):
    la, lo = int(math.floor(lat)), int(math.floor(lon))
    return _download(DEM_URL.format(lat=la, lon=lo), CACHE / "dem" / f"cop30_N{la}E{lo:03d}.tif")


def read_dem(bounds):
    """DEM window plus its transform, mosaicking 1-degree tiles if the box crosses an edge."""
    from rasterio.merge import merge
    w, s, e, n = bounds
    tiles = [dem_tile(la + 0.5, lo + 0.5)
             for la in range(math.floor(s), math.floor(n) + 1)
             for lo in range(math.floor(w), math.floor(e) + 1)]
    srcs = [rasterio.open(t) for t in tiles]
    try:
        nodata = srcs[0].nodata
        arr, tr = merge(srcs, bounds=bounds, nodata=nodata if nodata is not None else -32767)
    finally:
        for src in srcs:
            src.close()
    dem = arr[0].astype(float)
    dem[dem == (nodata if nodata is not None else -32767)] = np.nan
    return dem, tr


def cropland_on(dem_shape, transform, name):
    """WorldCover cropland fraction resampled onto the DEM grid, cached as .npy."""
    path = CACHE / "worldcover" / f"{name.replace(' ', '_')}_crop.npy"
    if path.exists():
        return np.load(path)
    h, w = dem_shape
    west, north = transform.c, transform.f
    east, south = west + w * transform.a, north + h * transform.e
    from rasterio.merge import merge
    urls = sorted({WC_URL.format(lat=3 * math.floor(la / 3), lon=3 * math.floor(lo / 3))
                   for la in (south, north - 1e-9) for lo in (west, east - 1e-9)})
    srcs = [rasterio.open("/vsicurl/" + u) for u in urls]
    try:
        arr, _ = merge(srcs, bounds=(west, south, east, north),
                       res=(transform.a / 3, abs(transform.e) / 3), nodata=0)
    finally:
        for src in srcs:
            src.close()
    cls = arr[0][: h * 3, : w * 3]
    if cls.shape != (h * 3, w * 3):
        raise ValueError(f"WorldCover grid {cls.shape} does not match DEM {(h * 3, w * 3)}")
    frac = (cls == CROPLAND_CLASS).reshape(h, 3, w, 3).mean(axis=(1, 3))
    path.parent.mkdir(parents=True, exist_ok=True)
    np.save(path, frac)
    (path.with_suffix(".source.txt")).write_text("\n".join(urls) + "\n")
    return frac


def forecast(name, lat, lon):
    path = CACHE / "openmeteo" / f"wo01_{name.replace(' ', '_')}_2023-01-14_2023-01-19.json"
    if not path.exists():
        params = dict(latitude=lat, longitude=lon, start_date="2023-01-14", end_date="2023-01-19",
                      hourly="temperature_2m,dew_point_2m,cloud_cover,wind_speed_10m",
                      wind_speed_unit="ms", timezone="Asia/Kolkata")
        r = requests.get(OM_URL, params=params, timeout=60)
        r.raise_for_status()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(r.text)
    return json.loads(path.read_text())


WIND_SCALE_MS = 2.5     # config/assumptions.yaml frost.wind_scale_ms


def night_stability(cloud_pct, wind_ms):
    """Section 4.1 stability for a night hour. WO-02 owns the shared version in science/frost.py."""
    return (1 - cloud_pct / 100) * math.exp(-(wind_ms / WIND_SCALE_MS) ** 2)


def night_stats(om, night):
    """Minimum temperature from 18:00 on `night` to 06:00 next day, and stability at that hour."""
    from datetime import date, timedelta
    h = om["hourly"]
    nxt = (date.fromisoformat(night) + timedelta(days=1)).isoformat()
    idx = [i for i, t in enumerate(h["time"])
           if (t[:10] == night and int(t[11:13]) >= 18) or (t[:10] == nxt and int(t[11:13]) <= 6)]
    temps = [h["temperature_2m"][i] for i in idx]
    if len(idx) != 13 or any(v is None for v in temps):
        raise ValueError(f"night {night}: expected 13 complete hours, got {len(idx)}")
    i = idx[int(np.argmin(temps))]
    stab_mean = float(np.mean([night_stability(h["cloud_cover"][k], h["wind_speed_10m"][k]) for k in idx]))
    return dict(tmin_c=min(temps), at=h["time"][i], cloud_pct=h["cloud_cover"][i],
                wind_ms=h["wind_speed_10m"][i],
                stability_at_min=round(night_stability(h["cloud_cover"][i], h["wind_speed_10m"][i]), 3),
                stability_mean=round(stab_mean, 3))


def best_box(name, lat, lon):
    """Search a SEARCH_KM area for the BOX_KM box with the best score_site."""
    dem, tr = read_dem(km_bounds(lat, lon, SEARCH_KM))
    dem = smooth_dem(dem)
    crop = cropland_on(dem.shape, tr, name) >= CROP_MIN_FRAC
    px_lat = abs(tr.e) * 110.574
    px_lon = tr.a * 111.320 * math.cos(math.radians(lat))
    bh, bw = round(BOX_KM / px_lat), round(BOX_KM / px_lon)
    sh, sw = max(1, round(SEARCH_STEP_KM / px_lat)), max(1, round(SEARCH_STEP_KM / px_lon))
    best = None
    for r0 in range(0, dem.shape[0] - bh + 1, sh):
        for c0 in range(0, dem.shape[1] - bw + 1, sw):
            d, c = dem[r0:r0 + bh, c0:c0 + bw], crop[r0:r0 + bh, c0:c0 + bw]
            s = score_site(d, c)
            if best is None or s > best[0]:
                best = (s, r0, c0)
    s, r0, c0 = best
    d, c = dem[r0:r0 + bh, c0:c0 + bw], crop[r0:r0 + bh, c0:c0 + bw]
    w = tr.c + c0 * tr.a
    n = tr.f + r0 * tr.e
    bounds = (w, n + bh * tr.e, w + bw * tr.a, n)
    return dict(score=round(s, 3), cropland_frac=round(float(c.mean()), 3),
                relief_between_fields_m=round(field_relief(d, c), 1),
                elev_range_m=round(float(np.nanmax(d) - np.nanmin(d)), 1),
                bounds=[round(b, 5) for b in bounds],
                centre=[round((bounds[1] + bounds[3]) / 2, 5), round((bounds[0] + bounds[2]) / 2, 5)])


def main():
    rows, errors = [], []
    for name, lat, lon, why in CANDIDATES:
        row = dict(name=name, lat=lat, lon=lon, why=why)
        try:
            row.update(best_box(name, lat, lon))
        except Exception as e:  # report, never substitute
            errors.append(f"{name} terrain/cropland: {e!r}")
            row["terrain_error"] = repr(e)
        try:
            om = forecast(name, lat, lon)
            row["om_grid"] = [om.get("latitude"), om.get("longitude"), om.get("elevation")]
            row["nights"] = {n: night_stats(om, n) for n in NIGHTS}
            cold = min(row["nights"], key=lambda n: row["nights"][n]["tmin_c"])
            row["coldest_night"] = cold
            row["frost_report_night"] = FROST_NIGHTS.get(name)
        except Exception as e:
            errors.append(f"{name} forecast: {e!r}")
            row["forecast_error"] = repr(e)
        rows.append(row)
    VILLAGE.mkdir(parents=True, exist_ok=True)
    (VILLAGE / "candidates.json").write_text(json.dumps(dict(candidates=rows, errors=errors), indent=1))
    for r in rows:
        print(f"\n{r['name']}: score={r.get('score')} crop={r.get('cropland_frac')} "
              f"relief={r.get('relief_between_fields_m')} m elev_range={r.get('elev_range_m')} m "
              f"box={r.get('bounds')}")
        for n, s in r.get("nights", {}).items():
            print(f"  night {n}: tmin {s['tmin_c']:+.1f} C at {s['at']} cloud {s['cloud_pct']}% "
                  f"wind {s['wind_ms']} m/s stab@min {s['stability_at_min']} stab_mean {s['stability_mean']}")
    for e in errors:
        print("ERROR", e)


if __name__ == "__main__":
    main()
