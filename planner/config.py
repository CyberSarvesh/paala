"""Reads constants from config/assumptions.yaml so no number is hard-coded twice."""
from functools import lru_cache
from pathlib import Path

import yaml

_PATH = Path(__file__).resolve().parents[1] / "config" / "assumptions.yaml"


@lru_cache(maxsize=1)
def _data():
    return yaml.safe_load(_PATH.read_text(encoding="utf-8"))


def get(group, name):
    return _data()[group][name]["value"]


def tcrit_for(crop):
    key = f"tcrit_{crop}_c"
    if key not in _data()["damage"]:
        raise ValueError(f"No critical temperature in config/assumptions.yaml for crop {crop!r}")
    return _data()["damage"][key]["value"]
