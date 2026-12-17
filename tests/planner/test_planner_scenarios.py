"""The map's data files come from the real planner, one pair per scenario."""
import json

from planner import scenarios


def test_export_writes_before_and_after_plans_for_each_level(tmp_path):
    scenarios.export(tmp_path)
    index = json.loads((tmp_path / "index.json").read_text(encoding="utf-8"))
    assert [s["level_c"] for s in index["scenarios"]] == [None, 1.5, 1, 0, -1, -2, -3, -4]
    hindsight = index["scenarios"][1]
    assert hindsight["kind"] == "hindsight" and "not a forecast" in hindsight["label"]
    for s in index["scenarios"]:
        before = json.loads((tmp_path / s["before"]).read_text(encoding="utf-8"))
        after = json.loads((tmp_path / s["after"]).read_text(encoding="utf-8"))
        assert before["windows"] == [[0, 750]] and after["windows"] == [[0, 300], [390, 750]]
        assert len(before["fields"]) == len(after["fields"]) == 24
        assert before["mode"] == after["mode"] == "replay"
    assert (tmp_path / "fields.geojson").exists()
