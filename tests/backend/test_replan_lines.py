import json
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "web" / "public" / "data"


def test_saved_replan_lines_cover_every_moved_turn():
    lines = json.loads((DATA / "replan_lines.json").read_text(encoding="utf-8"))
    for scenario in json.loads((DATA / "index.json").read_text(encoding="utf-8"))["scenarios"]:
        before, after = (json.loads((DATA / scenario[k]).read_text(encoding="utf-8")) for k in ("before", "after"))
        was = {f["field_id"]: f.get("start_min") for f in before["fields"]}
        moved = [f for f in after["fields"] if f["status"] == "SCHEDULED" and f["start_min"] != was[f["field_id"]]]
        for field in moved:
            assert "नई बारी" in lines[scenario["after"]][field["field_id"]]


def test_saved_farmer_lines_are_exactly_what_the_api_says(call):
    saved = json.loads((DATA / "farmer_lines.json").read_text(encoding="utf-8"))
    village = "sim-m2-x0000abcd"
    for when in ("before", "after"):
        if when == "after":
            call("POST", f"/villages/{village}/events", {"night": "2023-01-15"},
                 {"type": "power_cut", "start_min": 300, "end_min": 390})
        for field_id, line in saved[when].items():
            _, body = call("GET", f"/villages/{village}/fields/{field_id}")
            assert body["field"]["message_hi"] == line
        assert len(saved[when]) == 24
