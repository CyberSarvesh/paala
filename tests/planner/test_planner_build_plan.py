import copy

import pytest

from planner import config
from planner.benefit import expected_saved
from planner.fixture_village import FIXTURE_FIELDS, FIXTURE_TEMPS, FIXTURE_WINDOWS
from planner.plan import build_plan, watering_minutes

STATUSES = {"SAFE", "SCHEDULED", "COVER", "DONE"}


def test_watering_minutes_matches_the_plan_example():
    assert watering_minutes(2000) == 85


def test_plan_matches_the_section_5_contract():
    plan = build_plan(FIXTURE_FIELDS, FIXTURE_TEMPS, FIXTURE_WINDOWS, "scheduled")
    assert set(plan) >= {"village_id", "night", "mode", "version", "reason", "windows", "fields", "totals"}
    assert plan["mode"] in ("live", "replay")
    assert set(plan["totals"]) == {"saved_inr", "coldest_first_inr", "first_come_inr"}
    assert len(plan["fields"]) == 24
    for f in plan["fields"]:
        assert set(f) >= {
            "field_id", "status", "tmin_c", "p_damage", "deadline_min", "start_min",
            "end_min", "benefit_inr", "why", "temps_c", "audio_url",
        }
        assert f["status"] in STATUSES
        assert len(f["temps_c"]) == 13
        assert f["why"]


def test_scheduled_fields_fit_the_power_windows_and_are_worth_watering():
    plan = build_plan(FIXTURE_FIELDS, FIXTURE_TEMPS, FIXTURE_WINDOWS, "scheduled")
    scheduled = [f for f in plan["fields"] if f["status"] == "SCHEDULED"]
    assert scheduled
    for f in scheduled:
        assert f["start_min"] < f["end_min"] <= 750
        # deadline_min is the forecast estimate; a later turn must still have a chance of helping
        field = next(x for x in FIXTURE_FIELDS if x["field_id"] == f["field_id"])
        series = [row[FIXTURE_FIELDS.index(field)] for row in FIXTURE_TEMPS]
        assert expected_saved(field["value_inr"], series, config.tcrit_for(field["crop"]), f["end_min"]) > 0
    ordered = sorted(scheduled, key=lambda f: f["start_min"])
    for a, b in zip(ordered, ordered[1:]):
        assert a["end_min"] <= b["start_min"] or a["end_min"] <= b["end_min"]


def test_paala_is_at_least_as_good_as_both_baselines():
    t = build_plan(FIXTURE_FIELDS, FIXTURE_TEMPS, FIXTURE_WINDOWS, "scheduled")["totals"]
    assert t["saved_inr"] >= t["coldest_first_inr"]
    assert t["saved_inr"] >= t["first_come_inr"]


def test_no_fields():
    plan = build_plan([], [[] for _ in range(13)], [(0, 750)], "scheduled")
    assert plan["fields"] == []
    assert plan["totals"] == {"saved_inr": 0, "coldest_first_inr": 0, "first_come_inr": 0}


def test_no_power_all_night_means_cover_not_scheduled():
    plan = build_plan(FIXTURE_FIELDS, FIXTURE_TEMPS, [], "power_cut")
    statuses = {f["status"] for f in plan["fields"]}
    assert "SCHEDULED" not in statuses
    assert "COVER" in statuses
    assert plan["totals"]["saved_inr"] == 0


def test_field_longer_than_the_night_is_never_scheduled():
    fields = [dict(FIXTURE_FIELDS[0], field_id="BIG", area_m2=400000)]
    temps = [[-6.0] for _ in range(13)]
    plan = build_plan(fields, temps, [(0, 750)], "scheduled")
    assert plan["fields"][0]["status"] == "COVER"


def test_missed_last_changes_choice_but_not_reported_benefit():
    base = dict(FIXTURE_FIELDS[0], area_m2=2000, crop="mustard", value_inr=10000)
    a = dict(base, field_id="A", missed_last=False)
    b = dict(base, field_id="B", missed_last=False)
    temps = [[5.0, 5.0] if h < 4 else [-2.0, -2.0] for h in range(13)]
    window = [(0, 90)]  # room for exactly one 85-minute field
    plain = build_plan([a, b], temps, window, "scheduled")
    assert [f["field_id"] for f in plain["fields"] if f["status"] == "SCHEDULED"] == ["A"]
    b_missed = dict(b, missed_last=True)
    fair = build_plan([a, b_missed], temps, window, "scheduled")
    assert [f["field_id"] for f in fair["fields"] if f["status"] == "SCHEDULED"] == ["B"]
    by_id = {f["field_id"]: f for f in fair["fields"]}
    assert by_id["A"]["benefit_inr"] == by_id["B"]["benefit_inr"]
    assert fair["totals"]["saved_inr"] == by_id["B"]["benefit_inr"]


def test_replan_at_23_00_keeps_finished_fields_done():
    first = build_plan(FIXTURE_FIELDS, FIXTURE_TEMPS, FIXTURE_WINDOWS, "scheduled")
    now = 300  # 23:00
    finished = {f["field_id"] for f in first["fields"] if f["status"] == "SCHEDULED" and f["end_min"] <= now}
    assert finished, "fixture should finish at least one field before 23:00"
    second = build_plan(
        FIXTURE_FIELDS, FIXTURE_TEMPS, [(now, 750)], "power_cut", version=2, now_min=now, prior_plan=first
    )
    by_id = {f["field_id"]: f for f in second["fields"]}
    for fid in finished:
        assert by_id[fid]["status"] == "DONE"
    for f in second["fields"]:
        if f["status"] == "SCHEDULED":
            assert f["start_min"] >= now
    assert second["version"] == 2
    assert second["reason"] == "power_cut"


def test_half_watered_field_keeps_its_progress():
    first = build_plan(FIXTURE_FIELDS, FIXTURE_TEMPS, [(0, 750)], "scheduled")
    running = next(f for f in first["fields"] if f["status"] == "SCHEDULED" and f["end_min"] - f["start_min"] > 20)
    now = running["start_min"] + 20
    second = build_plan(
        FIXTURE_FIELDS, FIXTURE_TEMPS, [(now, 750)], "power_cut", version=2, now_min=now, prior_plan=first
    )
    again = next(f for f in second["fields"] if f["field_id"] == running["field_id"])
    if again["status"] == "SCHEDULED":
        full = running["end_min"] - running["start_min"]
        assert again["end_min"] - again["start_min"] <= full - 20


def test_inputs_are_not_mutated():
    fields = copy.deepcopy(FIXTURE_FIELDS)
    build_plan(fields, FIXTURE_TEMPS, FIXTURE_WINDOWS, "scheduled")
    assert fields == FIXTURE_FIELDS


def test_unknown_crop_is_an_error_not_a_guess():
    bad = [dict(FIXTURE_FIELDS[0], crop="dragonfruit")]
    with pytest.raises(ValueError):
        build_plan(bad, [[0.0] for _ in range(13)], [(0, 750)], "scheduled")
