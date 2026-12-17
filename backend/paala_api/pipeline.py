"""Step Functions tasks: FetchForecast -> FrostModel -> PlanAndPublish, and MarkStale on any failure.

Each run_* function takes its dependencies as arguments so tests can pass fakes; the *_handler
functions are the Lambda entry points and pass the real ones.
"""
import os
import urllib.request

from paala_api import clock, forecast, service, villages


def run_fetch(event, *, s3, opener, now, bucket):
    village = event["village_id"]
    if not villages.is_live(village):
        raise ValueError(f"No live village called {village!r}")
    mode = event.get("mode", "live")
    night = event.get("night") or clock.night_of(now)
    lat, lon = villages.point(village)
    text = forecast.download(forecast.url_for(lat, lon, night, mode), opener)
    # keep every answer, good or bad, before checking it
    key = f"forecasts/{village}/{night}/{mode}_{now.strftime('%Y%m%dT%H%M%S%z')}.json"
    s3.put_object(Bucket=bucket, Key=key, Body=text.encode("utf-8"), ContentType="application/json")
    hourly = forecast.night_series(text, night)
    return {**event, "night": night, "mode": mode, "hourly": hourly, "forecast_key": key}


def run_frost(event, *, store):
    import numpy as np

    from science.frost import field_temps, pooling_weight, stability

    village = event["village_id"]
    fields = villages.fields(village)
    store.put_fields(village, fields)
    h = event["hourly"]
    hours = np.array([int(t[11:13]) for t in h["time"]])
    is_night = (hours >= 18) | (hours <= 6)          # config frost.night_hours
    stab = stability(h["cloud_cover"], h["wind_speed_10m"], is_night)
    temps = field_temps(h["temperature_2m"], stab, pooling_weight([f["height_m"] for f in fields]))
    return {**event, "temps": temps.tolist()}


def run_plan(event, *, store, now):
    village, night, mode = event["village_id"], event["night"], event["mode"]
    clock_min = clock.minutes_since_18(now) if mode == "live" else 0
    plan = service.publish(store, village, night, mode, store.get_fields(village), event["temps"], clock_min)
    return {"village_id": village, "night": night, "version": plan["version"],
            "saved_inr": plan["totals"]["saved_inr"], "stale": False}


def run_stale(event, *, store, now):
    err = event.get("error") or {}
    reason = f"{err.get('Error', 'Unknown')}: {err.get('Cause', '')}"[:500]
    night = event.get("night") or clock.night_of(now)
    return service.mark_stale(store, event["village_id"], night, reason, now.isoformat(timespec="seconds"))


# ---------- Lambda entry points ----------

def _store():
    import boto3

    from paala_api.store import DynamoStore

    return DynamoStore(os.environ["TABLE_NAME"], boto3.client("dynamodb"))


def fetch_handler(event, context):
    import boto3

    return run_fetch(event, s3=boto3.client("s3"), opener=urllib.request.urlopen, now=clock.now_ist(),
                     bucket=os.environ["BUCKET_NAME"])


def frost_handler(event, context):
    return run_frost(event, store=_store())


def plan_handler(event, context):
    return run_plan(event, store=_store(), now=clock.now_ist())


def stale_handler(event, context):
    return run_stale(event, store=_store(), now=clock.now_ist())
