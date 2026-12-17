import numpy as np

from science.terrain import height_above_low_ground, smooth_dem
from science.site import score_site


def v_valley(n=81, slope=0.2, base=300.0):
    """Valley line runs down the middle column. Pixels are 30 m."""
    x = np.abs(np.arange(n) - n // 2) * 30.0
    return base + slope * np.tile(x, (n, 1))


def test_flat_terrain_is_zero_everywhere():
    h = height_above_low_ground(np.full((50, 50), 312.0), radius_m=500)
    assert np.allclose(h, 0.0)


def test_v_valley_lowest_on_valley_line():
    dem = v_valley()
    h = height_above_low_ground(dem, radius_m=500)
    mid = dem.shape[1] // 2
    # every row is lowest exactly on the valley line, and zero there
    assert (h.argmin(axis=1) == mid).all()
    assert np.allclose(h[:, mid], 0.0)
    # and it rises away from the line
    assert h[40, mid + 5] > h[40, mid + 1] > 0


def test_height_ignores_ground_beyond_radius():
    dem = v_valley()
    h = height_above_low_ground(dem, radius_m=300)  # 10 pixels
    # 30 pixels from the line, the valley floor is out of reach
    # so height is only the drop over 10 pixels: 10 * 30 m * 0.2 = 60 m
    assert np.isclose(h[40, 40 + 30], 60.0)


def test_smoothing_keeps_flat_flat_and_handles_nan():
    dem = np.full((20, 20), 100.0)
    dem[3, 3] = np.nan
    s = smooth_dem(dem)
    assert np.isnan(s[3, 3])
    assert np.allclose(s[~np.isnan(s)], 100.0)


def test_site_score_prefers_cropland_with_relief():
    dem = v_valley()
    crop = np.ones_like(dem, bool)
    flat = np.full_like(dem, 300.0)
    assert score_site(flat, crop) == 0.0
    assert score_site(dem, crop) > score_site(dem, np.zeros_like(crop))
    assert 0.0 <= score_site(dem, crop) <= 1.0
