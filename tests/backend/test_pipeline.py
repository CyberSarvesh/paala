"""Scheduled pipeline steps: fetch forecast, frost model, plan and publish, mark stale.

The Open-Meteo answers here are SYNTHETIC test inputs, built by arithmetic below. They are not
weather data and are never written outside the test.
"""
import io
import json
import urllib.error
from datetime import date, datetime, timedelta, timezone

import pytest

from paala_api import forecast, pipeline

IST = timezone(timedelta(hours=5, minutes=30))
NIGHT = "2026-12-17"
START = {"village_id": "kotputli", "mode": "live"}


def synthetic_payload(night=NIGHT, drop_hour=None):
    """Shaped like an Open-Meteo hourly answer for start_date=night, end_date=night+1."""
    d0 = date.fromisoformat(night)
    times, t2m = [], []
    for k in range(48):
        t = datetime(d0.year, d0.month, d0.day) + timedelta(hours=k)
        times.append(t.strftime("%Y-%m-%dT%H:%M"))
        t2m.append(round(12 - 0.5 * k, 1) if k < 36 else 10.0)
    hourly = {"time": times, "temperature_2m": t2m, "dew_point_2m": [0.0] * 48,
              "cloud_cover": [0] * 48, "wind_speed_10m": [0.5] * 48}
    if drop_hour is not None:
        hourly["temperature_2m"][drop_hour] = None
    return {"latitude": 27.68, "longitude": 76.23, "elevation": 400.0, "hourly": hourly}


