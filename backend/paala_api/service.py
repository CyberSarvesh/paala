"""What the API and the pipeline do, independent of Lambda and DynamoDB.

Decisions:
* A power cut is applied at its start: build_plan gets now_min = start_min, so fields that end by
  then are DONE and water already given is kept (planner.plan). Cuts must arrive in time order.
* The same cut (same start and end) is saved once. Sending it again returns the plan it made.
  If a replan died after the event was saved, sending it again finishes the replan.
* Plans are never overwritten. Each change is a new version, written only if that version does
  not exist yet; on a clash the replan reloads the latest plan and tries again.
* A failed forecast never deletes or edits a plan; it sets stale on the latest one. The next good
  run writes a new version with stale = false.
"""
import re
from datetime import date

from planner import config
from planner.plan import build_plan
from paala_api import villages
from paala_api.messages import message
from paala_api.store import Conflict

HORIZON = config.get("pump", "horizon_min")
RETRIES = config.get("backend", "replan_conflict_retries")
_VILLAGE = re.compile(r"^[a-z0-9-]{1,40}$")
_FIELD = re.compile(r"^[A-Za-z0-9_-]{1,20}$")
_NIGHT = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class BadRequest(Exception):
    status = 400


class NotFound(Exception):
    status = 404


# ---------- validation ----------

def check_village(village):
    if not isinstance(village, str) or not _VILLAGE.match(village):
        raise BadRequest("village id must be 1 to 40 lowercase letters, digits or '-'")
    return village


def check_field_id(field_id):
    if not isinstance(field_id, str) or not _FIELD.match(field_id):
        raise BadRequest("field id must be 1 to 20 letters, digits, '_' or '-'")
    return field_id


def check_night(night):
    if night is None:
        return None
    try:
        if not _NIGHT.match(night):
            raise ValueError
        date.fromisoformat(night)
    except (TypeError, ValueError):
        raise BadRequest(f"night must be a real date written YYYY-MM-DD, not {night!r}") from None
    return night


def _minute(body, name):
    if name not in body:
        raise BadRequest(f"{name} is required: minutes after 18:00, from 0 to {HORIZON}")
    v = body[name]
    if isinstance(v, bool) or not isinstance(v, int):
        raise BadRequest(f"{name} must be a whole number of minutes after 18:00, not {v!r}")
    return v


def check_event(body):
    if not isinstance(body, dict):
        raise BadRequest('body must be a JSON object like {"type":"power_cut","start_min":300,"end_min":390}')
    if body.get("type") != "power_cut":
        raise BadRequest(f"type must be 'power_cut', not {body.get('type')!r}")
    start, end = _minute(body, "start_min"), _minute(body, "end_min")
    if start < 0:
        raise BadRequest(f"start_min must be 0 or more, not {start}")
    if end > HORIZON:
        raise BadRequest(f"end_min must be {HORIZON} (06:30) or less, not {end}")
    if start >= end:
        raise BadRequest(f"start_min ({start}) must be before end_min ({end})")
    return {"type": "power_cut", "start_min": start, "end_min": end}


# ---------- helpers ----------

def subtract(windows, start, end):
    """Remove the cut [start, end) from the powered windows."""
    out = []
    for a, b in windows:
        if end <= a or start >= b:
            out.append([a, b])
            continue
        if a < start:
            out.append([a, start])
        if end < b:
            out.append([end, b])
    return out


def ensure_seed(store, village):
    """Write the saved plan.json for a demo village the first time anyone asks for it."""
    seed = villages.seed(village)
    if seed is None or store.get_fields(village) is not None:
        return
    store.put_fields(village, seed["fields"])
    plan = seed["plan"]
    try:
        store.put_plan(village, plan["night"], plan["version"],
                       {"plan": plan, "temps": seed["temps"], "now_min": 0})
    except Conflict:
        pass


def _load(store, village, night):
    ensure_seed(store, village)
    rec = store.latest_plan(village, night)
    if rec is None:
        if store.latest_plan(village) is None and store.get_fields(village) is None:
            raise NotFound(f"no village called {village!r}")
        raise NotFound(f"no plan for village {village!r} on night {night}")
    return rec


def _view(rec):
    out = dict(rec["plan"])
    out["stale"] = bool(rec.get("stale"))
    if out["stale"]:
        out["stale_reason"] = rec.get("stale_reason")
        out["stale_since"] = rec.get("stale_since")
    return out


# ---------- API ----------

