"""Global land H3 grid: cell geometry (antimeridian-safe) and per-cell attributes."""

from __future__ import annotations

import logging
from collections.abc import Iterable, Sequence

import geopandas as gpd
import h3
import numpy as np
import pandas as pd
from shapely.geometry import MultiPolygon, Polygon, box
from shapely.geometry.base import BaseGeometry

log = logging.getLogger(__name__)

WGS84 = "EPSG:4326"
EQUAL_AREA = "ESRI:54009"  # Mollweide, for area-based overlap shares
_WORLD = box(-180.0, -90.0, 180.0, 90.0)


def all_cells(res: int) -> list[str]:
    """Return every H3 cell at ``res`` (288,122 cells at resolution 4)."""
    cells: list[str] = []
    for base in h3.get_res0_cells():
        cells.extend(h3.cell_to_children(base, res))
    return cells


def cell_polygon(cell: str) -> BaseGeometry:
    """Return a cell's boundary as a lon/lat (Multi)Polygon split at the antimeridian.

    H3 boundaries that cross ±180° would otherwise be drawn as a polygon spanning the whole
    globe. Crossing cells are unwrapped to a continuous longitude range, then clipped against
    the [-180, 180] world box and its +/-360° shifted copy.
    """
    boundary = h3.cell_to_boundary(cell)  # ((lat, lng), ...)
    lats = np.array([p[0] for p in boundary])
    lngs = np.array([p[1] for p in boundary])
    res = h3.get_resolution(cell)
    for pole in (90.0, -90.0):
        if h3.latlng_to_cell(pole, 0.0, res) == cell:
            # Pole-containing cell: sort vertices by longitude and close the ring via the pole.
            order = np.argsort(lngs)
            ring = list(zip(lngs[order], lats[order], strict=True))
            ring = [
                (-180.0, ring[0][1]),
                *ring,
                (180.0, ring[-1][1]),
                (180.0, pole),
                (-180.0, pole),
            ]
            return Polygon(ring)
    if np.ptp(lngs) <= 180.0:
        return Polygon(zip(lngs, lats, strict=True))
    unwrapped = np.where(lngs < 0, lngs + 360.0, lngs)
    poly = Polygon(zip(unwrapped, lats, strict=True))
    east = poly.intersection(box(-180.0, -90.0, 180.0, 90.0))
    west = poly.intersection(box(180.0, -90.0, 540.0, 90.0))
    parts: list[Polygon] = []
    for geom, shift in ((east, 0.0), (west, -360.0)):
        if geom.is_empty:
            continue
        geoms = geom.geoms if isinstance(geom, MultiPolygon) else [geom]
        for g in geoms:
            if isinstance(g, Polygon) and g.area > 0:
                xs, ys = g.exterior.coords.xy
                parts.append(Polygon(zip(np.asarray(xs) + shift, ys, strict=True)))
    return parts[0] if len(parts) == 1 else MultiPolygon(parts)


def cells_to_gdf(cells: Sequence[str]) -> gpd.GeoDataFrame:
    """Build a GeoDataFrame with H3 index, centroid lat/lon and antimeridian-safe polygons."""
    centres = [h3.cell_to_latlng(c) for c in cells]
    return gpd.GeoDataFrame(
        {
            "h3": list(cells),
            "lat": np.array([c[0] for c in centres], dtype="float64"),
            "lon": np.array([c[1] for c in centres], dtype="float64"),
        },
        geometry=[cell_polygon(c) for c in cells],
        crs=WGS84,
    )


def tile_polygons(polys: gpd.GeoDataFrame, size_deg: float = 5.0) -> gpd.GeoDataFrame:
    """Cut (multi)polygons into ``size_deg`` tiles so spatial predicates stay fast.

    Natural Earth land is a handful of continent-sized polygons with ~10^5 vertices each;
    testing a cell against Eurasia is slow, whereas testing it against a 5° tile is cheap.
    The union of the tiles equals the input geometry.
    """
    xs = np.arange(-180.0, 180.0, size_deg)
    ys = np.arange(-90.0, 90.0, size_deg)
    tiles = gpd.GeoDataFrame(
        geometry=[box(x, y, x + size_deg, y + size_deg) for x in xs for y in ys], crs=WGS84
    )
    exploded = polys.explode(index_parts=False).reset_index(drop=True)
    exploded = exploded[exploded.geom_type == "Polygon"]
    pieces = gpd.overlay(exploded, tiles, how="intersection", keep_geom_type=True)
    return pieces.explode(index_parts=False).reset_index(drop=True)


