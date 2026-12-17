"""WO-02: 24-field frost tables for tonight (live) and the January 2023 replay nights.

Run:  .venv/Scripts/python -m science.tables [--live-night YYYY-MM-DD]

Forecast point: centre of the chosen Kotputli box (data/village/candidates.json).
Writes data/village/frost_<night>.csv (one row per field per ground offset) and
data/village/frost_summary.json. A night whose forecast cannot be downloaded is reported
as an error and gets no table.
"""
import argparse
import json
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

from planner.benefit import p_damage
from planner.config import get, tcrit_for
from science.forecast import ForecastError, fetch
from science.frost import field_temps, pooling_weight, stability
from science.ground import VILLAGE

VILLAGE_NAME = "Kotputli"
REPLAY_NIGHTS = ["2023-01-14", "2023-01-15", "2023-01-16", "2023-01-17", "2023-01-18"]
OFFSETS_C = [0.0, 2.0, 4.0, 6.0]   # config/assumptions.yaml frost.ground_offset_sweep_c
IST = timezone(timedelta(hours=5, minutes=30))


def is_night(hours):
    """18:00 to 06:00 counts as night (config frost.night_hours)."""
    h = np.asarray(hours)
    return (h >= 18) | (h <= 6)


def load_fields():
    fc = json.loads((VILLAGE / "fields.geojson").read_text(encoding="utf-8"))
    return pd.DataFrame([f["properties"] for f in fc["features"]])


def night_table(fields, fc_df, night, mode):
    stab = stability(fc_df["cloud_cover"], fc_df["wind_speed_10m"], is_night(fc_df["hour"]))
    w = pooling_weight(fields["height_m"])
    hours = [t[11:16] for t in fc_df["time"]]
    safe_p = get("damage", "safe_below_p")
    rows = []
    for off in OFFSETS_C:
        T = field_temps(fc_df["temperature_2m"], stab, w, ground_offset=off)   # hours x fields
        for j, f in fields.iterrows():
            tmin = float(T[:, j].min())
            p = p_damage(tmin, tcrit_for(f["crop"]))
            row = dict(night=night, mode=mode, ground_offset_c=off, field_id=f["field_id"],
                       farmer=f["farmer"], crop=f["crop"], height_m=f["height_m"],
                       pooling_weight=round(float(w[j]), 4))
            row.update({h: round(float(v), 2) for h, v in zip(hours, T[:, j])})
            row.update(tmin_c=round(tmin, 2), p_damage=round(p, 3),
                       status="SAFE" if p < safe_p else "AT_RISK")
            rows.append(row)
    tab = pd.DataFrame(rows)
    summ = dict(night=night, mode=mode, source=fc_df.attrs["source"],
                grid=[fc_df.attrs["grid_lat"], fc_df.attrs["grid_lon"], fc_df.attrs["grid_elev_m"]],
                forecast_tmin_c=float(fc_df["temperature_2m"].min()),
                stability_mean=round(float(stab.mean()), 3),
                stability_at_tmin=round(float(stab[int(fc_df["temperature_2m"].values.argmin())]), 3),
                field_spread_c={str(o): round(float((g["tmin_c"].max() - g["tmin_c"].min())), 2)
                                for o, g in tab.groupby("ground_offset_c")},
                coldest_field_tmin_c={str(o): float(g["tmin_c"].min()) for o, g in tab.groupby("ground_offset_c")},
                non_safe={str(o): int((g["status"] != "SAFE").sum()) for o, g in tab.groupby("ground_offset_c")})
    return tab, summ


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--live-night", default=datetime.now(IST).date().isoformat())
    args = ap.parse_args()
    cand = json.loads((VILLAGE / "candidates.json").read_text())
    lat, lon = next(c for c in cand["candidates"] if c["name"] == VILLAGE_NAME)["centre"]
    fields = load_fields()
    if len(fields) != 24:
        raise SystemExit(f"expected 24 fields, found {len(fields)}")

    out, errors = [], []
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 30)
    for night, mode in [(args.live_night, "live")] + [(n, "replay") for n in REPLAY_NIGHTS]:
        try:
            fc_df = fetch(lat, lon, night, mode)
        except ForecastError as e:   # report, never substitute
            errors.append(f"{night} {mode}: {e}")
            print(f"\nERROR {night} {mode}: {e}")
            continue
        tab, summ = night_table(fields, fc_df, night, mode)
        tab.to_csv(VILLAGE / f"frost_{night}.csv", index=False)
        out.append(summ)
        print(f"\n=== {VILLAGE_NAME} night {night} ({mode.upper()}), forecast at {lat}, {lon}, "
              f"ground_offset 0 C ===")
        print(f"forecast tmin {summ['forecast_tmin_c']:+.1f} C, stability mean {summ['stability_mean']}, "
              f"source {fc_df.attrs['source'].split('data')[-1]}")
        t0 = tab[tab["ground_offset_c"] == 0.0]
        cols = ["field_id", "crop", "height_m"] + [c for c in t0.columns if c[2:3] == ":"] + \
               ["tmin_c", "p_damage", "status"]
        print(t0[cols].to_string(index=False))
        print("offset sweep (C): " + "  ".join(
            f"{o}: coldest {summ['coldest_field_tmin_c'][o]:+.2f}, non-SAFE {summ['non_safe'][o]}/24"
            for o in summ["non_safe"]))
    (VILLAGE / "frost_summary.json").write_text(json.dumps(
        dict(village=VILLAGE_NAME, forecast_point=[lat, lon], offsets_c=OFFSETS_C,
             nights=out, errors=errors), indent=1))
    print("\nnon-SAFE fields per night (of 24), by ground_offset_c:")
    print(f"{'night':<12}{'mode':<8}" + "".join(f"{o:>6}" for o in OFFSETS_C))
    for s in out:
        print(f"{s['night']:<12}{s['mode']:<8}" + "".join(f"{s['non_safe'][str(o)]:>6}" for o in OFFSETS_C))
    for e in errors:
        print("ERROR", e)


if __name__ == "__main__":
    main()
