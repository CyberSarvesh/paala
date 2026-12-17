import numpy as np

from science.frost import field_temps, pooling_weight, stability


def test_pooling_weight():
    assert pooling_weight([0, 5, 20, 60]).round(3).tolist() == [0.5, 0.217, -0.236, -0.481]


def test_stability():
    assert stability([0, 0, 100], [0, 2.5, 0], [True] * 3).round(3).tolist() == [1.0, 0.368, 0.0]


def test_stability_is_zero_in_daytime():
    assert stability([0], [0], [False]).tolist() == [0.0]


def test_village_average_is_preserved():
    t = field_temps([2, 2], [1, 0.4], pooling_weight([0, 5, 20, 60]))
    assert np.allclose(t.mean(axis=1), 2)


def test_ground_offset_only_on_still_clear_nights():
    w = pooling_weight([0, 5, 20, 60])
    windy_overcast = stability([100], [8.0], [True])[0]
    still_clear = stability([0], [0.0], [True])[0]
    t = field_temps([2, 2], [windy_overcast, still_clear], w, ground_offset=4.0)
    base = field_temps([2, 2], [windy_overcast, still_clear], w)
    assert np.allclose(t[0], base[0])            # windy overcast hour unchanged
    assert np.allclose(t[1], base[1] - 4.0)      # still clear hour colder by the offset
    assert np.isclose(t[1].mean(), 2 - 4.0)


def test_field_temps_shape_hours_by_fields():
    t = field_temps(np.zeros(13), np.ones(13), pooling_weight(np.arange(24)))
    assert t.shape == (13, 24)
