"""What watering is worth (plan section 4.2)."""
import math

from planner import config

SIGMA = config.get("damage", "sigma_c")
GAIN = config.get("damage", "gain_c")
MARGIN = config.get("pump", "deadline_margin_c")


def phi(z):
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def p_damage(tmin, tcrit, sigma=SIGMA):
    return phi((tcrit - tmin) / sigma)


def benefit(value, tmin, tcrit, gain=GAIN, sigma=SIGMA):
    return value * (p_damage(tmin, tcrit, sigma) - p_damage(tmin + gain, tcrit, sigma))


def expected_saved(value, temps, tcrit, end, gain=GAIN, sigma=SIGMA, margin=MARGIN):
    """Expected crop value saved by watering that finishes at minute `end`, when the night turns out
    as forecast `temps` (hourly from 18:00) plus one unknown error drawn from N(0, sigma).

    Saved means: the field would be damaged unwatered (low + error <= tcrit), watering lifts it above
    tcrit, and the water arrived before the actual temperature first came within `margin` of tcrit.
    This is exactly what planner.evidence counts, averaged over the error.
    """
    low = min(temps)
    before = min((t for h, t in enumerate(temps) if h * 60 < end), default=math.inf)
    worst = max(tcrit - gain - low, tcrit + margin - before)  # the error must be above this
    return value * max(0.0, phi((tcrit - low) / sigma) - phi(worst / sigma))
