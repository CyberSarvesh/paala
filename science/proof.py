"""WO-04 satellite proof. Every stage resumes from data/cache/ and can be rerun.

Run one stage at a time (each stays well under 9 minutes, or rerun to continue):
  .venv/Scripts/python -m science.proof search     # list ECOSTRESS granules (cached)
  .venv/Scripts/python -m science.proof fetch [N]  # download LST, cloud, water, QC; crop; at most N granules
  .venv/Scripts/python -m science.proof screen     # clear-pixel share per scene, tune/test split (frozen)
  .venv/Scripts/python -m science.proof forecast   # Open-Meteo historical forecast at each overpass
  .venv/Scripts/python -m science.proof score      # tune on tune nights, score test nights, chart, offset table
  .venv/Scripts/python -m science.proof table      # print per-scene scores for the report

Login uses earthaccess.login(strategy="netrc"). This file never reads the netrc itself.
"""
import json
import math
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from science.satellite import (clear_mask, coldest_overlap, fit_pooling, local_hour_ist, night_of,
                               pooling_anomaly, spearman, split_nights)

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data" / "cache" / "ecostress"
VILLAGE = ROOT / "data" / "village"

SHORT_NAME, VERSION = "ECO_L2T_LSTE", "002"
CENTRE = (27.6782, 76.22962)     # forecast.point, centre of the WO-01 Kotputli box
AREA_KM = 10.0                   # comparison area side (ASSUMPTION)
LAYERS = ["LST", "cloud", "water", "QC"]
NIGHT_START_H, NIGHT_END_H = 22.0, 7.0   # keep scenes 22:00 to 07:00 IST, section 6 WO-04
MONTHS = (12, 1, 2)
MIN_CLEAR_SHARE = 0.70           # drop a scene if under 70% of cropland pixels are clear (ASSUMPTION)
CROP_MIN_FRAC = 0.5              # 70 m pixel is cropland if over half its 10 m WorldCover pixels are class 40
H0_GRID = [2.0, 3.0, 5.0, 7.5, 10.0, 15.0, 20.0, 30.0, 50.0]   # tuning grid for h0, metres (ASSUMPTION)
STAB_MIN_FOR_RATIO = 0.3         # offset / stability only above this, crew/orders/WO-04.md
TERRAIN_RADIUS_M = 500           # frost.terrain_radius_m


def area_bounds():
    from science.ground import km_bounds
    return km_bounds(*CENTRE, AREA_KM)


# ---------------------------------------------------------------- search
def stage_search():
    import earthaccess
    out = CACHE / "granules.json"
    if out.exists():
        rows = json.loads(out.read_text())
        print(f"cached: {len(rows)} night granules in {out.name}")
        return rows
    earthaccess.login(strategy="netrc")
    w, s, e, n = area_bounds()
    res = earthaccess.search_data(short_name=SHORT_NAME, version=VERSION,
                                  bounding_box=(w, s, e, n), temporal=("2018-07-01", "2026-12-17"))
    rows = []
    for g in res:
        begin = g["umm"]["TemporalExtent"]["RangeDateTime"]["BeginningDateTime"]
        hour = local_hour_ist(begin)
        month = int(night_of(begin)[5:7])
        is_night = hour >= NIGHT_START_H or hour <= NIGHT_END_H
        links = g.data_links()
        rows.append(dict(id=g["umm"]["GranuleUR"], begin_utc=begin, ist_hour=round(hour, 3),
                         night=night_of(begin), keep=bool(is_night and month in MONTHS),
                         links={k: next((u for u in links if u.endswith(f"_{k}.tif")), None) for k in LAYERS}))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rows, indent=1))
    kept = [r for r in rows if r["keep"]]
    print(f"{len(rows)} granules over the area, {len(kept)} at 22:00-07:00 IST in Dec-Feb, "
          f"{len({r['night'] for r in kept})} nights")
    return rows


# ---------------------------------------------------------------- fetch
def _crop_path(gid, layer):
    return CACHE / "crops" / f"{gid}_{layer}.tif"


