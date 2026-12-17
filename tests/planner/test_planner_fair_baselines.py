"""All three strategies pick from the same at-risk fields, so only the order differs."""
from planner.plan import build_plan


def test_safe_fields_do_not_count_for_any_strategy():
    fields = [
        {"field_id": f"F{i:02d}", "crop": "mustard", "area_m2": 2000, "value_inr": 18000, "missed_last": False}
        for i in range(8)
    ]
    temps = [[1.0] * 8 for _ in range(13)]  # every field is SAFE (about 3% damage chance)
    totals = build_plan(fields, temps, [(0, 750)], "scheduled")["totals"]
    assert totals == {"saved_inr": 0, "coldest_first_inr": 0, "first_come_inr": 0}


def test_replan_scores_the_naive_rules_over_the_whole_night_on_their_own():
    fields = [
        {"field_id": f"F{i:02d}", "crop": "mustard", "area_m2": 2000, "value_inr": 18000 + i * 1000,
         "missed_last": False}
        for i in range(12)
    ]
    temps = [[-2.0 - i * 0.1 for i in range(12)] if h >= 9 else [3.0] * 12 for h in range(13)]
    cut = [(0, 300), (390, 750)]
    before = build_plan(fields, temps, [(0, 750)], "scheduled")
    replan = build_plan(fields, temps, cut, "power_cut", now_min=300, prior_plan=before)["totals"]
    fresh = build_plan(fields, temps, cut, "scheduled")["totals"]
    assert replan["coldest_first_inr"] == fresh["coldest_first_inr"]
    assert replan["first_come_inr"] == fresh["first_come_inr"]
