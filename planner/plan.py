"""build_plan: turns fields + temperatures + power windows into plan.json (plan section 5).

Decisions documented here, because the work order asks for them:

* Half-watered field at a replan. Progress is kept in watered_min, which adds up
  across replans. Those minutes are subtracted, and only the remainder is scheduled. If the
  remainder no longer fits, the field becomes COVER, and the partial water is
  not counted as saved. Setup time is not charged twice.
* Finished fields (prior status DONE, or SCHEDULED with end_min <= now_min)
  stay DONE with their old times, and count toward Paala's total.
* The 25 percent fairness weight changes which fields are chosen. benefit_inr
  and totals always use the unweighted value.
* Baselines (coldest first, first come) are scored over the whole night on their
  own: full watering times, all of the given windows, the same at-risk fields, and
  only fields finished by their deadline count. Callers must pass the whole
  night's windows for these two totals to be meaningful. "First come" means the
  order the fields are listed in.
"""
import math

from planner import config
from planner.benefit import benefit, p_damage
from planner.schedule import Job, choose, powered_minutes, run_in_order

HORIZON = config.get("pump", "horizon_min")
DEPTH_MM = config.get("pump", "water_depth_mm")
FLOW = config.get("pump", "flow_m3_per_h")
SETUP = config.get("pump", "setup_min")
MARGIN = config.get("pump", "deadline_margin_c")
FAIRNESS = config.get("pump", "fairness_weight")
SAFE_BELOW = config.get("damage", "safe_below_p")


def watering_minutes(area_m2):
    return math.ceil(area_m2 * DEPTH_MM / 1000 / FLOW * 60 + SETUP - 1e-9)


def _deadline(temps, tcrit):
    for hour, t in enumerate(temps):
        if t <= tcrit + MARGIN:
            return hour * 60
    return HORIZON


def _clip(windows, now):
    return [(max(a, now), b) for a, b in windows if b > now]


def _simulate(jobs, windows, done_inr):
    """Naive order: every job takes pump time, but only counts if on time."""
    spans = run_in_order(jobs, windows)
    saved = done_inr
    for j in jobs:
        if j.field_id in spans and spans[j.field_id][1] <= j.deadline:
            saved += j.benefit
    return saved


def build_plan(
    fields,
    temps,
    windows,
    reason,
    *,
    village_id="demo",
    night="2023-01-15",
    mode="replay",
    version=1,
    now_min=0,
    prior_plan=None,
):
    """fields: list of property dicts. temps: rows = hours, columns = fields."""
    n = len(fields)
    cols = [[row[i] for row in temps] for i in range(n)]
    live = _clip([tuple(w) for w in windows], now_min)
    prior = {f["field_id"]: f for f in (prior_plan or {}).get("fields", [])}
    prior_windows = [tuple(w) for w in (prior_plan or {}).get("windows", [])]

    info = {}
    for f, series in zip(fields, cols):
        tcrit = config.tcrit_for(f["crop"])
        tmin = min(series)
        p = p_damage(tmin, tcrit)
        value = benefit(f["value_inr"], tmin, tcrit)
        old = prior.get(f["field_id"])
        done = bool(old) and (
            old["status"] == "DONE"
            or (old["status"] == "SCHEDULED" and old["end_min"] is not None and old["end_min"] <= now_min)
        )
        full = watering_minutes(f["area_m2"])
        watered = old.get("watered_min", 0) if old else 0
        if old and not done and old["status"] == "SCHEDULED" and old["start_min"] < now_min:
            # the prior plan's windows say when the pump had power since this turn began
            watered += powered_minutes(now_min, prior_windows) - powered_minutes(old["start_min"], prior_windows)
        watered = full if done else min(watered, full)
        minutes = max(1, full - watered)
        info[f["field_id"]] = dict(
            series=series, tcrit=tcrit, tmin=tmin, p=p, value=value, done=done, old=old,
            minutes=minutes, watered=watered, deadline=_deadline(series, tcrit),
            weight=FAIRNESS if f.get("missed_last") else 1.0,
        )

    open_ids = [f["field_id"] for f in fields if not info[f["field_id"]]["done"]]

    def job(fid, weighted):
        d = info[fid]
        return Job(fid, d["minutes"], d["deadline"], d["value"] * (d["weight"] if weighted else 1.0))

    candidates = [job(fid, True) for fid in open_ids if info[fid]["p"] >= SAFE_BELOW]
    chosen = choose(candidates, live)
    spans = run_in_order(sorted(chosen, key=lambda j: (j.deadline, j.field_id)), live)

    done_inr = sum(info[f["field_id"]]["value"] for f in fields if info[f["field_id"]]["done"])
    saved = done_inr + sum(info[j.field_id]["value"] for j in chosen)
    # Naive rules get the whole night to themselves: full watering times, no credit for Paala's work.
    plain = [
        Job(f["field_id"], watering_minutes(f["area_m2"]), info[f["field_id"]]["deadline"], info[f["field_id"]]["value"])
        for f in fields
        if info[f["field_id"]]["p"] >= SAFE_BELOW
    ]
    coldest = sorted(plain, key=lambda j: (info[j.field_id]["tmin"], j.field_id))
    night_windows = [tuple(w) for w in windows]
    totals = {
        "saved_inr": round(saved),
        "coldest_first_inr": round(_simulate(coldest, night_windows, 0)),
        "first_come_inr": round(_simulate(plain, night_windows, 0)),
    }

    out = []
    for f in fields:
        fid = f["field_id"]
        d = info[fid]
        start = end = None
        if d["done"]:
            status, why = "DONE", "Already watered"
            start, end = d["old"].get("start_min"), d["old"].get("end_min")
        elif fid in spans:
            status, why = "SCHEDULED", "Watering changes the outcome here"
            start, end = spans[fid]
        elif d["p"] < SAFE_BELOW:
            status, why = "SAFE", "Damage chance is under 10%, no action tonight"
        else:
            status = "COVER"
            if d["minutes"] > powered_minutes(d["deadline"], live):
                why = "At risk, but there is not enough pump power before the damaging cold arrives"
            else:
                why = "At risk, but the pump's time gains more on other fields tonight"
        out.append({
            "field_id": fid,
            "status": status,
            "tmin_c": round(d["tmin"], 1),
            "p_damage": round(d["p"], 2),
            "deadline_min": d["deadline"],
            "start_min": start,
            "end_min": end,
            "watered_min": d["watered"],
            "benefit_inr": round(d["value"]),
            "why": why,
            "temps_c": [round(t, 1) for t in d["series"]],
            "audio_url": None,
        })

    return {
        "village_id": village_id,
        "night": night,
        "mode": mode,
        "version": version,
        "reason": reason,
        "windows": [list(w) for w in windows],
        "fields": out,
        "totals": totals,
    }