def _crop_to_area(src_path, dst_path):
    import rasterio
    from rasterio.warp import transform_bounds
    from rasterio.windows import from_bounds
    with rasterio.open(src_path) as src:
        b = transform_bounds("EPSG:4326", src.crs, *area_bounds(), densify_pts=21)
        win = from_bounds(*b, transform=src.transform).round_offsets().round_lengths()
        arr = src.read(1, window=win, boundless=True, fill_value=src.nodata if src.nodata is not None else 0)
        prof = src.profile.copy()
        prof.update(width=arr.shape[1], height=arr.shape[0], transform=src.window_transform(win),
                    tiled=False, compress="deflate")
        for k in ("blockxsize", "blockysize"):
            prof.pop(k, None)
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst_path.with_suffix(".part.tif")
    with rasterio.open(tmp, "w", **prof) as dst:
        dst.write(arr, 1)
    tmp.replace(dst_path)


def stage_fetch(limit=None):
    import earthaccess
    rows = [r for r in stage_search() if r["keep"]]
    todo = [r for r in rows if not all(_crop_path(r["id"], k).exists() for k in LAYERS)]
    print(f"{len(rows) - len(todo)} of {len(rows)} granules already cropped, {len(todo)} to go")
    if not todo:
        return
    earthaccess.login(strategy="netrc")
    errors_path = CACHE / "fetch_errors.json"
    errors = json.loads(errors_path.read_text()) if errors_path.exists() else {}
    raw = CACHE / "raw"
    for i, r in enumerate(todo[:limit] if limit else todo):
        missing = [k for k in LAYERS if r["links"].get(k) is None]
        if missing:
            errors[r["id"]] = f"no link for layers {missing}"
            print("ERROR", r["id"], errors[r["id"]])
            continue
        try:
            urls = [r["links"][k] for k in LAYERS if not _crop_path(r["id"], k).exists()]
            files = earthaccess.download(urls, str(raw), show_progress=False)
            got = {Path(f).name for f in files}
            for k in LAYERS:
                if _crop_path(r["id"], k).exists():
                    continue
                name = r["links"][k].rsplit("/", 1)[-1]
                if name not in got or not (raw / name).exists():
                    raise RuntimeError(f"download of {name} failed")
                _crop_to_area(raw / name, _crop_path(r["id"], k))
                (raw / name).unlink()
            errors.pop(r["id"], None)
            print(f"[{i + 1}/{len(todo)}] {r['id']} ok")
        except Exception as e:  # report, never substitute
            errors[r["id"]] = repr(e)
            print("ERROR", r["id"], repr(e))
        errors_path.write_text(json.dumps(errors, indent=1))


# ---------------------------------------------------------------- ground on each scene grid
def _ground_on_grid(ref_path):
    """Height above low ground, raw elevation and cropland fraction resampled onto a scene crop's grid."""
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.warp import reproject
    from science.ground import cropland_on, read_dem
    from science.terrain import height_above_low_ground, smooth_dem

    key = None
    with rasterio.open(ref_path) as ref:
        key = f"{ref.crs.to_epsg()}_{ref.transform.c:.0f}_{ref.transform.f:.0f}_{ref.width}x{ref.height}"
        path = CACHE / "ground" / f"{key}.npz"
        if path.exists():
            z = np.load(path)
            return z["height"], z["elev"], z["crop"]
        w, s, e, n = area_bounds()
        pad = 0.02   # degrees, so the 500 m low-ground search is not cut at the area edge
        dem, tr = read_dem((w - pad, s - pad, e + pad, n + pad))
        dem = smooth_dem(dem)
        hgt = height_above_low_ground(dem, TERRAIN_RADIUS_M)
        crop30 = cropland_on(dem.shape, tr, f"wo04_area_{AREA_KM:g}km")
        out = {}
        for name, arr, how in (("height", hgt, Resampling.average), ("elev", dem, Resampling.average),
                               ("crop", crop30, Resampling.average)):
            dst = np.full((ref.height, ref.width), np.nan, dtype="float64")
            reproject(arr.astype("float64"), dst, src_transform=tr, src_crs="EPSG:4326", src_nodata=np.nan,
                      dst_transform=ref.transform, dst_crs=ref.crs, dst_nodata=np.nan, resampling=how)
            out[name] = dst
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, **out)
    return out["height"], out["elev"], out["crop"]


