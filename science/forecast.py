"""Hourly Open-Meteo forecast for one night, 18:00 to 06:00 local (13 hours).

Every raw response is saved in data/cache/openmeteo/ before it is checked.
Connection resets and 5xx answers are retried. If every attempt fails, ForecastError is raised;
no data is ever substituted.
"""
import json
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data" / "cache" / "openmeteo"

URLS = {"live": "https://api.open-meteo.com/v1/forecast",
        "replay": "https://historical-forecast-api.open-meteo.com/v1/forecast"}
VARS = ["temperature_2m", "dew_point_2m", "cloud_cover", "wind_speed_10m"]
START_HOUR = 18       # config/assumptions.yaml forecast.start_hour
HOURS = 13            # forecast.hours
RETRIES = 6           # forecast.retries
RETRY_WAIT_S = 5      # forecast.retry_wait_s, doubled after each failure
TIMEOUT_S = 60


class ForecastError(RuntimeError):
    pass


def _get(url, params):
    errors = []
    wait = RETRY_WAIT_S
    for attempt in range(1, RETRIES + 1):
        try:
            r = requests.get(url, params=params, timeout=TIMEOUT_S)
            if r.status_code >= 500 or r.status_code == 429:
                raise requests.HTTPError(f"HTTP {r.status_code}")
            if r.status_code >= 400:   # bad request: retrying will not help
                raise ForecastError(f"{url} HTTP {r.status_code}: {r.text[:300]}")
            return r.text
        except (requests.ConnectionError, requests.Timeout, requests.HTTPError) as e:
            errors.append(f"attempt {attempt}: {e!r}")
            if attempt < RETRIES:
                time.sleep(wait)
                wait *= 2
    raise ForecastError(f"{url} failed {RETRIES} times: " + "; ".join(errors))


def _cache_path(lat, lon, night, mode):
    stamp = "" if mode == "replay" else "_fetched" + datetime.now().strftime("%Y%m%dT%H%M%S")
    return CACHE / f"wo02_{mode}_{lat:.4f}_{lon:.4f}_{night}{stamp}.json"


def night_hours(night):
    d0 = date.fromisoformat(night)
    return [(datetime(d0.year, d0.month, d0.day, START_HOUR) + timedelta(hours=k)).strftime("%Y-%m-%dT%H:%M")
            for k in range(HOURS)]


def fetch(lat, lon, night, mode):
    """DataFrame with one row per hour from 18:00 on `night` to 06:00 next morning.

    Replay responses are reused from the cache (the archive does not change).
    Live responses are always fetched fresh and saved with a timestamp.
    """
    if mode not in URLS:
        raise ValueError(f"mode must be 'live' or 'replay', not {mode!r}")
    nxt = (date.fromisoformat(night) + timedelta(days=1)).isoformat()
    path = _cache_path(lat, lon, night, mode)
    if mode == "replay" and path.exists():
        text = path.read_text(encoding="utf-8")
    else:
        params = dict(latitude=lat, longitude=lon, start_date=night, end_date=nxt,
                      hourly=",".join(VARS), wind_speed_unit="ms", timezone="Asia/Kolkata")
        text = _get(URLS[mode], params)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return _night_frame(json.loads(text), night, path)


def _night_frame(payload, night, path):
    h = payload.get("hourly") or {}
    df = pd.DataFrame({k: h.get(k) for k in ["time"] + VARS})
    want = night_hours(night)
    df = df[df["time"].isin(want)].reset_index(drop=True)
    if df["time"].tolist() != want or df[VARS].isna().any().any():
        raise ForecastError(f"{path.name}: expected {HOURS} complete hours for night {night}, "
                            f"got {len(df)} rows, missing values: {int(df[VARS].isna().sum().sum())}")
    df["hour"] = df["time"].str[11:13].astype(int)
    df.attrs.update(source=str(path), grid_lat=payload.get("latitude"),
                    grid_lon=payload.get("longitude"), grid_elev_m=payload.get("elevation"))
    return df
