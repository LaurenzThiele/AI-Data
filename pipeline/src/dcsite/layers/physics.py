"""Pure, vectorised physical formulas used to derive indicators (unit-tested).

All functions operate on NumPy arrays and broadcast over arbitrary leading shapes.
"""

from __future__ import annotations

import numpy as np
from numpy.typing import ArrayLike

from dcsite.types import Array

DAYS_IN_MONTH = np.array([31, 28.25, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31], dtype="float64")
MID_MONTH_DOY = np.cumsum(DAYS_IN_MONTH) - DAYS_IN_MONTH / 2.0
STANDARD_LAPSE_RATE = 0.0065  # K per metre
EARTH_RADIUS_KM = 6371.0088


def lapse_rate_adjust(
    t_coarse: ArrayLike,
    z_fine: ArrayLike,
    z_coarse: ArrayLike,
    lapse_rate: float = STANDARD_LAPSE_RATE,
) -> Array:
    """Downscale temperature to a finer elevation model with a constant lapse rate.

    ``T_fine = T_coarse − Γ · (z_fine − z_coarse)``; elevations in metres.
    """
    return np.asarray(t_coarse, dtype="float64") - lapse_rate * (
        np.asarray(z_fine, dtype="float64") - np.asarray(z_coarse, dtype="float64")
    )


def cooling_degree_days(t_monthly_c: ArrayLike, base_c: float = 18.0) -> Array:
    """Annual cooling degree days from 12 monthly mean temperatures (axis 0, °C).

    Uses the monthly-mean approximation Σ max(0, T_m − base) · days_m, which slightly
    underestimates CDD where daily temperatures straddle the base.
    """
    t = np.asarray(t_monthly_c, dtype="float64")
    if t.shape[0] != 12:
        raise ValueError("axis 0 must hold 12 months")
    days = DAYS_IN_MONTH.reshape((12,) + (1,) * (t.ndim - 1))
    return np.sum(np.maximum(t - base_c, 0.0) * days, axis=0)


def solar_declination(doy: ArrayLike) -> Array:
    """Solar declination in radians (Cooper 1969) for day of year."""
    return np.deg2rad(23.45) * np.sin(
        2.0 * np.pi * (284.0 + np.asarray(doy, dtype="float64")) / 365.0
    )


def day_length_hours(lat_deg: ArrayLike, doy: ArrayLike) -> Array:
    """Astronomical day length in hours; handles polar day / night by clipping."""
    phi = np.deg2rad(np.asarray(lat_deg, dtype="float64"))
    delta = solar_declination(doy)
    cos_ws = np.clip(-np.tan(phi) * np.tan(delta), -1.0, 1.0)
    return 24.0 / np.pi * np.arccos(cos_ws)


def thornthwaite_pet(t_monthly_c: ArrayLike, lat_deg: ArrayLike) -> Array:
    """Annual potential evapotranspiration (mm/yr) by Thornthwaite (1948).

    ``t_monthly_c`` has months on axis 0; ``lat_deg`` broadcasts against the remaining axes.
    Temperatures ≥ 26.5 °C use the Willmott et al. (1985) high-temperature extension.
    """
    t = np.asarray(t_monthly_c, dtype="float64")
    tpos = np.maximum(t, 0.0)
    heat_index = np.sum((tpos / 5.0) ** 1.514, axis=0)
    hi = np.where(heat_index > 0, heat_index, np.nan)
    a = 6.75e-7 * hi**3 - 7.71e-5 * hi**2 + 1.792e-2 * hi + 0.49239
    pet = np.zeros_like(t)
    for m in range(12):
        dl = day_length_hours(lat_deg, MID_MONTH_DOY[m])
        corr = (dl / 12.0) * (DAYS_IN_MONTH[m] / 30.0)
        tm = tpos[m]
        base = 16.0 * (10.0 * tm / hi) ** a
        hot = -415.85 + 32.24 * tm - 0.43 * tm**2
        pet[m] = np.where(tm >= 26.5, hot, base) * corr
    pet = np.where(np.isnan(pet), 0.0, pet)
    return np.sum(np.maximum(pet, 0.0), axis=0)


