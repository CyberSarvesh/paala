import itertools
import random

from planner.benefit import benefit, p_damage
from planner.schedule import Job, best_order, powered_minutes, run_in_order

J = [Job("A", 60, 60, 10), Job("B", 60, 120, 9), Job("C", 120, 120, 15), Job("D", 60, 240, 4)]


def test_full_power():
    assert [j.field_id for j in best_order(J, [(0, 240)])] == ["A", "B", "D"]


def test_power_cut():
    assert [j.field_id for j in best_order(J, [(0, 60), (120, 240)])] == ["A", "D"]


def test_hump():
    assert benefit(100, -3, -2) > 4 * benefit(100, 0, -2)
    assert benefit(100, -3, -2) > 4 * benefit(100, -6, -2)


def test_hump_rupee_values_from_the_plan():
    assert round(benefit(100, 1, -2)) == 3
    assert round(benefit(100, -3, -2)) == 47
    assert round(benefit(100, -7, -2)) == 3


def test_p_damage_is_half_at_tcrit():
    assert abs(p_damage(-2.0, -2.0) - 0.5) < 1e-12


def brute_force(jobs, windows):
    """Independent check: try every subset, test feasibility in deadline order."""
    best = 0.0
    for r in range(len(jobs) + 1):
        for subset in itertools.combinations(jobs, r):
            used = 0
            ok = True
            for j in sorted(subset, key=lambda j: (j.deadline, j.field_id)):
                used += j.minutes
                if used > powered_minutes(j.deadline, windows):
                    ok = False
                    break
            if ok:
                best = max(best, sum(j.benefit for j in subset))
    return best


def random_case(rng, off_grid):
    jobs = [
        Job(f"F{i}", 5 * rng.randint(1, 30), 5 * rng.randint(1, 100), rng.randint(1, 100) + rng.random())
        for i in range(9)
    ]
    windows = []
    t = 0
    for _ in range(rng.randint(1, 3)):
        a = t + (rng.randint(0, 40) if off_grid else 5 * rng.randint(0, 8))
        b = a + (rng.randint(5, 200) if off_grid else 5 * rng.randint(1, 40))
        windows.append((a, b))
        t = b
    return jobs, windows


def test_best_order_matches_brute_force_on_200_random_cases():
    rng = random.Random(2026)
    for _ in range(200):
        jobs, windows = random_case(rng, off_grid=False)
        got = sum(j.benefit for j in best_order(jobs, windows))
        assert abs(got - brute_force(jobs, windows)) < 1e-9, (jobs, windows)


def test_best_order_matches_brute_force_with_off_grid_power_cuts():
    rng = random.Random(7)
    for _ in range(200):
        jobs, windows = random_case(rng, off_grid=True)
        got = sum(j.benefit for j in best_order(jobs, windows))
        assert abs(got - brute_force(jobs, windows)) < 1e-9, (jobs, windows)


def test_best_order_with_no_jobs_or_no_power():
    assert best_order([], [(0, 100)]) == []
    assert best_order(J, []) == []


def test_best_order_matches_every_permutation_when_value_fades_over_time():
    rng = random.Random(11)
    for _ in range(60):
        jobs, windows = random_case(rng, off_grid=True)
        jobs = jobs[:5]

        def value(j, end):
            return j.benefit if end <= j.deadline else j.benefit * 0.4 if end <= j.deadline + 60 else 0.0

        def total(order):
            return sum(value(next(j for j in order if j.field_id == f), end)
                       for f, (_, end) in run_in_order(order, windows).items())

        best = max(total(p) for p in itertools.permutations(jobs))
        assert abs(total(best_order(jobs, windows, value)) - best) < 1e-9, (jobs, windows)
