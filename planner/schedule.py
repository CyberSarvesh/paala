"""Best fields, in the best order, for one pump (plan section 4.3)."""
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Job:
    field_id: str
    minutes: int
    deadline: int
    benefit: float


def powered_minutes(clock, windows):
    return sum(max(0, min(clock, b) - a) for a, b in windows)


def wall_clock(work, windows):
    """Minute at which `work` minutes of pumping are finished, pausing in power cuts."""
    for a, b in sorted(windows):
        if work <= b - a:
            return a + work
        work -= b - a
    return None


def best_order(jobs, windows, value=None):
    """The fields to water, in order, with the largest total value(job, end minute).

    Exact. value must not grow as `end` gets later, so the pump never gains by waiting, and the
    minute a set of jobs ends does not depend on their order. That allows a search over sets.
    By default a job is worth its benefit if it ends by its deadline, else nothing.
    """
    value = value or (lambda j, end: j.benefit if end <= j.deadline else 0.0)
    total = powered_minutes(10**9, windows)
    jobs = sorted(jobs, key=lambda j: (j.deadline, j.field_id))
    if len(jobs) > 24:
        raise ValueError(f"best_order handles up to 24 jobs, got {len(jobs)}")
    ends = [wall_clock(w, windows) for w in range(total + 1)]
    gain = []
    for j in jobs:
        table = np.zeros(total + 1)
        for w in range(j.minutes, total + 1):
            table[w] = value(j, ends[w])
        gain.append(table)

    size = 1 << len(jobs)
    best = np.full(size, -1.0)
    best[0] = 0.0
    last = np.full(size, -1, np.int8)
    used = np.zeros(size, np.int16)
    layer = np.zeros(1, np.int64)
    top, top_mask = 0.0, 0
    while layer.size:
        found = []
        for i in reversed(range(len(jobs))):  # ties keep the latest deadline last
            src = layer[(layer & (1 << i) == 0) & (used[layer] + jobs[i].minutes <= total)]
            work = used[src] + jobs[i].minutes
            add = gain[i][work]
            src, work, add = src[add > 0], work[add > 0], add[add > 0]
            dst = src | (1 << i)
            cand = best[src] + add
            better = cand > best[dst] + 1e-9
            dst = dst[better]
            found.append(dst[best[dst] < 0])
            best[dst] = cand[better]
            last[dst] = i
            used[dst] = work[better]
        layer = np.unique(np.concatenate(found)) if found else np.zeros(0, np.int64)
        if layer.size:
            k = int(np.argmax(best[layer]))
            if best[layer[k]] > top + 1e-9:
                top, top_mask = float(best[layer[k]]), int(layer[k])
    order = []
    while top_mask:
        i = int(last[top_mask])
        order.append(jobs[i])
        top_mask &= ~(1 << i)
    return order[::-1]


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
