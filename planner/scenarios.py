"""Write the plan.json files the map shows: the forecast as issued, then labelled frost scenarios.

Run: .venv/Scripts/python -m planner.scenarios
Each level shifts the whole night so the village mean minimum equals that level. No level is the default truth.
"""
import csv
import json
import shutil
from pathlib import Path

from planner.plan import build_plan
from science import forecast, frost

ROOT = Path(__file__).resolve().parents[1]
NIGHT = "2023-01-15"
POINT = (27.6782, 76.22962)
LEVELS = [None, 1, 0, -1, -2, -3, -4]  # None = the forecast as issued
CUT = [(0, 300), (390, 750)]


def observed_minimum():
    """Mean night minimum on NIGHT at the two stations nearest the village (38 and 40 km)."""
    with open(ROOT / "data" / "village" / "station_frost_week.csv", encoding="utf-8") as fh:
        rows = [r for r in csv.DictReader(fh) if r["night"] == NIGHT and r["station_min_c"]]
    nearest = sorted(rows, key=lambda r: int(r["km"]))[:2]
    return round(sum(float(r["station_min_c"]) for r in nearest) / len(nearest), 1)


def export(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    source = ROOT / "data" / "village" / "fields.geojson"
    fields = [f["properties"] for f in json.loads(source.read_text(encoding="utf-8"))["features"]]
    df = forecast.fetch(*POINT, NIGHT, "replay")
    stab = frost.stability(df["cloud_cover"].to_numpy(float), df["wind_speed_10m"].to_numpy(float), True)
    weight = frost.pooling_weight([f["height_m"] for f in fields])
    base = frost.field_temps(df["temperature_2m"].to_numpy(float), stab, weight)

    index = []
    hindsight = observed_minimum()
    for level in [LEVELS[0], "hindsight", *LEVELS[1:]]:
        kind = "hindsight" if level == "hindsight" else "forecast" if level is None else "what_if"
        level = hindsight if level == "hindsight" else level
        temps = base if level is None else base + (level - base.min(axis=0).mean())
        key = kind if kind != "what_if" else f"level_{level}"
        common = dict(village_id="kotputli", night=NIGHT, mode="replay")
        before = build_plan(fields, temps.tolist(), [(0, 750)], "scheduled", version=1, **common)
        after = build_plan(
            fields, temps.tolist(), CUT, "power_cut", version=2, now_min=300, prior_plan=before, **common
        )
        for name, plan in (("before", before), ("after", after)):
            (out / f"{key}_{name}.json").write_text(json.dumps(plan), encoding="utf-8")
        label = {"forecast": "Archived forecast", "hindsight": "Hindsight: matched to the observed minimum (not a forecast)",
                 "what_if": f"Scenario: village low {level} C"}[kind]
        index.append({"kind": kind, "level_c": level, "label": label, "before": f"{key}_before.json", "after": f"{key}_after.json"})
    (out / "index.json").write_text(json.dumps({"night": NIGHT, "scenarios": index}, indent=1), encoding="utf-8")
    shutil.copyfile(source, out / "fields.geojson")


if __name__ == "__main__":
    export(ROOT / "web" / "public" / "data")
