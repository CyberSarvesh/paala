import math

import numpy as np

from science.satellite import (clear_mask, coldest_overlap, fit_pooling, local_hour_ist,
                               night_of, pooling_anomaly, spearman, split_nights)


def test_perfect_pattern_scores_one():
    obs = np.linspace(-5, 5, 400)
    assert math.isclose(spearman(obs * 2 + 1, obs), 1.0)
    assert math.isclose(coldest_overlap(obs * 2 + 1, obs), 1.0)


def test_reversed_pattern_scores_minus_one_and_zero_overlap():
    obs = np.linspace(-5, 5, 400)
    assert math.isclose(spearman(-obs, obs), -1.0)
    assert coldest_overlap(-obs, obs) == 0.0


def test_shuffled_pattern_scores_about_chance():
    rng = np.random.default_rng(1)
    obs = rng.normal(size=5000)
    pred = rng.permutation(obs)
    assert abs(spearman(pred, obs)) < 0.05
    assert abs(coldest_overlap(pred, obs) - 0.2) < 0.03


def test_uniform_prediction_is_undefined():
    obs = np.arange(100.0)
    assert math.isnan(spearman(np.full(100, 3.0), obs))
    assert math.isnan(coldest_overlap(np.full(100, 3.0), obs))


def test_nan_pixels_are_ignored():
    obs = np.array([1.0, 2, 3, 4, np.nan, 6, 7, 8, 9, 10])
    pred = np.array([1.0, 2, 3, 4, 5, np.nan, 7, 8, 9, 10])
    assert math.isclose(spearman(pred, obs), 1.0)


def test_clear_mask_needs_clear_good_land_and_finite_lst():
    lst = np.array([280.0, 281, np.nan, 282, 283, 284])
    cloud = np.array([0, 1, 0, 0, 0, 0])
    water = np.array([0, 0, 0, 1, 0, 0])
    qc = np.array([0b00, 0b00, 0b00, 0b00, 0b11, 0b01])   # bits 0-1: 0 best, 1 nominal, 3 not produced
    assert clear_mask(lst, cloud, water, qc).tolist() == [True, False, False, False, False, True]


def test_local_hour_and_night():
    # 2023-01-15 20:00 UTC is 01:30 IST on 16 Jan, which belongs to the night of 15 Jan
    assert local_hour_ist("2023-01-15T20:00:00Z") == 1.5
    assert night_of("2023-01-15T20:00:00Z") == "2023-01-15"
    # 17:00 UTC is 22:30 IST the same evening
    assert night_of("2023-01-15T17:00:00Z") == "2023-01-15"


def test_split_alternates_by_night_and_is_independent_of_scores():
    nights = ["2021-01-03", "2020-12-20", "2022-02-01", "2021-01-03", "2023-01-15"]
    split = split_nights(nights)
    assert split == {"2020-12-20": "tune", "2021-01-03": "test", "2022-02-01": "tune", "2023-01-15": "test"}


def test_pooling_anomaly_averages_to_zero():
    a = pooling_anomaly(np.array([0.0, 5, 20, 60]), stab=0.8, amp=3.0, h0=15.0)
    assert abs(a.mean()) < 1e-12
    assert a[0] < a[-1]          # low ground colder


def test_fit_recovers_known_pooling():
    rng = np.random.default_rng(0)
    scenes = []
    for stab in (0.5, 0.8, 1.0):
        h = rng.uniform(0, 30, 500)
        obs = 270 + pooling_anomaly(h, stab, amp=4.0, h0=8.0) + rng.normal(0, 0.05, 500)
        scenes.append((h, obs, stab))
    amp, h0, _ = fit_pooling(scenes, h0_grid=[4.0, 8.0, 15.0, 30.0])
    assert h0 == 8.0
    assert abs(amp - 4.0) < 0.1
