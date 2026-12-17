"""The three API calls from plan section 5, run against the saved demo plan (fixture village)."""
import pytest

CUT = {"type": "power_cut", "start_min": 300, "end_min": 390}


# ---------- GET /villages/{id}/plan ----------

def test_get_plan_returns_the_saved_demo_plan(call):
    status, plan = call("GET", "/villages/demo/plan", {"night": "2023-01-15"})
    assert status == 200
    assert plan["village_id"] == "demo"
    assert plan["night"] == "2023-01-15"
    assert plan["mode"] == "replay"
    assert plan["version"] == 1
    assert plan["windows"] == [[0, 750]]
    assert len(plan["fields"]) == 24
    assert all(len(f["temps_c"]) == 13 for f in plan["fields"])
    assert set(plan["totals"]) == {"saved_inr", "coldest_first_inr", "first_come_inr"}
    assert plan["stale"] is False


def test_get_plan_without_night_gives_the_latest_night(call):
    status, plan = call("GET", "/villages/demo/plan")
    assert status == 200
    assert plan["night"] == "2023-01-15"


@pytest.mark.parametrize("night", ["2023-1-15", "yesterday", "2023-02-30", "2023-01-15T00:00", ""])
def test_get_plan_bad_night_is_400(call, night):
    status, body = call("GET", "/villages/demo/plan", {"night": night})
    assert status == 400
    assert "YYYY-MM-DD" in body["message"]


def test_get_plan_unknown_night_is_404(call):
    status, body = call("GET", "/villages/demo/plan", {"night": "2023-01-16"})
    assert status == 404
    assert "2023-01-16" in body["message"]


def test_get_plan_unknown_village_is_404(call):
    status, body = call("GET", "/villages/nowhere/plan", {"night": "2023-01-15"})
    assert status == 404
    assert "nowhere" in body["message"]


@pytest.mark.parametrize("village", ["DEMO!", "a" * 60, "a.b", "x y"])
def test_get_plan_bad_village_id_is_400(call, village):
    status, body = call("GET", f"/villages/{village}/plan", {"night": "2023-01-15"})
    assert status == 400
    assert body["message"]


# ---------- GET /villages/{id}/fields/{field_id} ----------

def test_get_field_gives_one_farmers_answer_and_audio_link(call):
    status, body = call("GET", "/villages/demo/fields/F01")
    assert status == 200
    assert body["village_id"] == "demo"
    assert body["mode"] == "replay"
    assert body["version"] == 1
    f = body["field"]
    assert f["field_id"] == "F01"
    assert f["farmer"] == "Fixture farmer (fictional)"
    assert f["crop"] in ("mustard", "potato")
    assert f["status"] in ("SAFE", "SCHEDULED", "COVER", "DONE")
    assert "audio_url" in f
    assert f["why"]


def test_get_field_unknown_is_404(call):
    status, body = call("GET", "/villages/demo/fields/F99")
    assert status == 404
    assert "F99" in body["message"]


def test_get_field_bad_id_is_400(call):
    status, body = call("GET", "/villages/demo/fields/F01;drop")
    assert status == 400


# ---------- POST /villages/{id}/events ----------

def test_power_cut_replans_and_returns_the_new_version(call):
    status, body = call("POST", "/villages/demo/events", body=CUT)
    assert status == 200
    assert body["version"] == 2
    assert body["duplicate"] is False
    plan = body["plan"]
    assert plan["reason"] == "power_cut"
    assert plan["windows"] == [[0, 300], [390, 750]]
    for f in plan["fields"]:
        if f["status"] == "SCHEDULED":
            assert not (300 <= f["start_min"] < 390)   # nothing starts while the power is off
    status, latest = call("GET", "/villages/demo/plan", {"night": "2023-01-15"})
    assert latest["version"] == 2
    assert latest["windows"] == [[0, 300], [390, 750]]


def test_power_cut_keeps_fields_finished_before_the_cut_done(call):
    _, before = call("GET", "/villages/demo/plan", {"night": "2023-01-15"})
    finished = {f["field_id"] for f in before["fields"] if f["status"] == "SCHEDULED" and f["end_min"] <= 300}
    assert finished
    _, body = call("POST", "/villages/demo/events", body=CUT)
    after = {f["field_id"]: f["status"] for f in body["plan"]["fields"]}
    assert all(after[fid] == "DONE" for fid in finished)


