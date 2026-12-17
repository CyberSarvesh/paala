"""Paala's expected value, under the same assumptions the simulation scores with."""
import numpy as np

from planner import config, evidence
from planner.benefit import expected_saved

CUT = [(0, 300), (390, 750)]


def total(spans, fields, temps, gain):
    out = 0.0
    for i, f in enumerate(fields):
        if f["field_id"] in spans:
            out += expected_saved(f["value_inr"], temps[:, i].tolist(), config.tcrit_for(f["crop"]),
                                  spans[f["field_id"]][1], gain=gain)
    return out


def test_expected_value_is_the_average_of_the_simulation():
    fields = [{"field_id": "A", "crop": "mustard", "value_inr": 1000, "area_m2": 2000}]
    temps = np.array([[3.0], [1.0], [0.0], [-1.0], [-2.0], [-2.5]] + [[-2.5]] * 7)
    draws = temps[None] + 1.6 * np.random.default_rng(1).standard_normal((200_000, 1, 1))
    for end in (60, 150, 250, 700):
        sampled = evidence.realized(draws, fields, [end], 2.0).mean()
        assert abs(sampled - expected_saved(1000, temps[:, 0].tolist(), -2.0, end, gain=2.0)) < 3.0


def test_paala_is_never_below_a_simple_rule_on_average():
    bad = []
    for amp in config.get("evidence", "amps_c"):
        fields, base = evidence._base_temps(amp)
        for gain in config.get("evidence", "gains_c"):
            for level in [None, *config.get("evidence", "severities_c")]:
                temps = np.asarray(base if level is None else evidence.shift_to_severity(base, level))
                spans = evidence.plans(temps, fields, CUT, gain)
                paala = total(spans["paala"], fields, temps, gain)
                for rule, s in spans.items():
                    other = total(s, fields, temps, gain)
                    if paala < other - 1e-6:
                        bad.append((amp, gain, level, rule, round(paala), round(other)))
    assert not bad, f"{len(bad)} cases below a simple rule: {bad[:6]}"
