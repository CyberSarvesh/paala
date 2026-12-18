"""WO-08: the power cut on the live URL. Each visitor replans their own copy of a labelled scenario."""
import json
from pathlib import Path

import pytest

from paala_api.store import DynamoStore
from test_dynamo_store import FakeDynamo

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "web" / "public" / "data"
NIGHT = {"night": "2023-01-15"}
CUT = {"type": "power_cut", "start_min": 300, "end_min": 390}
INDEX = json.loads((DATA / "index.json").read_text(encoding="utf-8"))["scenarios"]


def saved(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def decisions(plan):
    return [(f["field_id"], f["status"], f["start_min"], f["end_min"]) for f in plan["fields"]], plan["totals"]


@pytest.mark.parametrize("scenario", INDEX, ids=lambda s: s["village"])
def test_live_replan_matches_the_map_before_and_after(call, scenario):
    village = f"{scenario['village']}-x0a1b2c3d"
    status, before = call("GET", f"/villages/{village}/plan", NIGHT)
    assert status == 200 and before["village_id"] == village
    assert decisions(before) == decisions(saved(scenario["before"]))
    status, got = call("POST", f"/villages/{village}/events", NIGHT, CUT)
    assert status == 200 and got["duplicate"] is False
    assert decisions(got["plan"]) == decisions(saved(scenario["after"]))


def test_ten_visitors_in_a_row_each_get_a_fresh_power_cut(call):
    for i in range(10):
        status, got = call("POST", f"/villages/sim-m2-x{i:08x}/events", NIGHT, CUT)
        assert (status, got["duplicate"], got["version"]) == (200, False, 2)


@pytest.mark.parametrize("village", ["sim-nothing-x0a1b2c3d", "sim-m2-x123", "nowhere-x0a1b2c3d"])
def test_only_known_scenarios_can_be_copied(call, village):
    assert call("GET", f"/villages/{village}/plan", NIGHT)[0] == 404


def test_visitor_copies_expire_and_real_villages_do_not():
    from paala_api import service

    fake = FakeDynamo()
    db = DynamoStore("t", fake, clock=lambda: 1_000_000)
    service.add_event(db, "sim-m2-x0a1b2c3d", "2023-01-15", CUT)
    assert fake.items and all(item["expires"]["N"] == str(1_000_000 + 86400) for item in fake.items.values())
    fake.items.clear()
    service.get_plan(db, "demo")
    assert fake.items and not any("expires" in item for item in fake.items.values())
