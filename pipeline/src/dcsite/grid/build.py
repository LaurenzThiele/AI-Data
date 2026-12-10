"""Build the land H3 grid with country, region, land-fraction and ice attributes."""

from __future__ import annotations

import logging

import geopandas as gpd
import numpy as np

from dcsite.download import source_path
from dcsite.grid.h3grid import assign_majority, land_cells, overlap_share
from dcsite.paths import grid_path

log = logging.getLogger(__name__)


# Natural Earth uses its own sovereign codes for a few states; map them to ISO-3.
NE_SOVEREIGN_TO_ISO3 = {
    "DN1": "DNK",
    "FR1": "FRA",
    "GB1": "GBR",
    "NL1": "NLD",
    "US1": "USA",
    "FI1": "FIN",
    "NZ1": "NZL",
    "AU1": "AUS",
    "CH1": "CHN",
    "IS1": "ISR",
    "KA1": "KAZ",
    "CU1": "CUB",
    "SOL": "SOM",
    "CYN": "CYP",
    "KOS": "SRB",
}


def _read(source_id: str, columns: list[str] | None = None) -> gpd.GeoDataFrame:
    gdf = gpd.read_file(source_path(source_id), columns=columns)
    gdf["geometry"] = gdf.geometry.make_valid()
    return gdf


def build_grid(
    res: int = 4, min_lat: float = -60.0, min_land_fraction: float = 0.005
) -> gpd.GeoDataFrame:
    """Create the land grid for resolution ``res`` and write it as GeoParquet.

    Cells touching land by less than ``min_land_fraction`` of their area (numerical
    slivers along the coast) are dropped; genuine coastal cells are kept and flagged.

    Columns: ``h3, lat, lon, iso3, country, continent, region, land_fraction,
    ice_fraction, coastal, geometry``.
    """
    land = _read("ne_land")
    grid = land_cells(land, res, min_lat=min_lat)
    log.info("computing land fraction for %d cells", len(grid))
    grid["land_fraction"] = overlap_share(grid, land).astype("float32")
    grid = grid[grid["land_fraction"] >= min_land_fraction].reset_index(drop=True)
    grid["coastal"] = grid["land_fraction"] < 0.98

    countries = _read("ne_countries", ["ADM0_A3", "ISO_A3_EH", "SOV_A3", "NAME", "CONTINENT"])
    countries["iso3"] = np.where(
        countries["ISO_A3_EH"].isin(["-99", None]), countries["ADM0_A3"], countries["ISO_A3_EH"]
    )
    attrs = assign_majority(grid, countries, ["iso3", "SOV_A3", "NAME", "CONTINENT"])
    grid["iso3"] = attrs["iso3"].astype(str).to_numpy()
    grid["sov_a3"] = attrs["SOV_A3"].astype(str).replace(NE_SOVEREIGN_TO_ISO3).to_numpy()
    grid["country"] = attrs["NAME"].astype(str).to_numpy()
    grid["continent"] = attrs["CONTINENT"].astype(str).to_numpy()

    admin1 = _read("ne_admin1", ["name", "adm1_code", "adm0_a3"])
    admin1["name"] = admin1["name"].fillna(admin1["adm1_code"])
    attrs1 = assign_majority(grid, admin1, ["name", "adm1_code"])
    grid["region"] = attrs1["name"].astype(str).to_numpy()
    grid["region_code"] = attrs1["adm1_code"].astype(str).to_numpy()

    ice = _read("ne_glaciated")
    grid["ice_fraction"] = (
        (overlap_share(grid, ice) / grid["land_fraction"].clip(lower=1e-6))
        .clip(0, 1)
        .astype("float32")
    )

    out = grid_path(res)
    out.parent.mkdir(parents=True, exist_ok=True)
    grid.to_parquet(out)
    log.info("wrote %s (%d cells)", out, len(grid))
    return grid
