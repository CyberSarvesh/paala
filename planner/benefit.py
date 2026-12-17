"""What watering is worth (plan section 4.2)."""
import math

from planner import config

SIGMA = config.get("damage", "sigma_c")
GAIN = config.get("damage", "gain_c")


def phi(z):
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def p_damage(tmin, tcrit, sigma=SIGMA):
    return phi((tcrit - tmin) / sigma)


def benefit(value, tmin, tcrit, gain=GAIN, sigma=SIGMA):
    return value * (p_damage(tmin, tcrit, sigma) - p_damage(tmin + gain, tcrit, sigma))
