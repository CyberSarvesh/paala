"""Villages the backend knows: the saved demo plan, and the live village the schedule runs for."""
import json
from functools import lru_cache
from pathlib import Path

from planner import config

HERE = Path(__file__).resolve().parent
SEEDS = {"demo": HERE / "seed" / "demo.json"}

# build.py copies data/village/fields.geojson here. In the repo, read the original.
_LIVE_FILES = {
    config.get("backend", "live_village_id"): [
        HERE / "village_data" / "kotputli.geojson",
        HERE.parents[1] / "data" / "village" / "fields.geojson",
    ],
}


def is_live(village):
    return village in _LIVE_FILES


def point(village):
    """Forecast point (lat, lon) for a live village, from config/assumptions.yaml."""
    if not is_live(village):
        raise ValueError(f"No live village called {village!r}")
    lat, lon = config.get("forecast", "point")
    return lat, lon


@lru_cache(maxsize=None)
def _fields(village):
    if not is_live(village):
        raise ValueError(f"No live village called {village!r}")
    for path in _LIVE_FILES[village]:
        if path.is_file():
            fc = json.loads(path.read_text(encoding="utf-8"))
            return json.dumps([f["properties"] for f in fc["features"]])
    raise FileNotFoundError(f"fields for {village!r} not found in {[str(p) for p in _LIVE_FILES[village]]}")


def fields(village):
    return json.loads(_fields(village))


@lru_cache(maxsize=None)
def _seed(village):
    return SEEDS[village].read_text(encoding="utf-8")


def seed(village):
    """{"fields", "temps", "plan"} for a saved village, or None."""
    return json.loads(_seed(village)) if village in SEEDS else None
