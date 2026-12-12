"""Turn every registered layer into one column of the H3 indicator table."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable

import geopandas as gpd
import numpy as np
import pandas as pd

from dcsite.aggregate import zonal
from dcsite.config import Layer, load_registry
from dcsite.layers import sources
from dcsite.layers.rasters import _line_vertices, build_rasters, raster_path
from dcsite.paths import INTERIM_DIR, PROCESSED_DIR, grid_path, indicators_path
from dcsite.types import Array

log = logging.getLogger(__name__)

GRID_COLUMNS = [
    "h3",
    "lat",
    "lon",
    "iso3",
    "sov_a3",
    "country",
    "continent",
    "region",
    "region_code",
    "land_fraction",
    "ice_fraction",
    "coastal",
]


# Named point / line sets and country tables referenced from layers.yaml ------------------
def _populated_places() -> pd.DataFrame:
    return sources.read_populated_places()


def _major_cities() -> pd.DataFrame:
    places = sources.read_populated_places()
    return places[places["pop"] >= 1_000_000]


def _grid_lines(step_deg: float = 1.0 / 12.0) -> pd.DataFrame:
    """Centres of the 5′ pixels crossed by a gridfinder MV/HV line (cached in interim).

    Rasterising first (all-touched) turns millions of line vertices into a few hundred
    thousand points, at the cost of ≤ ~5 km distance resolution.
    """
    from rasterio.features import rasterize
    from rasterio.transform import from_origin

    cache = INTERIM_DIR / "gridfinder_pixels_5min.parquet"
    if cache.exists():
        return pd.read_parquet(cache)
    lines = sources.read_gridfinder_lines()
    ny, nx = round(180 / step_deg), round(360 / step_deg)
    mask = rasterize(
        ((g, 1) for g in lines if g is not None and not g.is_empty),
        out_shape=(ny, nx),
        transform=from_origin(-180.0, 90.0, step_deg, step_deg),
        fill=0,
        all_touched=True,
        dtype="uint8",
    )
    rows, cols = np.nonzero(mask)
    pts = pd.DataFrame(
        {"lat": 90.0 - (rows + 0.5) * step_deg, "lon": -180.0 + (cols + 0.5) * step_deg}
    )
    cache.parent.mkdir(parents=True, exist_ok=True)
    pts.to_parquet(cache, index=False)
    log.info("gridfinder: %d lines → %d grid pixels", len(lines), len(pts))
    return pts


POINT_SETS: dict[str, Callable[[], pd.DataFrame]] = {
    "populated_places": _populated_places,
    "major_cities": _major_cities,
    "cloudflare_pops": sources.read_cloudflare_pops,
    "grid_lines": _grid_lines,
}
LINE_SETS: dict[str, Callable[[], Array]] = {
    "coastline": lambda: _line_vertices("ne_coastline", max_scalerank=None, spacing_deg=0.05),
}
TABLES: dict[str, Callable[[], pd.DataFrame]] = {
    "carbon_intensity": sources.read_carbon_intensity,
    "political_stability": sources.read_political_stability,
}


def compute_layer(layer: Layer, grid: gpd.GeoDataFrame) -> tuple[Array, dict[str, int]]:
    """Compute one indicator for every grid cell; returns values and a QA dictionary."""
    latlon = grid[["lat", "lon"]].to_numpy()
    qa: dict[str, int] = {}
    if layer.method == "raster_zonal":
        path = raster_path(layer.target)
        if not path.exists():
            build_rasters([layer.target])
        values = zonal.zonal_mean(path, grid)
        qa["missing_raw"] = int(np.isnan(values).sum())
        values, filled = zonal.neighbour_fill(grid["h3"], values)
        qa["neighbour_filled"] = int(filled.sum())
    elif layer.method == "point_distance":
        pts = POINT_SETS[layer.target]()
        values = zonal.nearest_distance_km(latlon, pts[["lat", "lon"]].to_numpy())
    elif layer.method == "point_gravity":
        pts = POINT_SETS[layer.target]()
        values = zonal.gravity_sum(
            latlon, pts[["lat", "lon"]].to_numpy(), pts["pop"].to_numpy() / 1e6
        )
    elif layer.method == "line_distance":
        values = zonal.nearest_distance_km(latlon, LINE_SETS[layer.target]())
        # Cells that contain coastline are, by definition, at the coast.
        values = np.where(grid["coastal"].to_numpy(), 0.0, values)
    elif layer.method == "country_join":
        table = TABLES[layer.target]()
        values, used_sov = zonal.country_join(grid["iso3"], grid["sov_a3"], table)
        qa["sovereign_fallback"] = int(used_sov.sum())
        qa["missing_raw"] = int(np.isnan(values).sum())
    else:  # pragma: no cover - guarded by the pydantic Literal
        raise ValueError(layer.method)
    values, imputed = zonal.continent_fill(grid["continent"], values)
    qa["continent_imputed"] = int(imputed.sum())
    qa["missing_final"] = int(np.isnan(values).sum())
    return values, qa


def build_indicators(res: int = 4, only: list[str] | None = None) -> pd.DataFrame:
    """Compute all (or ``only``) layers and write ``h3_r{res}_indicators.parquet``.

    Existing columns are kept when ``only`` is given, so single layers can be recomputed.
    A JSON QA report (missing values, imputation counts) is written next to the table.
    """
    grid = gpd.read_parquet(grid_path(res))
    out_path = indicators_path(res)
    if only and out_path.exists():
        table = pd.read_parquet(out_path)
    else:
        table = pd.DataFrame(grid[GRID_COLUMNS].copy())
    qa_path = PROCESSED_DIR / f"h3_r{res}_qa.json"
    report: dict[str, dict[str, int]] = (
        json.loads(qa_path.read_text()) if only and qa_path.exists() else {}
    )
    for layer in load_registry().layers:
        if only and layer.id not in only:
            continue
        log.info("layer %-16s (%s)", layer.id, layer.method)
        values, qa = compute_layer(layer, grid)
        table[layer.id] = values.astype("float32")
        report[layer.id] = qa
        log.info("  %s", qa)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    table.to_parquet(out_path, index=False)
    qa_path.write_text(json.dumps(report, indent=2))
    log.info("wrote %s (%d cells × %d columns)", out_path, len(table), table.shape[1])
    return table
