"""Generic per-cell aggregation primitives: zonal statistics, distances, gravity, joins."""

from __future__ import annotations

import logging
from pathlib import Path

import geopandas as gpd
import h3
import numpy as np
import pandas as pd
from exactextract import exact_extract
from numpy.typing import NDArray
from sklearn.neighbors import BallTree

from dcsite.layers.physics import EARTH_RADIUS_KM
from dcsite.types import Array

log = logging.getLogger(__name__)


def zonal_mean(raster: Path, cells: gpd.GeoDataFrame) -> Array:
    """Area-weighted mean of a raster over each cell polygon (exactextract).

    Partial pixel coverage is weighted exactly; NaN pixels are ignored, and a cell covering
    only NaN pixels returns NaN.
    """
    result = exact_extract(
        str(raster), cells[["geometry"]], "mean", output="pandas", progress=False
    )
    return result["mean"].to_numpy(dtype="float64")


def _tree(latlon_deg: Array) -> BallTree:
    return BallTree(np.deg2rad(latlon_deg), metric="haversine")


def nearest_distance_km(cells_latlon: Array, targets_latlon: Array) -> Array:
    """Great-circle distance (km) from each cell centre to the nearest target point."""
    dist, _ = _tree(targets_latlon).query(np.deg2rad(cells_latlon), k=1)
    return dist[:, 0] * EARTH_RADIUS_KM


def gravity_sum(
    cells_latlon: Array,
    targets_latlon: Array,
    weights: Array,
    scale_km: float = 100.0,
    cutoff_km: float = 500.0,
) -> Array:
    """Σ weight · exp(−d / scale) over targets within ``cutoff_km`` of each cell centre."""
    idx, dist = _tree(targets_latlon).query_radius(
        np.deg2rad(cells_latlon), r=cutoff_km / EARTH_RADIUS_KM, return_distance=True
    )
    out = np.zeros(len(cells_latlon))
    for i, (ii, dd) in enumerate(zip(idx, dist, strict=True)):
        if len(ii):
            out[i] = np.sum(weights[ii] * np.exp(-dd * EARTH_RADIUS_KM / scale_km))
    return out


def country_join(
    iso3: pd.Series, sov_a3: pd.Series, table: pd.DataFrame
) -> tuple[Array, NDArray[np.bool_]]:
    """Join a country table (indexed by ISO-3) to cells, falling back to the sovereign state.

    Returns the values and a mask of cells that used the sovereign fallback.
    """
    values = iso3.map(table["value"]).to_numpy(dtype="float64", copy=True)
    fallback = np.isnan(values)
    values[fallback] = sov_a3[fallback].map(table["value"]).to_numpy(dtype="float64")
    used = fallback & ~np.isnan(values)
    return values, used


def neighbour_fill(
    cells: pd.Series, values: Array, max_k: int = 5
) -> tuple[Array, NDArray[np.bool_]]:
    """Fill NaNs with the mean of valid H3 neighbours, growing the ring up to ``max_k``.

    Used for tiny islands / coastal slivers that contain no valid raster pixel. Returns the
    filled array and a mask of the cells that were filled.
    """
    out = values.copy()
    missing = np.isnan(out)
    if not missing.any():
        return out, missing
    lookup = pd.Series(np.arange(len(cells)), index=cells.to_numpy())
    filled = np.zeros(len(out), dtype=bool)
    for i in np.flatnonzero(missing):
        cell = cells.iloc[i]
        for k in range(1, max_k + 1):
            ring = [c for c in h3.grid_disk(cell, k) if c in lookup.index]
            vals = values[lookup[ring].to_numpy()]
            vals = vals[~np.isnan(vals)]
            if vals.size:
                out[i] = float(vals.mean())
                filled[i] = True
                break
    return out, filled


def continent_fill(continent: pd.Series, values: Array) -> tuple[Array, NDArray[np.bool_]]:
    """Fill remaining NaNs with the continent median (last-resort imputation)."""
    out = values.copy()
    missing = np.isnan(out)
    if missing.any():
        med = pd.Series(values).groupby(continent.to_numpy()).median()
        out[missing] = continent[missing].map(med).to_numpy(dtype="float64")
    return out, missing & ~np.isnan(out)
