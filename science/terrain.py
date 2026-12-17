"""Terrain: how far each pixel sits above the nearby low ground.

Cold air drains downhill on calm clear nights and pools in low spots (FAO, chapter 6).
"""
import numpy as np
from scipy import ndimage

PIXEL_M = 30.0          # Copernicus GLO-30 spacing, about 30 m
SMOOTH_SIGMA_PX = 1.0   # light smoothing, the DSM includes trees and buildings (ASSUMPTION)


def smooth_dem(dem, sigma_px=SMOOTH_SIGMA_PX):
    """Light Gaussian smoothing that leaves NaN pixels as NaN and does not drag edges."""
    dem = np.asarray(dem, float)
    valid = ~np.isnan(dem)
    filled = np.where(valid, dem, 0.0)
    num = ndimage.gaussian_filter(filled, sigma_px, mode="nearest")
    den = ndimage.gaussian_filter(valid.astype(float), sigma_px, mode="nearest")
    with np.errstate(invalid="ignore", divide="ignore"):
        out = num / den
    out[~valid] = np.nan
    return out


def _disk(radius_px):
    r = int(np.floor(radius_px))
    y, x = np.mgrid[-r:r + 1, -r:r + 1]
    return x * x + y * y <= radius_px * radius_px


def height_above_low_ground(dem, radius_m=500, pixel_m=PIXEL_M):
    """Height (m) of each pixel above the lowest ground within `radius_m`.

    0 on the local low ground, larger on slopes and ridges. NaN stays NaN.
    """
    dem = np.asarray(dem, float)
    valid = ~np.isnan(dem)
    filled = np.where(valid, dem, np.inf)
    low = ndimage.minimum_filter(filled, footprint=_disk(radius_m / pixel_m), mode="nearest")
    h = dem - low
    h[~valid] = np.nan
    return h