def jb81_pga(magnitude: ArrayLike, distance_km: ArrayLike) -> Array:
    """Peak ground acceleration (g) from Joyner & Boore (1981).

    ``log10 PGA = −1.02 + 0.249 M − log10 r − 0.00255 r`` with ``r = sqrt(d² + 7.3²)``.
    """
    m = np.asarray(magnitude, dtype="float64")
    r = np.sqrt(np.asarray(distance_km, dtype="float64") ** 2 + 7.3**2)
    return 10.0 ** (-1.02 + 0.249 * m - np.log10(r) - 0.00255 * r)


def jb81_radius_km(magnitude: ArrayLike, pga_g: float) -> Array:
    """Epicentral distance (km) at which JB81 PGA falls to ``pga_g`` (bisection)."""
    m = np.atleast_1d(np.asarray(magnitude, dtype="float64"))
    lo = np.zeros_like(m)
    hi = np.full_like(m, 2000.0)
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        above = jb81_pga(m, mid) >= pga_g
        lo = np.where(above, mid, lo)
        hi = np.where(above, hi, mid)
    out = 0.5 * (lo + hi)
    return np.where(jb81_pga(m, 0.0) < pga_g, 0.0, out)


def cloud_transmittance(precip_mm_day: ArrayLike, depth: float = 0.35, scale: float = 1.5) -> Array:
    """Heuristic all-sky / clear-sky irradiance ratio from mean precipitation (mm/day).

    ``k = 1 − depth · (1 − exp(−P / scale))`` maps dry climates to ≈1 and the wettest
    climates to ≈0.65, the typical range of annual clear-sky indices. It is a documented
    proxy, not a radiative-transfer model; mid-latitude stratiform cloud is underestimated.
    """
    p = np.maximum(np.asarray(precip_mm_day, dtype="float64"), 0.0)
    return 1.0 - depth * (1.0 - np.exp(-p / scale))


def haversine_km(lat1: ArrayLike, lon1: ArrayLike, lat2: ArrayLike, lon2: ArrayLike) -> Array:
    """Great-circle distance in km."""
    p1, p2 = (
        np.deg2rad(np.asarray(lat1, dtype="float64")),
        np.deg2rad(np.asarray(lat2, dtype="float64")),
    )
    dphi = p2 - p1
    dlmb = np.deg2rad(np.asarray(lon2, dtype="float64") - np.asarray(lon1, dtype="float64"))
    h = np.sin(dphi / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dlmb / 2) ** 2
    return 2 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(np.clip(h, 0.0, 1.0)))


def relative_humidity(t_c: ArrayLike, td_c: ArrayLike) -> Array:
    """Relative humidity (%) from air and dew-point temperature (°C), Magnus formula.

    Uses the Alduchov & Eskridge (1996) coefficients over water; clipped to [0, 100].
    """
    t = np.asarray(t_c, dtype="float64")
    td = np.asarray(td_c, dtype="float64")
    a, b = 17.625, 243.04
    rh = 100.0 * np.exp(a * td / (b + td) - a * t / (b + t))
    return np.clip(rh, 0.0, 100.0)


def wet_bulb_stull(t_c: ArrayLike, rh_pct: ArrayLike) -> Array:
    """Psychrometric wet-bulb temperature (°C) at sea-level pressure, Stull (2011).

    Empirical fit valid for RH 5–99 % and T −20…50 °C, mean absolute error ≈ 0.3 °C. Inputs
    outside the RH range are clipped to it so the fit never extrapolates.
    """
    t = np.asarray(t_c, dtype="float64")
    rh = np.clip(np.asarray(rh_pct, dtype="float64"), 5.0, 99.0)
    return (
        t * np.arctan(0.151977 * np.sqrt(rh + 8.313659))
        + np.arctan(t + rh)
        - np.arctan(rh - 1.676331)
        + 0.00391838 * rh**1.5 * np.arctan(0.023101 * rh)
        - 4.686035
    )