def test_same_event_twice_gives_one_cut(call):
    _, first = call("POST", "/villages/demo/events", body=CUT)
    status, again = call("POST", "/villages/demo/events", body=CUT)
    assert status == 200
    assert again["duplicate"] is True
    assert again["version"] == first["version"] == 2
    _, latest = call("GET", "/villages/demo/plan", {"night": "2023-01-15"})
    assert latest["version"] == 2
    assert latest["windows"] == [[0, 300], [390, 750]]


def test_two_different_cuts_both_apply(call):
    call("POST", "/villages/demo/events", body=CUT)
    status, body = call("POST", "/villages/demo/events", body={"type": "power_cut", "start_min": 450, "end_min": 500})
    assert status == 200
    assert body["version"] == 3
    assert body["plan"]["windows"] == [[0, 300], [390, 450], [500, 750]]


def test_overlapping_second_cut_merges(call):
    call("POST", "/villages/demo/events", body=CUT)
    _, body = call("POST", "/villages/demo/events", body={"type": "power_cut", "start_min": 350, "end_min": 420})
    assert body["plan"]["windows"] == [[0, 300], [420, 750]]


def test_cut_earlier_than_the_last_one_is_400(call):
    call("POST", "/villages/demo/events", body=CUT)
    status, body = call("POST", "/villages/demo/events", body={"type": "power_cut", "start_min": 100, "end_min": 150})
    assert status == 400
    assert "300" in body["message"]


@pytest.mark.parametrize("bad, words", [
    ({"type": "flood", "start_min": 300, "end_min": 390}, "power_cut"),
    ({"start_min": 300, "end_min": 390}, "power_cut"),
    ({"type": "power_cut", "start_min": 390, "end_min": 300}, "before"),
    ({"type": "power_cut", "start_min": 300, "end_min": 300}, "before"),
    ({"type": "power_cut", "start_min": -5, "end_min": 30}, "0"),
    ({"type": "power_cut", "start_min": 300, "end_min": 800}, "750"),
    ({"type": "power_cut", "start_min": "300", "end_min": 390}, "whole number"),
    ({"type": "power_cut", "start_min": 300.5, "end_min": 390}, "whole number"),
    ({"type": "power_cut", "start_min": True, "end_min": 390}, "whole number"),
    ({"type": "power_cut", "start_min": 300}, "end_min"),
    ([1, 2], "JSON object"),
])
def test_bad_event_is_400_with_a_readable_message(call, bad, words):
    status, body = call("POST", "/villages/demo/events", body=bad)
    assert status == 400
    assert words in body["message"]
    _, latest = call("GET", "/villages/demo/plan", {"night": "2023-01-15"})
    assert latest["version"] == 1


@pytest.mark.parametrize("raw", ["{not json", "", "x" * 5000])
def test_unreadable_body_is_400(call, raw):
    status, body = call("POST", "/villages/demo/events", raw_body=raw)
    assert status == 400
    assert body["message"]


def test_missing_body_is_400(call):
    status, body = call("POST", "/villages/demo/events")
    assert status == 400


def test_event_for_unknown_night_is_404(call):
    status, body = call("POST", "/villages/demo/events", query={"night": "2023-01-20"}, body=CUT)
    assert status == 404


def test_field_answer_follows_the_replan(call):
    _, body = call("POST", "/villages/demo/events", body=CUT)
    _, field = call("GET", "/villages/demo/fields/F01")
    assert field["version"] == body["version"]
    assert field["field"]["status"] == {f["field_id"]: f["status"] for f in body["plan"]["fields"]}["F01"]


def test_unknown_route_is_404(call):
    status, body = call("DELETE", "/villages/demo/plan")
    assert status == 404


def test_crash_after_saving_event_is_retried_not_dropped(call, store, monkeypatch):
    """If the replan dies after the event is saved, sending the event again must still apply it."""
    from paala_api import service

    real = service.build_plan

    def boom(*a, **k):
        raise RuntimeError("lambda died")

    monkeypatch.setattr(service, "build_plan", boom)
    status, _ = call("POST", "/villages/demo/events", body=CUT)
    assert status == 500
    monkeypatch.setattr(service, "build_plan", real)
    status, body = call("POST", "/villages/demo/events", body=CUT)
    assert status == 200
    assert body["version"] == 2
    assert body["plan"]["windows"] == [[0, 300], [390, 750]]


def test_internal_error_does_not_leak_details(call, monkeypatch):
    from paala_api import service

    monkeypatch.setattr(service, "build_plan", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("secret path C:/x")))
    status, body = call("POST", "/villages/demo/events", body=CUT)
    assert status == 500
    assert "secret" not in body["message"]