def _read(gid, layer):
    import rasterio
    with rasterio.open(_crop_path(gid, layer)) as src:
        a = src.read(1).astype("float64")
        if src.nodata is not None and layer == "LST":
            a[a == src.nodata] = np.nan
    return a


def _scene(gid):
    lst = _read(gid, "LST")
    lst[(lst < 150) | (lst > 400)] = np.nan          # outside any physical LST in kelvin
    mask = clear_mask(lst, _read(gid, "cloud"), _read(gid, "water"), _read(gid, "QC"))
    height, elev, crop = _ground_on_grid(_crop_path(gid, "LST"))
    cropland = np.nan_to_num(crop) > CROP_MIN_FRAC
    return lst, mask, height, elev, cropland


# ---------------------------------------------------------------- screen and split
def stage_screen():
    rows = [r for r in stage_search() if r["keep"]]
    have = [r for r in rows if all(_crop_path(r["id"], k).exists() for k in LAYERS)]
    scenes = []
    for r in have:
        lst, mask, height, elev, cropland = _scene(r["id"])
        n_crop = int(cropland.sum())
        n_clear = int((mask & cropland).sum())
        scenes.append(dict(id=r["id"], begin_utc=r["begin_utc"], ist_hour=r["ist_hour"], night=r["night"],
                           cropland_px=n_crop, clear_px=n_clear,
                           clear_share=round(n_clear / n_crop, 4) if n_crop else 0.0))
    # Several granules can cover one overpass: reprocessed copies (_01, _02) and adjacent scene
    # chunks of the same orbit. Keep the one with the most clear cropland pixels per orbit.
    def orbit(s):
        return s["id"].split("_")[3]
    best = {}
    for s in scenes:
        k = orbit(s)
        if k not in best or s["clear_px"] > best[k]["clear_px"]:
            best[k] = s
    for s in scenes:
        s["duplicate_overpass"] = best[orbit(s)] is not s
        s["kept"] = (not s["duplicate_overpass"]) and s["clear_share"] >= MIN_CLEAR_SHARE
    split_path = VILLAGE / "satellite_split.json"
    kept_nights = sorted({s["night"] for s in scenes if s["kept"]})
    if split_path.exists():
        split = json.loads(split_path.read_text())["split"]
        new = [n for n in kept_nights if n not in split]
        if new:
            raise RuntimeError(f"split is frozen but new clear nights appeared: {new}. Delete the split "
                               f"file only if no score has been looked at.")
    else:
        split = split_nights(kept_nights)
        split_path.write_text(json.dumps(dict(
            rule="distinct clear nights sorted by date, alternating tune, test, tune, ...; "
                 "made before any score was computed", split=split), indent=1))
    for s in scenes:
        s["set"] = split.get(s["night"], "") if s["kept"] else ""
    fetch_err = CACHE / "fetch_errors.json"
    errs = json.loads(fetch_err.read_text()) if fetch_err.exists() else {}
    _write_scene_list(scenes, rows, errs)
    k = [s for s in scenes if s["kept"]]
    print(f"granules listed {len(rows)}, cropped {len(have)}, download errors {len(errs)}, "
          f"duplicate overpasses {sum(s['duplicate_overpass'] for s in scenes)}, "
          f"below {MIN_CLEAR_SHARE:.0%} clear {sum((not s['kept']) and not s['duplicate_overpass'] for s in scenes)}, "
          f"kept {len(k)} scenes on {len(kept_nights)} nights "
          f"(tune {sum(v == 'tune' for v in split.values())}, test {sum(v == 'test' for v in split.values())})")


def _write_scene_list(scenes, rows, errs):
    import csv
    path = VILLAGE / "satellite_scenes.csv"
    cols = ["id", "begin_utc", "ist_hour", "night", "cropland_px", "clear_px", "clear_share",
            "duplicate_overpass", "kept", "set", "note"]
    done = {s["id"] for s in scenes}
    with open(path, "w", newline="") as f:
        wr = csv.DictWriter(f, cols)
        wr.writeheader()
        for s in sorted(scenes, key=lambda s: s["begin_utc"]):
            note = ("duplicate tile of the same overpass" if s["duplicate_overpass"]
                    else "" if s["kept"] else f"under {MIN_CLEAR_SHARE:.0%} of cropland clear")
            wr.writerow({**{c: s.get(c, "") for c in cols}, "note": note})
        for r in rows:
            if r["id"] not in done:
                wr.writerow(dict(id=r["id"], begin_utc=r["begin_utc"], ist_hour=r["ist_hour"], night=r["night"],
                                 kept=False, note="not downloaded: " + errs.get(r["id"], "fetch not run")))