def get_plan(store, village, night=None):
    return _view(_load(store, check_village(village), check_night(night)))


def get_field(store, village, field_id, night=None, voice=None):
    rec = _load(store, check_village(village), check_night(night))
    check_field_id(field_id)
    entry = next((f for f in rec["plan"]["fields"] if f["field_id"] == field_id), None)
    if entry is None:
        raise NotFound(f"no field {field_id!r} in village {village!r}")
    props = next((f for f in store.get_fields(village) or [] if f["field_id"] == field_id), {})
    view = _view(rec)
    meta = {k: view[k] for k in ("village_id", "night", "mode", "version", "reason", "stale")}
    if view["stale"]:
        meta.update(stale_reason=view["stale_reason"], stale_since=view["stale_since"])
    field = {**{k: props[k] for k in ("farmer", "crop", "area_m2") if k in props}, **entry}
    previous = None
    if view["reason"] == "power_cut":
        before = store.get_plan(village, view["night"], view["version"] - 1)
        previous = next((f for f in (before or {}).get("fields", []) if f["field_id"] == field_id), None)
    text = message(entry, props, view["windows"], previous)
    field.update(message_hi=text, audio_url=voice(text) if voice else None)
    return {**meta, "field": field}


def add_event(store, village, night, body):
    village, night = check_village(village), check_night(night)
    event = check_event(body)
    rec = _load(store, village, night)
    night = rec["plan"]["night"]
    key = f"power_cut#{event['start_min']}#{event['end_min']}"

    def duplicate():
        latest = store.latest_plan(village, night)
        return {"version": latest["plan"]["version"], "duplicate": True, "plan": _view(latest)}

    saved = store.get_event(village, night, key)
    if saved is None:
        if event["start_min"] < rec["now_min"]:
            raise BadRequest(f"power cut starts at minute {event['start_min']}, before the plan's current "
                             f"time, minute {rec['now_min']}; send cuts in time order")
        if not store.put_event(village, night, key, event):   # a parallel request saved it first
            saved = store.get_event(village, night, key)
    if saved is not None and saved.get("applied_version") is not None:
        return duplicate()
    # otherwise: new, or saved earlier by a replan that never finished, so finish it now

    plan = None
    for _ in range(RETRIES):
        rec = store.latest_plan(village, night)
        prior = rec["plan"]
        windows = subtract(prior["windows"], event["start_min"], event["end_min"])
        now = max(event["start_min"], rec["now_min"])
        plan = build_plan(store.get_fields(village), rec["temps"], windows, "power_cut",
                          village_id=village, night=night, mode=prior["mode"], version=prior["version"] + 1,
                          now_min=now, prior_plan=prior)
        try:
            store.put_plan(village, night, plan["version"],
                           {"plan": plan, "temps": rec["temps"], "now_min": now})
            break
        except Conflict:
            plan = None
    if plan is None:
        raise Conflict(f"{village} {night}: plan changed {RETRIES} times during the replan")
    store.set_event_applied(village, night, key, plan["version"])
    return {"version": plan["version"], "duplicate": False, "plan": _view({"plan": plan, "stale": False})}


# ---------- pipeline ----------

def publish(store, village, night, mode, fields, temps, clock_min):
    """Write tonight's plan from a fresh forecast, keeping any power cuts and progress so far."""
    for _ in range(RETRIES):
        rec = store.latest_plan(village, night)
        if rec is None:
            prior, windows, now, version, reason = None, [[0, HORIZON]], clock_min, 1, "scheduled"
        else:
            prior = rec["plan"]
            windows, version, reason = prior["windows"], prior["version"] + 1, "forecast_update"
            now = max(rec["now_min"], clock_min)
        plan = build_plan(fields, temps, windows, reason, village_id=village, night=night, mode=mode,
                          version=version, now_min=now, prior_plan=prior)
        try:
            store.put_plan(village, night, version, {"plan": plan, "temps": temps, "now_min": now})
            return plan
        except Conflict:
            continue
    raise Conflict(f"{village} {night}: plan changed {RETRIES} times during publish")


def mark_stale(store, village, night, reason, since):
    """Mark the last good plan stale: tonight's if there is one, else the village's latest."""
    rec = store.latest_plan(village, night) or store.latest_plan(village)
    if rec is None:
        return {"village_id": village, "night": None, "version": None, "stale": True}
    plan = rec["plan"]
    store.mark_stale(village, plan["night"], plan["version"], reason, since)
    return {"village_id": village, "night": plan["night"], "version": plan["version"], "stale": True}
