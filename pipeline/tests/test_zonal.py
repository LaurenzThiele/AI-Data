import h3
import numpy as np
import pandas as pd
import pytest
import rasterio
from rasterio.transform import from_origin

from dcsite.aggregate import zonal
from dcsite.grid.h3grid import cells_to_gdf


@pytest.fixture
def gradient_raster(tmp_path):
    # 1° global raster whose value equals the pixel-centre latitude.
    lat = 89.5 - np.arange(180)
    data = np.repeat(lat[:, None], 360, axis=1).astype("float32")
    path = tmp_path / "lat.tif"
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=180,
        width=360,
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=from_origin(-180, 90, 1, 1),
        nodata=np.nan,
    ) as dst:
        dst.write(data, 1)
    return path


def test_zonal_mean_matches_latitude(gradient_raster):
    cells = [h3.latlng_to_cell(lat, 10.0, 3) for lat in (-40.0, 0.0, 45.0)]
    gdf = cells_to_gdf(cells)
    means = zonal.zonal_mean(gradient_raster, gdf)
    assert np.allclose(means, gdf["lat"].to_numpy(), atol=0.6)


def test_zonal_mean_handles_antimeridian_cell(gradient_raster):
    cell = h3.latlng_to_cell(10.0, 179.95, 3)
    gdf = cells_to_gdf([cell])
    assert zonal.zonal_mean(gradient_raster, gdf)[0] == pytest.approx(gdf["lat"][0], abs=0.6)


def test_nearest_distance_and_gravity():
    cells = np.array([[0.0, 0.0], [0.0, 1.0]])
    targets = np.array([[0.0, 0.0]])
    d = zonal.nearest_distance_km(cells, targets)
    assert d[0] == pytest.approx(0.0)
    assert d[1] == pytest.approx(111.2, abs=0.5)
    g = zonal.gravity_sum(cells, targets, np.array([2.0]), scale_km=100.0, cutoff_km=500.0)
    assert g[0] == pytest.approx(2.0)
    assert g[1] == pytest.approx(2.0 * np.exp(-1.112), rel=1e-2)


def test_country_join_with_sovereign_fallback():
    table = pd.DataFrame({"value": [100.0, 200.0]}, index=["DNK", "FRA"])
    vals, _used = zonal.country_join(
        pd.Series(["FRA", "GRL", "XXX"]), pd.Series(["FRA", "DN1", "XXX"]), table
    )
    assert vals[0] == 200.0 and np.isnan(vals[2])
    table2 = pd.DataFrame({"value": [100.0]}, index=["DN1"])
    vals2, used2 = zonal.country_join(pd.Series(["GRL"]), pd.Series(["DN1"]), table2)
    assert vals2[0] == 100.0 and used2[0]


def test_neighbour_fill_uses_ring_mean():
    centre = h3.latlng_to_cell(10.0, 10.0, 4)
    ring = [c for c in h3.grid_disk(centre, 1) if c != centre]
    cells = pd.Series([centre, *ring])
    vals = np.array([np.nan, *[1.0, 2.0, 3.0, 4.0, 5.0, 6.0][: len(ring)]])
    out, filled = zonal.neighbour_fill(cells, vals)
    assert filled[0] and out[0] == pytest.approx(np.nanmean(vals))


def test_continent_fill():
    out, imputed = zonal.continent_fill(
        pd.Series(["A", "A", "A", "B"]), np.array([1.0, 3.0, np.nan, np.nan])
    )
    assert out[2] == 2.0 and imputed[2]
    assert np.isnan(out[3])
