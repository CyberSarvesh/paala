"""Open-Meteo hourly forecast for one night, 18:00 to 06:00 (13 hours), inside a Lambda.

Same URLs, variables and units as science/forecast.py. That module needs pandas and writes to a
local cache, which a Lambda cannot keep, so the raw answer goes to S3 here instead.
Nothing is ever substituted: a failed or incomplete answer raises.
"""
import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta

from planner import config

URLS = {"live": "https://api.open-meteo.com/v1/forecast",
        "replay": "https://historical-forecast-api.open-meteo.com/v1/forecast"}
VARS = ["temperature_2m", "dew_point_2m", "cloud_cover", "wind_speed_10m"]
START_HOUR = config.get("forecast", "start_hour")
HOURS = config.get("forecast", "hours")
TIMEOUT_S = config.get("backend", "forecast_timeout_s")


class ForecastUnavailable(RuntimeError):
    """Network failure, timeout, 429 or 5xx. Worth retrying."""


class ForecastInvalid(RuntimeError):
    """A 4xx answer or missing hours. Retrying will not help."""


def night_hours(night):
    d0 = date.fromisoformat(night)
    start = datetime(d0.year, d0.month, d0.day, START_HOUR)
    return [(start + timedelta(hours=k)).strftime("%Y-%m-%dT%H:%M") for k in range(HOURS)]


def url_for(lat, lon, night, mode):
    if mode not in URLS:
        raise ValueError(f"mode must be 'live' or 'replay', not {mode!r}")
    nxt = (date.fromisoformat(night) + timedelta(days=1)).isoformat()
    params = dict(latitude=lat, longitude=lon, start_date=night, end_date=nxt, hourly=",".join(VARS),
                  wind_speed_unit="ms", timezone="Asia/Kolkata")
    return URLS[mode] + "?" + urllib.parse.urlencode(params)


def download(url, opener=urllib.request.urlopen):
    req = urllib.request.Request(url, headers={"User-Agent": "paala-backend"})
    try:
        with opener(req, timeout=TIMEOUT_S) as r:
            return r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        if e.code == 429 or e.code >= 500:
            raise ForecastUnavailable(f"Open-Meteo HTTP {e.code}") from e
        raise ForecastInvalid(f"Open-Meteo HTTP {e.code}") from e
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        raise ForecastUnavailable(f"Open-Meteo unreachable: {e}") from e


def night_series(text, night):
    """{"time": [13], var: [13] ...} for the night, or ForecastInvalid."""
    try:
        hourly = json.loads(text)["hourly"]
        index = {t: i for i, t in enumerate(hourly["time"])}
        want = night_hours(night)
        out = {"time": want}
        for v in VARS:
            out[v] = [hourly[v][index[t]] for t in want]
    except (ValueError, KeyError, TypeError, IndexError) as e:
        raise ForecastInvalid(f"Open-Meteo answer for {night} is missing data: {e!r}") from e
    missing = sum(x is None for v in VARS for x in out[v])
    if missing:
        raise ForecastInvalid(f"Open-Meteo answer for {night} has {missing} missing values")
    return out
