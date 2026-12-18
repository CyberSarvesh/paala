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
