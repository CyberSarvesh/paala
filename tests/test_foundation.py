from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_every_assumption_has_a_value_and_a_source():
    data = yaml.safe_load((ROOT / "config" / "assumptions.yaml").read_text(encoding="utf-8"))
    assert data, "assumptions.yaml is empty"
    count = 0
    for group, items in data.items():
        for name, item in items.items():
            count += 1
            assert "value" in item, f"{group}.{name} has no value"
            source = str(item.get("source", ""))
            assert source == "ASSUMPTION" or source.startswith("http"), f"{group}.{name} has no source"
    assert count >= 15
