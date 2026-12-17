"""Best set of fields for one pump (plan section 4.3)."""
import math
from dataclasses import dataclass

from planner import config


@dataclass(frozen=True)
class Job:
    field_id: str
    minutes: int
    deadline: int
    benefit: float


def powered_minutes(clock, windows):
    return sum(max(0, min(clock, b) - a) for a, b in windows)


def choose(jobs, windows, step=config.get("pump", "step_min")):
    """Best set of fields for one pump. Exact, for times in multiples of `step`."""
    total = powered_minutes(10**9, windows) // step
    best = [(0.0, ())] + [None] * total
    for j in sorted(jobs, key=lambda j: (j.deadline, j.field_id)):
        need = math.ceil(j.minutes / step)
        cap = min(total, powered_minutes(j.deadline, windows) // step)
        for t in range(cap, need - 1, -1):
            if best[t - need] is not None:
                value = best[t - need][0] + j.benefit
                if best[t] is None or value > best[t][0] + 1e-12:
                    best[t] = (value, best[t - need][1] + (j,))
    return list(max((b for b in best if b), key=lambda b: b[0])[1])


def run_in_order(jobs, windows):
    """Water jobs one after another in the given order, pausing in power cuts.

    Returns {field_id: (start, end)}. A job that cannot finish before power ends
    is left out. Used to lay out the chosen set (earliest deadline first) and to
    simulate the naive baselines.
    """
    spans = sorted(windows)
    out = {}
    wi = 0
    cursor = spans[0][0] if spans else 0
    for j in jobs:
        left = j.minutes
        start = None
        k = wi
        c = cursor
        while left > 0 and k < len(spans):
            a, b = spans[k]
            c = max(c, a)
            if c >= b:
                k += 1
                continue
            if start is None:
                start = c
            used = min(left, b - c)
            left -= used
            c += used
            if c >= b and left > 0:
                k += 1
        if left > 0:
            continue
        out[j.field_id] = (start, c)
        wi, cursor = k, c
    return out
