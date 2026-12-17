"""Station minimums for the January 2023 frost week, against the archived forecast.

  .venv/Scripts/python -m science.stations fetch    # download SYNOP and forecasts (cached)
  .venv/Scripts/python -m science.stations fit      # bias from training nights only, writes station_bias.json
  .venv/Scripts/python -m science.stations test     # score the frost week once, with the frozen bias

The archived forecast is Open-Meteo's historical-forecast series, which stitches the first hours of
successive model runs. It is not the forecast as it was read on the evening before.
"""
import json
import math
import re
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests

from planner.config import get

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data" / "cache" / "stations"
VILLAGE = ROOT / "data" / "village"
FORECAST_URL = "https://historical-forecast-api.open-meteo.com/v1/forecast"


def parse_minima(text):
    """{evening date: night minimum} from raw SYNOP lines (03 UTC report, section 333, group 2snTTT)."""
    out = {}
    for line in text.splitlines():
        parts = line.split(",", 6)
        if len(parts) != 7 or parts[4] != "03" or " 333 " not in parts[6]:
            continue
        section = re.split(r" (?:444|555)\b", parts[6].split(" 333 ", 1)[1])[0]
        m = re.search(r"(?:^|\s)2([01])(\d{3})(?=[\s=]|$)", section)
        if not m:
            continue
        morning = date(int(parts[1]), int(parts[2]), int(parts[3]))
        out[(morning - timedelta(days=1)).isoformat()] = (-1 if m[1] == "1" else 1) * int(m[2]) / 10
    return out


def pooled_bias(obs, forecast, nights):
    """(mean of observed - forecast, count) over (station, night) keys whose night is in `nights`."""
    diffs = [obs[k] - forecast[k] for k in obs if k[1] in nights and k in forecast]
    return sum(diffs) / len(diffs), len(diffs)


def score(observed, predicted, threshold):
    out = dict(hits=0, misses=0, false_alarms=0, correct_quiet=0)
    for o, p in zip(observed, predicted):
        key = ("hits" if p <= threshold else "misses") if o <= threshold else \
              ("false_alarms" if p <= threshold else "correct_quiet")
        out[key] += 1
    return out


def nights_between(first, last):
    d, end = date.fromisoformat(first), date.fromisoformat(last)
    while d <= end:
        yield d.isoformat()
        d += timedelta(days=1)


def periods():
    """Date spans to download: the training periods, the last one stretched over the test week."""
    a, b = get("stations", "train_periods")
    return [tuple(a), (b[0], get("stations", "test_nights")[-1])]


def _km(lat, lon):
    la0, lo0 = get("forecast", "point")
    a = math.sin(math.radians(lat - la0) / 2) ** 2 + math.cos(math.radians(lat)) * math.cos(
        math.radians(la0)) * math.sin(math.radians(lon - lo0) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(a))


def _synop_params(wmo, first, last):
    return dict(block=wmo, begin=first.replace("-", "") + "0000",
                end=(date.fromisoformat(last) + timedelta(days=1)).strftime("%Y%m%d") + "0600")


def _download(url, params, path):
    if path.exists():
        return path.read_text(encoding="utf-8")
    r = requests.get(url, params=params, timeout=120)
    r.raise_for_status()
    if "Status: 501" in r.text or "quota" in r.text[:300].lower():
        raise RuntimeError(f"{url} refused: {r.text[:200]}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(r.text, encoding="utf-8")
    print(f"downloaded {path.name} ({len(r.content)} bytes) from {r.url}")
    time.sleep(20)
    return r.text


def load():
    """(observed, forecast) keyed by (station name, evening date), and a source URL per key."""
    h0, h1 = get("stations", "forecast_hours")
    obs, fc, src = {}, {}, {}
    for s in get("stations", "list"):
        for first, last in periods():
            params = _synop_params(s["wmo"], first, last)
            text = _download(get("stations", "synop_url"), params, CACHE / f"synop_{s['wmo']}_{first}_{last}.csv")
            url = requests.Request("GET", get("stations", "synop_url"), params=params).prepare().url
            wanted = set(nights_between(first, last))
            for night, t in parse_minima(text).items():
                if night in wanted:
                    obs[s["name"], night] = t
                    src[s["name"], night] = url
            end = (date.fromisoformat(last) + timedelta(days=1)).isoformat()
            payload = json.loads(_download(
                FORECAST_URL, dict(latitude=s["lat"], longitude=s["lon"], start_date=first, end_date=end,
                                   hourly="temperature_2m", timezone="Asia/Kolkata"),
                CACHE / f"forecast_{s['wmo']}_{first}_{last}.json"))
            hourly = dict(zip(payload["hourly"]["time"], payload["hourly"]["temperature_2m"]))
            for night in wanted:
                nxt = (date.fromisoformat(night) + timedelta(days=1)).isoformat()
                stamps = [f"{night}T{h:02d}:00" for h in range(h0, 24)] + [f"{nxt}T{h:02d}:00" for h in range(h1 + 1)]
                vals = [hourly.get(t) for t in stamps]
                if all(v is not None for v in vals):
                    fc[s["name"], night] = min(vals)
    return obs, fc, src


def fit():
    obs, fc, _ = load()
    train = {n for a, b in get("stations", "train_periods") for n in nights_between(a, b)}
    bias, n = pooled_bias(obs, fc, train)
    per = {s["name"]: pooled_bias({k: v for k, v in obs.items() if k[0] == s["name"]}, fc, train)
           for s in get("stations", "list")}
    out = dict(bias_c=round(bias, 3), station_nights=n, last_training_night=max(k[1] for k in obs if k[1] in train),
               per_station={k: dict(bias_c=round(v[0], 3), nights=v[1]) for k, v in per.items()})
    (VILLAGE / "station_bias.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))


def test():
    obs, fc, src = load()
    bias = json.loads((VILLAGE / "station_bias.json").read_text(encoding="utf-8"))["bias_c"]
    rows = []
    for night in get("stations", "test_nights"):
        for s in get("stations", "list"):
            k = (s["name"], night)
            rows.append(dict(night=night, station=s["name"], wmo=s["wmo"], km=round(_km(s["lat"], s["lon"])),
                             station_min_c=obs.get(k), forecast_min_c=fc.get(k),
                             corrected_min_c=None if k not in fc else round(fc[k] + bias, 1), source=src.get(k, "")))
    tab = pd.DataFrame(rows)
    tab.to_csv(VILLAGE / "station_frost_week.csv", index=False)
    print(tab.drop(columns="source").to_string(index=False))
    both = tab.dropna(subset=["station_min_c", "forecast_min_c"])
    result = dict(bias_c=bias, station_nights=len(both), missing=len(tab) - len(both),
                  mean_error_raw_c=round(float((both.forecast_min_c - both.station_min_c).mean()), 2),
                  mean_abs_error_raw_c=round(float((both.forecast_min_c - both.station_min_c).abs().mean()), 2),
                  mean_abs_error_corrected_c=round(float((both.corrected_min_c - both.station_min_c).abs().mean()), 2))
    for name in ("air_frost_c", "ground_frost_risk_c"):
        t = get("stations", name)
        result[name] = dict(threshold_c=t, raw=score(both.station_min_c, both.forecast_min_c, t),
                            corrected=score(both.station_min_c, both.corrected_min_c, t))
    (VILLAGE / "station_scores.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    {"fetch": lambda: print(f"observed {len(load()[0])} station-nights"), "fit": fit, "test": test}[sys.argv[1]]()
