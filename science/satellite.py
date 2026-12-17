"""WO-04 scoring: compare a predicted cold pattern with an ECOSTRESS surface temperature pattern.

Pure functions only. The download and the run are in science/proof.py.
"""
from datetime import datetime, timedelta, timezone

import numpy as np
from scipy import stats

from science.frost import pooling_weight

IST = timezone(timedelta(hours=5, minutes=30))
COLD_SHARE = 0.20       # coldest 20% of pixels, section 6 WO-04
TIE_SEED = 0            # random tie-break for coldest_overlap (ASSUMPTION)


def _pair(pred, obs):
    pred = np.asarray(pred, float).ravel()
    obs = np.asarray(obs, float).ravel()
    ok = np.isfinite(pred) & np.isfinite(obs)
    return pred[ok], obs[ok]


def spearman(pred, obs):
    """Spearman rank correlation over pixels where both are finite. NaN if either is constant."""
    p, o = _pair(pred, obs)
    if p.size < 3 or np.ptp(p) == 0 or np.ptp(o) == 0:
        return float("nan")
    return float(stats.spearmanr(p, o).statistic)


def _coldest(values, k, rng):
    order = rng.permutation(values.size)           # random tie-break
    return set(order[np.argsort(values[order], kind="stable")[:k]].tolist())


def coldest_overlap(pred, obs, share=COLD_SHARE, seed=TIE_SEED):
    """Share of the satellite's coldest `share` of pixels that are also in the predicted coldest `share`.

    Chance is `share`. NaN if the prediction is constant (it cannot name a coldest set).
    """
    p, o = _pair(pred, obs)
    k = int(round(share * p.size))
    if k == 0 or np.ptp(p) == 0:
        return float("nan")
    rng = np.random.default_rng(seed)
    return len(_coldest(p, k, rng) & _coldest(o, k, rng)) / k


def clear_mask(lst, cloud, water, qc):
    """Pixels usable for comparison: finite LST, cloud flag 0, not water, QC bits 0-1 best (0) or nominal (1)."""
    lst = np.asarray(lst, float)
    qc = np.asarray(qc).astype(np.int64)
    return (np.isfinite(lst) & (np.asarray(cloud) == 0) & (np.asarray(water) == 0)
            & ((qc & 0b11) <= 1))


def _utc(ts):
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(timezone.utc)


def local_hour_ist(ts):
    """Local IST clock hour as a float, e.g. 01:30 -> 1.5."""
    t = _utc(ts).astimezone(IST)
    return t.hour + t.minute / 60 + t.second / 3600


def night_of(ts):
    """The evening date a night-time scene belongs to (scenes before noon belong to the previous evening)."""
    t = _utc(ts).astimezone(IST)
    d = t.date() if t.hour >= 12 else t.date() - timedelta(days=1)
    return d.isoformat()


def split_nights(nights):
    """Sort distinct nights by date and alternate tune, test, tune, ... Uses dates only, never scores."""
    return {n: ("tune" if i % 2 == 0 else "test") for i, n in enumerate(sorted(set(nights)))}


def pooling_anomaly(height_m, stab, amp, h0):
    """Model's pixel temperature minus the area mean (section 4.1 pooling term only)."""
    return -amp * stab * pooling_weight(height_m, h0)


def fit_pooling(scenes, h0_grid):
    """Least-squares fit of amp and h0 to observed anomalies.

    scenes: list of (height_m, observed_temp, stability). Observed anomaly = observed - its mean.
    For each h0 the best amp is closed form; the h0 with the lowest squared error wins.
    Returns (amp, h0, rmse).
    """
    best = None
    for h0 in h0_grid:
        xs, ys = [], []
        for h, obs, stab in scenes:
            h, obs = np.asarray(h, float), np.asarray(obs, float)
            ok = np.isfinite(h) & np.isfinite(obs)
            xs.append(-stab * pooling_weight(h[ok], h0))
            ys.append(obs[ok] - obs[ok].mean())
        x, y = np.concatenate(xs), np.concatenate(ys)
        amp = float(x @ y / (x @ x)) if x @ x > 0 else 0.0
        rmse = float(np.sqrt(np.mean((y - amp * x) ** 2)))
        if best is None or rmse < best[2]:
            best = (amp, float(h0), rmse)
    return best
