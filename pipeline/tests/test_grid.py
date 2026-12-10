import geopandas as gpd
import h3
import numpy as np
import pytest
from shapely.geometry import MultiPolygon, Polygon, box

from dcsite.grid.h3grid import (
    all_cells,
    assign_majority,
    cell_polygon,
    cells_to_gdf,
    land_cells,
    overlap_share,
    tile_polygons,
)


def test_all_cells_count_res2():
    cells = all_cells(2)
    assert len(cells) == h3.get_num_cells(2)
    assert len(set(cells)) == len(cells)


def test_regular_cell_polygon_is_valid_and_contains_centre():
    cell = h3.latlng_to_cell(48.1, 11.6, 4)
    poly = cell_polygon(cell)
    assert isinstance(poly, Polygon)
    assert poly.is_valid
    lat, lng = h3.cell_to_latlng(cell)
    assert poly.contains(gpd.points_from_xy([lng], [lat])[0])


def test_antimeridian_cell_is_split_within_world_bounds():
    cell = h3.latlng_to_cell(0.0, 179.95, 4)
    lngs = [p[1] for p in h3.cell_to_boundary(cell)]
    assert max(lngs) - min(lngs) > 180  # really crosses
    geom = cell_polygon(cell)
    assert isinstance(geom, MultiPolygon)
    minx, _, maxx, _ = geom.bounds
    assert minx >= -180.0 and maxx <= 180.0
    # Area is that of a ~1,770 km² cell (≈0.15 deg² at the equator), not a world-spanning strip.
    assert geom.area < 1.0


def test_pole_cell_polygon_reaches_pole():
    cell = h3.latlng_to_cell(90.0, 0.0, 2)
    geom = cell_polygon(cell)
    assert geom.is_valid
    assert geom.bounds[3] == pytest.approx(90.0)


def test_tile_polygons_preserves_area():
    big = gpd.GeoDataFrame(geometry=[box(-12.0, -3.0, 13.0, 7.0)], crs="EPSG:4326")
    tiles = tile_polygons(big, size_deg=5.0)
    assert len(tiles) > 1
    # Planar area in degrees is preserved exactly by tiling (no reprojection involved).
    assert tiles.geometry.values.area.sum() == pytest.approx(big.geometry.values.area.sum())


def test_land_cells_and_overlap_share_on_synthetic_island():
    island = gpd.GeoDataFrame(geometry=[box(8.0, 8.0, 14.0, 14.0)], crs="EPSG:4326")
    grid = land_cells(island, res=3)
    assert len(grid) > 0
    share = overlap_share(grid, island)
    assert np.all((share > 0) & (share <= 1))
    inner = h3.latlng_to_cell(11.0, 11.0, 3)
    assert share[grid.index[grid["h3"] == inner][0]] == pytest.approx(1.0, abs=1e-6)


def test_assign_majority_picks_largest_overlap():
    cell = h3.latlng_to_cell(0.0, 0.0, 3)
    grid = cells_to_gdf([cell])
    minx, miny, maxx, maxy = grid.total_bounds
    split = minx + 0.8 * (maxx - minx)
    zones = gpd.GeoDataFrame(
        {"name": ["west", "east"]},
        geometry=[
            box(minx - 1, miny - 1, split, maxy + 1),
            box(split, miny - 1, maxx + 1, maxy + 1),
        ],
        crs="EPSG:4326",
    )
    out = assign_majority(grid, zones, ["name"])
    assert out.loc[0, "name"] == "west"
