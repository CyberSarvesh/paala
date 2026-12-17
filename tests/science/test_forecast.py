import json

import pytest
import requests

from science import forecast


def fake_payload(night="2023-01-15"):
    """Two days of hourly data, as Open-Meteo returns for start_date=night, end_date=night+1."""
    from datetime import date, timedelta
    d0 = date.fromisoformat(night)
    times = [f"{(d0 + timedelta(days=k)).isoformat()}T{h:02d}:00" for k in (0, 1) for h in range(24)]
    n = len(times)
    return {"latitude": 27.7, "longitude": 76.2, "elevation": 300.0,
            "hourly": {"time": times,
                       "temperature_2m": [float(i % 24) for i in range(n)],
                       "dew_point_2m": [0.0] * n,
                       "cloud_cover": [0] * n,
                       "wind_speed_10m": [1.0] * n}}


class Resp:
    def __init__(self, status, text):
        self.status_code, self.text = status, text

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}")


def test_fetch_returns_13_night_hours_and_saves_raw(tmp_path, monkeypatch):
    monkeypatch.setattr(forecast, "CACHE", tmp_path)
    payload = fake_payload()
    calls = []

    def get(url, params, timeout):
        calls.append((url, params))
        return Resp(200, json.dumps(payload))

    monkeypatch.setattr(forecast.requests, "get", get)
    df = forecast.fetch(27.7, 76.2, "2023-01-15", "replay")
    assert len(df) == 13
    assert df["time"].iloc[0] == "2023-01-15T18:00" and df["time"].iloc[-1] == "2023-01-16T06:00"
    assert list(df.columns[:5]) == ["time", "temperature_2m", "dew_point_2m", "cloud_cover", "wind_speed_10m"]
    url, params = calls[0]
    assert url == forecast.URLS["replay"]
    assert params["wind_speed_unit"] == "ms" and params["timezone"] == "Asia/Kolkata"
    saved = list(tmp_path.glob("*.json"))
    assert len(saved) == 1 and json.loads(saved[0].read_text()) == payload


def test_fetch_retries_then_succeeds(tmp_path, monkeypatch):
    monkeypatch.setattr(forecast, "CACHE", tmp_path)
    monkeypatch.setattr(forecast, "RETRY_WAIT_S", 0)
    seq = [requests.ConnectionError("reset"), Resp(503, ""), Resp(200, json.dumps(fake_payload()))]

    def get(url, params, timeout):
        r = seq.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    monkeypatch.setattr(forecast.requests, "get", get)
    assert len(forecast.fetch(27.7, 76.2, "2023-01-15", "replay")) == 13


def test_fetch_never_substitutes(tmp_path, monkeypatch):
    monkeypatch.setattr(forecast, "CACHE", tmp_path)
    monkeypatch.setattr(forecast, "RETRY_WAIT_S", 0)

    def get(url, params, timeout):
        raise requests.ConnectionError("reset")

    monkeypatch.setattr(forecast.requests, "get", get)
    with pytest.raises(forecast.ForecastError):
        forecast.fetch(27.7, 76.2, "2023-01-15", "replay")
    assert list(tmp_path.glob("*.json")) == []


def test_fetch_rejects_missing_hours(tmp_path, monkeypatch):
    monkeypatch.setattr(forecast, "CACHE", tmp_path)
    payload = fake_payload()
    payload["hourly"]["temperature_2m"][20] = None   # 20:00 on the night
    monkeypatch.setattr(forecast.requests, "get", lambda url, params, timeout: Resp(200, json.dumps(payload)))
    with pytest.raises(forecast.ForecastError):
        forecast.fetch(27.7, 76.2, "2023-01-15", "replay")


def test_bad_mode():
    with pytest.raises(ValueError):
        forecast.fetch(27.7, 76.2, "2023-01-15", "tomorrow")
