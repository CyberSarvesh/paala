"""Score a candidate village box: mostly cropland, with relief between fields."""
import numpy as np

from science.terrain import height_above_low_ground

MIN_RELIEF_M = 15.0     # config/assumptions.yaml frost.min_relief_m
RADIUS_M = 500          # config/assumptions.yaml frost.terrain_radius_m


def field_relief(dem, cropland, radius_m=RADIUS_M):
    """Spread of height above low ground across cropland: 95th minus 5th percentile (m)."""
    h = height_above_low_ground(dem, radius_m)
    vals = h[np.asarray(cropland, bool) & ~np.isnan(h)]
    if vals.size < 10:
        return 0.0
    p5, p95 = np.percentile(vals, [5, 95])
    return float(p95 - p5)


def score_site(dem, cropland, radius_m=RADIUS_M, min_relief_m=MIN_RELIEF_M):
    """0 to 1. Cropland fraction times relief between fields, capped at `min_relief_m`."""
    crop = np.asarray(cropland, bool)
    frac = float(crop.mean()) if crop.size else 0.0
    relief = field_relief(dem, crop, radius_m)
    return frac * min(relief / min_relief_m, 1.0)
