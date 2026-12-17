"""WO-09: Paala against simple rules over a range of frost severities, in simulation.

Crop values come from fields.geojson and are made up. Every result here is simulation.

Method. Plan on the forecast. Score on drawn "actual" temperatures (forecast + random error).
All four rules choose from the same at-risk fields (damage chance >= damage.safe_below_p on the
forecast), in the same power windows. A field counts as saved when, on the actual temperatures,
it would be damaged without water (minimum <= tcrit), watering lifts it above tcrit
(minimum + gain > tcrit), and the pump finished it before the actual deadline.

Run:  .venv/Scripts/python -m planner.evidence
"""
import json
import math
from pathlib import Path

import numpy as np

from planner import config
from planner.benefit import benefit, expected_saved, p_damage
from planner.plan import HORIZON, MARGIN, SAFE_BELOW, watering_minutes
from planner.schedule import Job, best_order, run_in_order

RULES = ["paala", "coldest_first", "earliest_deadline", "first_come"]
RESULTS = Path(__file__).resolve().parent / "results"


def shift_to_severity(temps, severity):
    """Move the whole night so the village mean of field minima equals `severity`."""
    temps = np.asarray(temps, float)
    return temps + (severity - temps.min(axis=0).mean())


def _tcrit(fields):
    return np.array([config.tcrit_for(f["crop"]) for f in fields])


def _deadlines(temps, tcrit):
    """First hour (in minutes) within MARGIN of tcrit, per draw and field. temps: (..., hours, fields)."""
    hit = temps <= tcrit + MARGIN
    first = np.argmax(hit, axis=-2) * 60
    return np.where(hit.any(axis=-2), first, HORIZON)


def at_risk_jobs(temps, fields, gain):
    """Jobs for fields whose forecast damage chance is not SAFE. Listed in field order."""
    temps = np.asarray(temps, float)
    tcrit = _tcrit(fields)
    dl = _deadlines(temps, tcrit)
    jobs = []
    for i, f in enumerate(fields):
        tmin = float(temps[:, i].min())
        if p_damage(tmin, tcrit[i]) < SAFE_BELOW:
            continue
        jobs.append(Job(f["field_id"], watering_minutes(f["area_m2"]), int(dl[i]),
                        benefit(f["value_inr"], tmin, tcrit[i], gain=gain)))
    return jobs


def plans(temps, fields, windows, gain):
    """{rule: {field_id: (start, end)}} for the four rules."""
    temps = np.asarray(temps, float)
    jobs = at_risk_jobs(temps, fields, gain)
    tmin = {f["field_id"]: float(temps[:, i].min()) for i, f in enumerate(fields)}
    value = {f["field_id"]: f["value_inr"] for f in fields}
    series = {f["field_id"]: temps[:, i].tolist() for i, f in enumerate(fields)}
    tcrit = {f["field_id"]: config.tcrit_for(f["crop"]) for f in fields}
    chosen = best_order(jobs, windows, lambda j, end: expected_saved(
        value[j.field_id], series[j.field_id], tcrit[j.field_id], end, gain=gain))
    orders = {
        "paala": chosen,
        "coldest_first": sorted(jobs, key=lambda j: (tmin[j.field_id], j.field_id)),
        "earliest_deadline": sorted(jobs, key=lambda j: (j.deadline, j.field_id)),
        "first_come": jobs,
    }
    return {r: run_in_order(o, windows) for r, o in orders.items()}


def realized(actual, fields, ends, gain):
    """Crop value saved per draw. actual: (draws, hours, fields). ends: end minute per field, inf if never watered."""
    actual = np.asarray(actual, float)
    tcrit = _tcrit(fields)
    value = np.array([f["value_inr"] for f in fields], float)
    tmin = actual.min(axis=1)
    deadline = _deadlines(actual, tcrit)
    ok = (tmin <= tcrit) & (tmin + gain > tcrit) & (np.asarray(ends, float) <= deadline)
    return (ok * value).sum(axis=1)


def simulate(temps, fields, windows, gain, sigma, n, seed, error_model):
    """{rule: array of n values saved (INR)}. Same draws for every rule."""
    temps = np.asarray(temps, float)
    rng = np.random.default_rng(seed)
    nf = temps.shape[1]
    if error_model == "shared":
        err = sigma * rng.standard_normal((n, 1, 1)) * np.ones((1, 1, nf))
    elif error_model == "per_field":
        err = sigma * rng.standard_normal((n, 1, nf))
    else:
        raise ValueError(f"unknown error model {error_model!r}")
    actual = temps[None] + err
    ids = [f["field_id"] for f in fields]
    out = {}
    for rule, spans in plans(temps, fields, windows, gain).items():
        ends = np.array([spans[i][1] if i in spans else math.inf for i in ids], float)
        out[rule] = realized(actual, fields, ends, gain)
    return out


def exact_means(temps, fields, windows, gain):
    """{rule: expected value saved (INR)}, the number the sampled means approach."""
    temps = np.asarray(temps, float)
    out = {}
    for rule, spans in plans(temps, fields, windows, gain).items():
        out[rule] = sum(expected_saved(f["value_inr"], temps[:, i].tolist(), config.tcrit_for(f["crop"]),
                                       spans[f["field_id"]][1], gain=gain)
                        for i, f in enumerate(fields) if f["field_id"] in spans)
    return out


