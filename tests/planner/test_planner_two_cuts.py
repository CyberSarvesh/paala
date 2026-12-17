"""A second power cut must not forget water given before the first one."""
from planner.plan import build_plan

FIELD = {"field_id": "F01", "crop": "mustard", "area_m2": 2000, "value_inr": 18000, "missed_last": False}
TEMPS = [[2.0]] * 9 + [[-3.0]] * 4   # damaging cold from minute 540; the field needs 85 minutes


def one(plan):
    return plan["fields"][0]


def test_two_cuts_keep_all_water_already_given():
    first = build_plan([FIELD], TEMPS, [(0, 750)], "scheduled")
    assert (one(first)["start_min"], one(first)["end_min"]) == (0, 85)

    # cut at minute 30 until 100: 30 minutes are done, 55 remain
    second = build_plan([FIELD], TEMPS, [(0, 30), (100, 750)], "power_cut", now_min=30, prior_plan=first)
    assert (one(second)["start_min"], one(second)["end_min"]) == (100, 155)

    # second cut at minute 120 until 200: 30 + 20 minutes are done, 35 remain
    third = build_plan(
        [FIELD], TEMPS, [(0, 30), (100, 120), (200, 750)], "power_cut", now_min=120, prior_plan=second
    )
    assert (one(third)["start_min"], one(third)["end_min"]) == (200, 235)


def test_water_is_remembered_when_the_remainder_has_not_restarted():
    first = build_plan([FIELD], TEMPS, [(0, 750)], "scheduled")
    second = build_plan([FIELD], TEMPS, [(0, 30), (100, 750)], "power_cut", now_min=30, prior_plan=first)
    third = build_plan(
        [FIELD], TEMPS, [(0, 30), (200, 750)], "power_cut", now_min=60, prior_plan=second
    )
    assert (one(third)["start_min"], one(third)["end_min"]) == (200, 255)