class Response(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def opener_for(payload):
    seen = []

    def _open(req, timeout):
        seen.append(req.full_url)
        return Response(json.dumps(payload).encode())

    _open.seen = seen
    return _open


def failing_opener(req, timeout):
    raise urllib.error.URLError("connection reset")


class FakeS3:
    def __init__(self):
        self.objects = {}

    def put_object(self, Bucket, Key, Body, ContentType):
        self.objects[(Bucket, Key)] = Body


def at(hour, minute=0, night=NIGHT):
    d = date.fromisoformat(night)
    base = datetime(d.year, d.month, d.day, tzinfo=IST)
    return base + timedelta(hours=hour, minutes=minute)


def run_all(store, s3, opener, now):
    out = pipeline.run_fetch(dict(START), s3=s3, opener=opener, now=now, bucket="b")
    out = pipeline.run_frost(out, store=store)
    return pipeline.run_plan(out, store=store, now=now)


def test_fetch_asks_open_meteo_for_the_right_night_and_saves_the_raw_answer():
    s3 = FakeS3()
    op = opener_for(synthetic_payload())
    out = pipeline.run_fetch(dict(START), s3=s3, opener=op, now=at(15), bucket="b")
    url = op.seen[0]
    assert url.startswith("https://api.open-meteo.com/v1/forecast?")
    for part in ("start_date=2026-12-17", "end_date=2026-12-18", "wind_speed_unit=ms",
                 "timezone=Asia%2FKolkata", "temperature_2m", "cloud_cover", "wind_speed_10m"):
        assert part in url
    assert out["night"] == NIGHT
    assert out["hourly"]["time"][0] == "2026-12-17T18:00"
    assert out["hourly"]["time"][-1] == "2026-12-18T06:00"
    assert len(out["hourly"]["temperature_2m"]) == 13
    (bucket, key), = s3.objects
    assert bucket == "b" and key == out["forecast_key"]
    assert key.startswith("forecasts/kotputli/2026-12-17/")
    assert json.loads(s3.objects[(bucket, key)]) == synthetic_payload()


def test_replay_uses_the_historical_forecast_api():
    op = opener_for(synthetic_payload("2023-01-15"))
    out = pipeline.run_fetch({"village_id": "kotputli", "mode": "replay", "night": "2023-01-15"},
                             s3=FakeS3(), opener=op, now=at(15), bucket="b")
    assert op.seen[0].startswith("https://historical-forecast-api.open-meteo.com/v1/forecast?")
    assert out["night"] == "2023-01-15"


def test_missing_hour_is_an_error_not_a_guess():
    with pytest.raises(forecast.ForecastInvalid):
        pipeline.run_fetch(dict(START), s3=FakeS3(), opener=opener_for(synthetic_payload(drop_hour=20)),
                           now=at(15), bucket="b")


def test_network_failure_raises_forecast_unavailable():
    with pytest.raises(forecast.ForecastUnavailable):
        pipeline.run_fetch(dict(START), s3=FakeS3(), opener=failing_opener, now=at(15), bucket="b")


def test_frost_step_gives_13_hours_by_24_fields(store):
    out = pipeline.run_fetch(dict(START), s3=FakeS3(), opener=opener_for(synthetic_payload()), now=at(15), bucket="b")
    out = pipeline.run_frost(out, store=store)
    assert len(out["temps"]) == 13
    assert all(len(row) == 24 for row in out["temps"])
    # pooling moves cold around but keeps the village mean (plan 4.1)
    for row, t in zip(out["temps"], out["hourly"]["temperature_2m"]):
        assert sum(row) / 24 == pytest.approx(t)
    assert len(store.get_fields("kotputli")) == 24


def test_first_run_publishes_version_1_live(store, call):
    result = run_all(store, FakeS3(), opener_for(synthetic_payload()), at(15))
    assert result["version"] == 1
    status, plan = call("GET", "/villages/kotputli/plan", {"night": NIGHT})
    assert status == 200
    assert plan["mode"] == "live"
    assert plan["version"] == 1
    assert plan["reason"] == "scheduled"
    assert plan["stale"] is False
    assert len(plan["fields"]) == 24


def test_hourly_rerun_keeps_power_cuts_and_finished_fields(store, call):
    run_all(store, FakeS3(), opener_for(synthetic_payload()), at(15))
    _, cut = call("POST", "/villages/kotputli/events", {"night": NIGHT},
                  body={"type": "power_cut", "start_min": 120, "end_min": 180})
    assert cut["version"] == 2
    result = run_all(store, FakeS3(), opener_for(synthetic_payload()), at(21))   # 21:00 = minute 180
    assert result["version"] == 3
    _, plan = call("GET", "/villages/kotputli/plan", {"night": NIGHT})
    assert plan["reason"] == "forecast_update"
    assert plan["windows"] == [[0, 120], [180, 750]]
    for f in plan["fields"]:
        if f["status"] == "SCHEDULED":
            assert f["start_min"] >= 180


def test_failed_forecast_keeps_the_last_good_plan_and_marks_it_stale(store, call):
    run_all(store, FakeS3(), opener_for(synthetic_payload()), at(15))
    _, good = call("GET", "/villages/kotputli/plan", {"night": NIGHT})

    with pytest.raises(forecast.ForecastUnavailable) as err:
        pipeline.run_fetch(dict(START), s3=FakeS3(), opener=failing_opener, now=at(16), bucket="b")
    # Step Functions Catch passes the original input plus the error under $.error
    caught = dict(START, error={"Error": "ForecastUnavailable", "Cause": str(err.value)})
    out = pipeline.run_stale(caught, store=store, now=at(16))
    assert out == {"village_id": "kotputli", "night": NIGHT, "version": 1, "stale": True}

    status, plan = call("GET", "/villages/kotputli/plan", {"night": NIGHT})
    assert status == 200
    assert plan["stale"] is True
    assert "ForecastUnavailable" in plan["stale_reason"]
    assert {k: v for k, v in plan.items() if not k.startswith("stale")} == \
           {k: v for k, v in good.items() if not k.startswith("stale")}
    _, field = call("GET", "/villages/kotputli/fields/F01")
    assert field["stale"] is True

    # the next good run clears it
    run_all(store, FakeS3(), opener_for(synthetic_payload()), at(17))
    _, plan = call("GET", "/villages/kotputli/plan", {"night": NIGHT})
    assert plan["stale"] is False
    assert plan["version"] == 2


def test_failed_forecast_with_no_plan_tonight_marks_last_nights_plan(store, call):
    run_all(store, FakeS3(), opener_for(synthetic_payload("2026-12-16")), at(15, night="2026-12-16"))
    out = pipeline.run_stale(dict(START, error={"Error": "ForecastUnavailable", "Cause": "x"}),
                             store=store, now=at(15))
    assert out == {"village_id": "kotputli", "night": "2026-12-16", "version": 1, "stale": True}
    status, _ = call("GET", "/villages/kotputli/plan", {"night": NIGHT})
    assert status == 404


def test_failed_forecast_with_no_plan_at_all_is_reported_not_invented(store):
    out = pipeline.run_stale(dict(START, error={"Error": "ForecastUnavailable", "Cause": "x"}),
                             store=store, now=at(15))
    assert out == {"village_id": "kotputli", "night": None, "version": None, "stale": True}
    assert store.latest_plan("kotputli") is None


@pytest.mark.parametrize("hour, minute, night, since18", [
    (15, 0, "2026-12-17", 0), (18, 0, "2026-12-17", 0), (23, 0, "2026-12-17", 300),
    (23, 59, "2026-12-17", 359), (30, 30, "2026-12-17", 750),   # 06:30 next morning
])
def test_clock(hour, minute, night, since18):
    from paala_api.clock import minutes_since_18, night_of
    now = at(hour, minute)
    assert night_of(now) == night
    assert minutes_since_18(now) == since18


def test_unknown_live_village_is_an_error():
    with pytest.raises(ValueError):
        pipeline.run_fetch({"village_id": "nowhere", "mode": "live"}, s3=FakeS3(),
                           opener=opener_for(synthetic_payload()), now=at(15), bucket="b")
