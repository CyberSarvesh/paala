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