def land_cells(land: gpd.GeoDataFrame, res: int, min_lat: float = -60.0) -> gpd.GeoDataFrame:
    """Select every cell whose polygon intersects land (coastal cells are kept).

    Cells with a centre south of ``min_lat`` (Antarctica) are dropped up front.
    """
    cells = [c for c in all_cells(res) if h3.cell_to_latlng(c)[0] >= min_lat]
    grid = cells_to_gdf(cells)
    land = tile_polygons(land)
    hits = gpd.sjoin(grid, land, how="inner", predicate="intersects")
    keep = np.unique(hits.index.to_numpy())
    log.info("land cells: %d of %d candidate cells", len(keep), len(grid))
    return grid.loc[keep].reset_index(drop=True)


def overlap_share(
    grid: gpd.GeoDataFrame, polys: gpd.GeoDataFrame, chunk: int = 20000
) -> np.ndarray:
    """Fraction of each cell's area covered by the union of ``polys`` (equal-area CRS)."""
    share = np.zeros(len(grid), dtype="float64")
    polys = tile_polygons(polys)
    polys_ea = polys.to_crs(EQUAL_AREA)
    polys_ea["geometry"] = polys_ea.geometry.make_valid()
    grid_ea = grid[["geometry"]].to_crs(EQUAL_AREA)
    grid_ea["geometry"] = grid_ea.geometry.make_valid()
    tree = polys_ea.sindex
    for start in range(0, len(grid_ea), chunk):
        sub = grid_ea.iloc[start : start + chunk]
        idx_cells, idx_polys = tree.query(sub.geometry, predicate="intersects")
        if len(idx_cells) == 0:
            continue
        inter = (
            sub.geometry.iloc[idx_cells]
            .reset_index(drop=True)
            .intersection(polys_ea.geometry.iloc[idx_polys].reset_index(drop=True), align=False)
        )
        areas = pd.Series(inter.area.to_numpy()).groupby(idx_cells).sum()
        cell_area = sub.geometry.area.to_numpy()
        share[start + areas.index.to_numpy()] = areas.to_numpy() / cell_area[areas.index]
    return np.clip(share, 0.0, 1.0)


def assign_majority(
    grid: gpd.GeoDataFrame, zones: gpd.GeoDataFrame, columns: Iterable[str]
) -> pd.DataFrame:
    """Assign each cell the attributes of the zone covering most of its area.

    Cells whose polygon touches no zone (rare slivers) get the nearest zone instead.
    """
    cols = list(columns)
    zones = zones[[*cols, "geometry"]].reset_index(drop=True)
    zones["zone_id"] = np.arange(len(zones))
    tiles = tile_polygons(zones)
    grid_ea = grid[["geometry"]].to_crs(EQUAL_AREA)
    grid_ea["geometry"] = grid_ea.geometry.make_valid()
    tiles_ea = tiles.to_crs(EQUAL_AREA)
    tiles_ea["geometry"] = tiles_ea.geometry.make_valid()
    zones_ea = zones.to_crs(EQUAL_AREA)
    idx_cells, idx_tiles = tiles_ea.sindex.query(grid_ea.geometry, predicate="intersects")
    inter = (
        grid_ea.geometry.iloc[idx_cells]
        .reset_index(drop=True)
        .intersection(tiles_ea.geometry.iloc[idx_tiles].reset_index(drop=True), align=False)
    )
    pairs = pd.DataFrame(
        {
            "cell": idx_cells,
            "zone": tiles["zone_id"].to_numpy()[idx_tiles],
            "area": inter.area.to_numpy(),
        }
    )
    summed = pairs.groupby(["cell", "zone"])["area"].sum().reset_index()
    best = summed.sort_values("area", ascending=False).drop_duplicates("cell")
    out = pd.DataFrame(index=pd.RangeIndex(len(grid)), columns=cols, dtype="object")
    out.loc[best["cell"].to_numpy(), cols] = zones.loc[best["zone"].to_numpy(), cols].to_numpy()
    missing = out[cols[0]].isna().to_numpy()
    if missing.any():
        centroids = gpd.GeoDataFrame(
            geometry=gpd.points_from_xy(grid["lon"][missing], grid["lat"][missing]), crs=WGS84
        ).to_crs(EQUAL_AREA)
        near = gpd.sjoin_nearest(centroids, zones_ea[["geometry"]], how="left")
        near = near[~near.index.duplicated()]
        out.loc[np.flatnonzero(missing), cols] = zones.loc[
            near["index_right"].to_numpy(), cols
        ].to_numpy()
    return out
