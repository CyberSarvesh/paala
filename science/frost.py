"""Frost model (plan section 4.1, plus the WO-02 ground offset).

field_temp = t2m - amp * stab * weight - ground_offset * stab

The pooling term averages to zero across the village. ground_offset defaults to 0 and is only
set from WO-04 satellite evidence; runs report a sweep instead.
"""
import numpy as np

WIND_SCALE_MS = 2.5   # config/assumptions.yaml frost.wind_scale_ms
H0_M = 15.0           # frost.h0_m
AMP_C = 3.0           # frost.amp_c
GROUND_OFFSET_C = 0.0  # frost.ground_offset_c


def stability(cloud_pct, wind_ms, is_night):
    calm = np.exp(-(np.asarray(wind_ms, float) / WIND_SCALE_MS) ** 2)
    return np.where(is_night, (1 - np.asarray(cloud_pct, float) / 100) * calm, 0.0)


def pooling_weight(height_m, h0=H0_M):
    w = np.exp(-np.asarray(height_m, float) / h0)
    return w - np.nanmean(w)


def field_temps(t2m, stab, weight, amp=AMP_C, ground_offset=GROUND_OFFSET_C):
    """rows = hours, columns = fields"""
    t2m = np.asarray(t2m, float)[:, None]
    stab = np.asarray(stab, float)[:, None]
    return t2m - amp * stab * np.asarray(weight, float)[None, :] - ground_offset * stab
