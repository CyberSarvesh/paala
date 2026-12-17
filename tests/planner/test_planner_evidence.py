"""WO-09: simulation of Paala against simple rules. Crop values are made up; results are simulation."""
import numpy as np

from planner import evidence
from planner.schedule import Job


def _fields(n=2, crop="mustard", area=2000, value=10000):
    return [{"field_id": f"F{i}", "crop": crop, "area_m2": area, "value_inr": value} for i in range(n)]


def test_shift_sets_village_mean_minimum():
    base = np.array([[3.0, 5.0], [0.0, 2.0], [1.0, 4.0]])   # minima 0 and 2, mean 1
    out = evidence.shift_to_severity(base, -4.0)
    assert np.isclose(out.min(axis=0).mean(), -4.0)
    assert np.allclose(out - base, out[0, 0] - base[0, 0])   # whole night moved together


def test_realized_saves_only_when_watering_changes_the_outcome_and_is_on_time():
    fields = _fields(3)
    # actual minima: +1 (safe), -2.8 (damaged, +2 saves it), -8 (lost either way)
    series = np.array([[5, 5, 5], [1, -2.8, -8]], float)
    actual = series[None, :, :]                       # one draw, 2 hours, 3 fields
    ends = np.array([50, 50, 50.0])                   # watered by minute 50, before the 60 min deadline
    got = evidence.realized(actual, fields, ends, gain=2.0)
    assert got.tolist() == [10000.0]
    late = evidence.realized(actual, fields, ends + 1000, gain=2.0)
    assert late.tolist() == [0.0]


def test_zero_error_paala_beats_coldest_first_on_the_hump():
    # F0 is far too cold to save, F1 is in the useful range. One pump, power for one field only.
    fields = _fields(2, area=1000)   # 48 minutes each
    temps = np.array([[4.0, 4.0]] * 6 + [[-7.0, -2.6]] * 7)
    res = evidence.simulate(temps, fields, [(0, 60)], gain=2.0, sigma=0.0, n=3,
                            seed=1, error_model="shared")
    assert res["paala"].mean() > res["coldest_first"].mean()
    assert res["paala"].mean() == 10000.0


def test_fixed_seed_gives_same_numbers():
    fields = _fields(4)
    temps = np.array([[3.0, 3.0, 3.0, 3.0]] + [[-1.5, -2.5, -3.5, -5.0]] * 12)
    a = evidence.simulate(temps, fields, [(0, 300), (390, 750)], 2.0, 1.6, 50, 7, "shared")
    b = evidence.simulate(temps, fields, [(0, 300), (390, 750)], 2.0, 1.6, 50, 7, "shared")
    assert all(np.array_equal(a[k], b[k]) for k in a)
    assert set(a) == {"paala", "coldest_first", "earliest_deadline", "first_come"}


def test_all_rules_pick_from_the_same_at_risk_fields():
    fields = _fields(3)
    temps = np.array([[3.0] * 3] + [[2.0, -2.5, -9.0]] * 12)   # F0 safe
    jobs = evidence.at_risk_jobs(temps, fields, gain=2.0)
    assert [j.field_id for j in jobs] == ["F1", "F2"]
    assert all(isinstance(j, Job) for j in jobs)
