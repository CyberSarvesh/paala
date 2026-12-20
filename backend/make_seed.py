"""Write backend/paala_api/seed/demo.json: the saved plan the API serves before any science runs.

FAKE DATA. Fields and temperatures come from planner.fixture_village, which makes them up by
arithmetic. The plan uses full power all night ([0, 750]) so the demo power cut is a real event,
not one baked into the fixture.

Run from the repo root:  .venv/Scripts/python backend/make_seed.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).resolve().parent / "paala_api" / "seed" / "demo.json"
SCENARIOS_OUT = OUT.with_name("scenarios.json")


def seed():
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from planner import config
    from planner.fixture_village import FIXTURE_FIELDS, FIXTURE_TEMPS
    from planner.plan import build_plan

    horizon = config.get("pump", "horizon_min")
    plan = build_plan(FIXTURE_FIELDS, FIXTURE_TEMPS, [(0, horizon)], "scheduled",
                      village_id="demo", night="2023-01-15", mode="replay", version=1)
    return {"note": "FAKE fixture village from planner.fixture_village, not real data",
            "fields": FIXTURE_FIELDS, "temps": FIXTURE_TEMPS, "plan": plan}


def scenario_seeds():
    """The map's labelled scenarios, so the live power cut replans exactly what the map shows."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from planner import scenarios

    return {entry["village"]: {"fields": fields, "temps": temps, "plan": before}
            for entry, fields, temps, before, _ in scenarios.cases()}


def replan_lines():
    """The Hindi line for each moved turn, so the animation can show it when no live API answers."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from paala_api.messages import message
    from planner import scenarios

    out = {}
    for entry, fields, _, before, after in scenarios.cases():
        props = {f["field_id"]: f for f in fields}
        was = {f["field_id"]: f for f in before["fields"]}
        out[entry["after"]] = {
            f["field_id"]: message(f, props[f["field_id"]], after["windows"], was[f["field_id"]])
            for f in after["fields"]
            if f["status"] == "SCHEDULED" and f["start_min"] != was[f["field_id"]].get("start_min")}
    return out


PRACTICE = "sim-m2"


def farmer_lines():
    """Every farmer's Hindi line on the practice night, for when the website has no live API to ask."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from paala_api.messages import message
    from planner import scenarios

    _, fields, _, before, after = next(c for c in scenarios.cases() if c[0]["village"] == PRACTICE)
    props = {f["field_id"]: f for f in fields}
    was = {f["field_id"]: f for f in before["fields"]}
    return {"before": {f["field_id"]: message(f, props[f["field_id"]], before["windows"]) for f in before["fields"]},
            "after": {f["field_id"]: message(f, props[f["field_id"]], after["windows"], was[f["field_id"]])
                      for f in after["fields"]}}


if __name__ == "__main__":
    lines = ROOT / "web" / "public" / "data" / "replan_lines.json"
    lines.write_text(json.dumps(replan_lines(), ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {lines}")
    lines = lines.with_name("farmer_lines.json")
    lines.write_text(json.dumps(farmer_lines(), ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {lines}")
    SCENARIOS_OUT.write_text(json.dumps(scenario_seeds(), ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {SCENARIOS_OUT}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(seed(), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT}")