def _base_temps(amp):
    """24-field temperatures (hours x fields) for the replay night, from the cached forecast."""
    from science.forecast import fetch
    from science.frost import field_temps, pooling_weight, stability
    from science.tables import is_night, load_fields

    pt = config.get("forecast", "point")
    night = config.get("evidence", "night")
    df = fetch(pt[0], pt[1], night, "replay")
    fields = load_fields()
    stab = stability(df["cloud_cover"], df["wind_speed_10m"], is_night(df["hour"]))
    t = field_temps(df["temperature_2m"], stab, pooling_weight(fields["height_m"]), amp=amp)
    return fields.to_dict("records"), t


def run_all():
    cut = tuple(config.get("evidence", "power_cut_min"))
    windows = [(0, cut[0]), (cut[1], HORIZON)]
    sev = list(config.get("evidence", "severities_c"))
    n = config.get("evidence", "n_draws")
    seed = config.get("evidence", "seed")
    sigma = config.get("damage", "sigma_c")
    tol = config.get("evidence", "tie_tolerance_inr")
    rows = []
    for amp in config.get("evidence", "amps_c"):
        fields, base = _base_temps(amp)
        scenarios = [("as_issued", float(base.min(axis=0).mean()), base)] + \
                    [("shifted", float(s), shift_to_severity(base, s)) for s in sev]
        for gain in config.get("evidence", "gains_c"):
            for model in config.get("evidence", "error_models"):
                for kind, s, temps in scenarios:
                    res = simulate(temps, fields, windows, gain, sigma, n, seed, model)
                    at_risk = len(at_risk_jobs(temps, fields, gain))
                    others = [r for r in RULES if r != "paala"]
                    exact = exact_means(temps, fields, windows, gain)
                    best_other = max(exact[r] for r in others)
                    row = dict(amp_c=amp, gain_c=gain, error_model=model, scenario=kind,
                               severity_c=round(s, 2), at_risk_fields=at_risk,
                               **{f"{r}_inr": round(float(res[r].mean()), 1) for r in RULES},
                               **{f"{r}_exact_inr": round(exact[r], 1) for r in RULES})
                    row["paala_minus_best_other_inr"] = round(float(exact["paala"] - best_other), 1)
                    for r in others:
                        d = res["paala"] - res[r]
                        row[f"draws_paala_lower_than_{r}"] = int((d < -1e-9).sum())
                        diff = exact["paala"] - exact[r]  # classified on the exact value, not the sample
                        row[f"result_vs_{r}"] = "tie" if abs(diff) <= tol else ("win" if diff > 0 else "LOSS")
                    rows.append(row)
    return rows, n


def write_outputs(rows, n):
    import csv

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    RESULTS.mkdir(exist_ok=True)
    with open(RESULTS / "evidence_cases.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    problems = [r for r in rows if "LOSS" in r.values() or "tie" in r.values()]
    with open(RESULTS / "evidence_losses_and_ties.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(problems)

    amps = config.get("evidence", "amps_c")
    gains = config.get("evidence", "gains_c")
    fig, axes = plt.subplots(len(amps), len(gains), figsize=(15, 8), sharex=True, sharey=True)
    style = {"paala": ("tab:green", "-", 3), "coldest_first": ("tab:blue", "--", 1.8),
             "earliest_deadline": ("tab:orange", "-.", 1.8), "first_come": ("tab:red", ":", 2)}
    for i, amp in enumerate(amps):
        for j, gain in enumerate(gains):
            ax = axes[i][j]
            sel = sorted([r for r in rows if r["amp_c"] == amp and r["gain_c"] == gain
                          and r["error_model"] == "shared"], key=lambda r: -r["severity_c"])
            for rule in RULES:
                c, ls, lw = style[rule]
                ax.plot([r["severity_c"] for r in sel], [r[f"{rule}_inr"] for r in sel], color=c,
                        ls=ls, lw=lw, marker="o", ms=3, label=rule.replace("_", " "))
            ax.set_title(f"watering gain {gain:g} C, terrain pooling "
                         f"{'on' if amp else 'off'} (amp {amp:g} C)", fontsize=10)
            ax.invert_xaxis()
            ax.grid(alpha=.3)
            if i == len(amps) - 1:
                ax.set_xlabel("scenario severity: village mean minimum, C (colder to the left)")
            if j == 0:
                ax.set_ylabel("mean crop value saved, INR (made-up values)")
    axes[0][0].legend(fontsize=8)
    fig.suptitle(f"SIMULATION, SCENARIOS, MADE-UP CROP VALUES. Replayed {config.get('evidence', 'night')} hourly shape, "
                 f"power cut 23:00-00:30, {n} forecast-error draws per point (shared error, sigma "
                 f"{config.get('damage', 'sigma_c')} C)", fontsize=10)
    fig.tight_layout()
    fig.savefig(RESULTS / "evidence_chart.png", dpi=130)
    plt.close(fig)


def main():
    rows, n = run_all()
    write_outputs(rows, n)
    others = [r for r in RULES if r != "paala"]
    print(f"cases: {len(rows)}, draws per case: {n}")
    for r in others:
        bad = [x for x in rows if x[f"result_vs_{r}"] == "LOSS"]
        ties = [x for x in rows if x[f"result_vs_{r}"] == "tie"]
        print(f"vs {r}: losses {len(bad)}, ties {len(ties)}, wins {len(rows) - len(bad) - len(ties)}")
    (RESULTS / "evidence_summary.json").write_text(json.dumps(
        {"cases": len(rows), "draws": n}, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