# ---------------------------------------------------------------- forecast at overpass
def _forecast_season(start, end):
    import requests
    path = ROOT / "data" / "cache" / "openmeteo" / f"wo04_{CENTRE[0]:.4f}_{CENTRE[1]:.4f}_{start}_{end}.json"
    if path.exists():
        return json.loads(path.read_text())
    from science.forecast import URLS, VARS, _get
    text = _get(URLS["replay"], dict(latitude=CENTRE[0], longitude=CENTRE[1], start_date=start, end_date=end,
                                     hourly=",".join(VARS), wind_speed_unit="ms", timezone="Asia/Kolkata"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return json.loads(text)


def _season(night):
    d = date.fromisoformat(night)
    y = d.year if d.month == 12 else d.year - 1
    end = min(date(y + 1, 3, 1), date.today())    # the archive refuses dates in the future
    return f"{y}-12-01", end.isoformat()


def stage_forecast():
    import csv
    from science.frost import stability
    with open(VILLAGE / "satellite_scenes.csv") as f:
        scenes = [s for s in csv.DictReader(f) if s["kept"] == "True"]
    out, errors = [], []
    for s in scenes:
        start, end = _season(s["night"])
        try:
            om = _forecast_season(start, end)
        except Exception as e:   # report, never substitute
            errors.append(f"{s['id']}: {e!r}")
            continue
        h = om["hourly"]
        from datetime import datetime
        t_local = datetime.fromisoformat(s["begin_utc"].replace("Z", "+00:00")) + timedelta(hours=5, minutes=30)
        t0 = t_local.replace(minute=0, second=0, microsecond=0, tzinfo=None)
        frac = (t_local.replace(tzinfo=None) - t0).total_seconds() / 3600
        keys = [t0.strftime("%Y-%m-%dT%H:%M"), (t0 + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M")]
        try:
            i0, i1 = h["time"].index(keys[0]), h["time"].index(keys[1])
            vals = {v: [h[v][i0], h[v][i1]] for v in ("temperature_2m", "cloud_cover", "wind_speed_10m")}
            if any(x is None for pair in vals.values() for x in pair):
                raise ValueError("forecast value missing at overpass hour")
        except ValueError as e:
            errors.append(f"{s['id']}: {e!r}")
            continue
        lerp = {v: a + frac * (b - a) for v, (a, b) in vals.items()}
        stab = float(stability(lerp["cloud_cover"], lerp["wind_speed_10m"], True))
        out.append(dict(id=s["id"], t2m_c=round(lerp["temperature_2m"], 3), cloud_pct=round(lerp["cloud_cover"], 1),
                        wind_ms=round(lerp["wind_speed_10m"], 3), stability=round(stab, 4),
                        om_grid=[om.get("latitude"), om.get("longitude"), om.get("elevation")]))
    (VILLAGE / "satellite_forecast.json").write_text(json.dumps(dict(scenes=out, errors=errors), indent=1))
    print(f"forecast for {len(out)} of {len(scenes)} kept scenes; errors {len(errors)}")
    for e in errors:
        print("ERROR", e)


# ---------------------------------------------------------------- score
def stage_score():
    import csv
    with open(VILLAGE / "satellite_scenes.csv") as f:
        scenes = [s for s in csv.DictReader(f) if s["kept"] == "True"]
    fc = {r["id"]: r for r in json.loads((VILLAGE / "satellite_forecast.json").read_text())["scenes"]}
    scenes = [s for s in scenes if s["id"] in fc]

    def pixels(s):
        lst, mask, height, elev, cropland = _scene(s["id"])
        ok = mask & cropland & np.isfinite(height) & np.isfinite(elev)
        return lst[ok] - 273.15, height[ok], elev[ok]

    # 1. tune on tune nights only
    tune = []
    for s in scenes:
        if s["set"] == "tune":
            obs, h, _ = pixels(s)
            tune.append((h, obs, fc[s["id"]]["stability"]))
    amp, h0, tune_rmse = fit_pooling(tune, H0_GRID) if tune else (float("nan"), float("nan"), float("nan"))
    print(f"tuned on {len(tune)} scenes: amp {amp:.3f} C, h0 {h0:g} m, rmse {tune_rmse:.3f} C")

    # 2. score every kept scene; only test scenes count as proof
    rows = []
    for s in scenes:
        obs, h, elev = pixels(s)
        f = fc[s["id"]]
        stab = f["stability"]
        model = f["t2m_c"] + pooling_anomaly(h, stab, amp, h0)
        default = f["t2m_c"] + pooling_anomaly(h, stab, 3.0, 15.0)
        uniform = np.full_like(obs, f["t2m_c"])
        anom = obs - obs.mean()
        med = float(np.median(obs))
        rows.append(dict(
            id=s["id"], night=s["night"], set=s["set"], ist_hour=float(s["ist_hour"]), n_px=int(obs.size),
            stability=stab, t2m_c=f["t2m_c"], lst_median_c=round(med, 3), lst_iqr_c=round(float(np.subtract(*np.percentile(obs, [75, 25]))), 3),
            offset_c=round(f["t2m_c"] - med, 3),
            rho_model=spearman(model, obs), rho_height=spearman(h, obs), rho_elev=spearman(elev, obs),
            rho_uniform=spearman(uniform, obs),
            cold_model=coldest_overlap(model, obs), cold_elev=coldest_overlap(elev, obs),
            cold_uniform=coldest_overlap(uniform, obs),
            rmse_model=float(np.sqrt(np.mean((anom - pooling_anomaly(h, stab, amp, h0)) ** 2))),
            rmse_default=float(np.sqrt(np.mean((anom - pooling_anomaly(h, stab, 3.0, 15.0)) ** 2))),
            rmse_uniform=float(np.sqrt(np.mean(anom ** 2))),
        ))
    result = dict(area_km=AREA_KM, min_clear_share=MIN_CLEAR_SHARE, tuned=dict(amp_c=amp, h0_m=h0, tune_rmse_c=tune_rmse,
                  tune_scenes=len(tune), h0_grid=H0_GRID), scenes=rows)
    result["test_summary"] = _summary([r for r in rows if r["set"] == "test"])
    result["tune_summary"] = _summary([r for r in rows if r["set"] == "tune"])
    result["offset"] = _offset_table(rows)
    (VILLAGE / "satellite_scores.json").write_text(json.dumps(result, indent=1, default=_nan_none))
    _chart(rows, amp, h0)
    print(json.dumps(dict(test=result["test_summary"], tune=result["tune_summary"]), indent=1, default=_nan_none))
    print(json.dumps(result["offset"], indent=1, default=_nan_none))


def _nan_none(x):
    return None


def _summary(rows):
    def med(k):
        v = [r[k] for r in rows if r[k] is not None and not (isinstance(r[k], float) and math.isnan(r[k]))]
        return dict(median=round(float(np.median(v)), 3), n=len(v), positive=sum(x > 0 for x in v)) if v else None
    out = {k: med(k) for k in ("rho_model", "rho_elev", "cold_model", "cold_elev",
                               "rmse_model", "rmse_default", "rmse_uniform")}
    out["rho_uniform"] = "undefined (prediction is constant)"
    out["cold_uniform"] = "undefined (no coldest set); a random pick scores 0.20 on average"
    out["n_scenes"] = len(rows)
    out["n_nights"] = len({r["night"] for r in rows})
    return out


def _stats(v):
    v = np.asarray(v, float)
    if v.size == 0:
        return dict(n=0)
    q1, q3 = np.percentile(v, [25, 75])
    return dict(n=int(v.size), median=round(float(np.median(v)), 2), q1=round(float(q1), 2), q3=round(float(q3), 2),
                min=round(float(v.min()), 2), max=round(float(v.max()), 2))


def _offset_table(rows):
    def group(sel):
        off = [r["offset_c"] for r in sel]
        ratio = [r["offset_c"] / r["stability"] for r in sel if r["stability"] > STAB_MIN_FOR_RATIO]
        return dict(offset_c=_stats(off), offset_over_stability_c=_stats(ratio))
    late = [r for r in rows if 4.0 <= r["ist_hour"] <= NIGHT_END_H]
    early = [r for r in rows if r["ist_hour"] >= NIGHT_START_H or r["ist_hour"] < 1.0]
    mid = [r for r in rows if 1.0 <= r["ist_hour"] < 4.0]
    return dict(all=group(rows), near_07_h04_07=group(late), near_22_h22_01=group(early), middle_h01_04=group(mid))


def _chart(rows, amp, h0):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    test = sorted([r for r in rows if r["set"] == "test"], key=lambda r: r["night"])
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    x = np.arange(len(test))
    ax = axes[0]
    ax.axhline(0, color="grey", lw=0.8)
    ax.plot(x, [r["rho_model"] for r in test], "o", color="tab:blue", label="Paala model (height above low ground)")
    ax.plot(x, [r["rho_elev"] for r in test], "s", mfc="none", color="tab:orange", label="Raw elevation")
    ax.set_xticks(x, [f"{r['night']}\n{r['ist_hour']:.1f}h" for r in test], rotation=90, fontsize=6)
    ax.set_ylabel("Spearman correlation with satellite surface temp")
    ax.set_title("Test nights: rank correlation\n(uniform forecast: undefined)")
    ax.set_ylim(-1, 1)
    ax.legend(fontsize=8)
    ax = axes[1]
    ax.axhline(0.2, color="grey", ls="--", lw=1, label="Chance (20%)")
    ax.plot(x, [r["cold_model"] for r in test], "o", color="tab:blue", label="Paala model")
    ax.plot(x, [r["cold_elev"] for r in test], "s", mfc="none", color="tab:orange", label="Raw elevation")
    ax.set_xticks(x, [f"{r['night']}\n{r['ist_hour']:.1f}h" for r in test], rotation=90, fontsize=6)
    ax.set_ylabel("Share of satellite-coldest 20% also predicted coldest")
    ax.set_title("Test nights: coldest-20% overlap\n(uniform forecast: undefined, random = 20%)")
    ax.set_ylim(0, 1)
    ax.legend(fontsize=8)
    fig.suptitle(f"ECOSTRESS LST vs Paala pattern, Kotputli {AREA_KM:g} x {AREA_KM:g} km cropland, held-out nights "
                 f"(tuned amp {amp:.2f} C, h0 {h0:g} m). Surface temp, not air temp.", fontsize=9)
    fig.tight_layout()
    fig.savefig(VILLAGE / "satellite_proof.png", dpi=130)
    plt.close(fig)


def stage_table():
    """Print the per-scene scores as a markdown table (for the report)."""
    d = json.loads((VILLAGE / "satellite_scores.json").read_text())

    def f(x, p=2):
        return "undef" if x is None else f"{x:.{p}f}"
    print("| Night | Set | IST | Pixels | Stability | t2m °C | LST median °C | Offset °C | "
          "ρ model | ρ elevation | Cold20 model | Cold20 elevation |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in sorted(d["scenes"], key=lambda r: r["night"]):
        print(f"| {r['night']} | {r['set']} | {r['ist_hour']:.2f} | {r['n_px']} | {f(r['stability'])} | "
              f"{f(r['t2m_c'], 1)} | {f(r['lst_median_c'], 1)} | {f(r['offset_c'])} | {f(r['rho_model'])} | "
              f"{f(r['rho_elev'])} | {f(r['cold_model'])} | {f(r['cold_elev'])} |")


if __name__ == "__main__":
    stage = sys.argv[1] if len(sys.argv) > 1 else "search"
    arg = int(sys.argv[2]) if len(sys.argv) > 2 else None
    {"search": stage_search, "fetch": lambda: stage_fetch(arg), "screen": stage_screen,
     "forecast": stage_forecast, "score": stage_score, "table": stage_table}[stage]()
