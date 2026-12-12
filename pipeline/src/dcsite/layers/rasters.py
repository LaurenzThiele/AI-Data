"""Raster producers: derive global 5′ (or coarser) GeoTIFFs used by ``raster_zonal`` layers.

Each producer is registered by name in :data:`PRODUCERS` and referenced from
``config/layers.yaml`` via ``raster: <name>``. Producers share intermediate fields through
:class:`FieldCache` so the expensive ones (downscaled monthly temperature) run once.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin
from scipy.interpolate import RegularGridInterpolator
from scipy.ndimage import uniform_filter
from sklearn.neighbors import BallTree

from dcsite.layers import physics, sources
from dcsite.paths import INTERIM_DIR
from dcsite.types import Array

log = logging.getLogger(__name__)
RASTER_DIR = INTERIM_DIR / "rasters"


@dataclass(frozen=True)
class TargetGrid:
    """A global, regular lon/lat grid of pixel centres (lat ascending in memory)."""

    step: float

    @property
    def lat(self) -> Array:
        """Pixel-centre latitudes, ascending."""
        n = round(180.0 / self.step)
        return -90.0 + (np.arange(n) + 0.5) * self.step

    @property
    def lon(self) -> Array:
        """Pixel-centre longitudes, ascending from -180."""
        n = round(360.0 / self.step)
        return -180.0 + (np.arange(n) + 0.5) * self.step

    def mesh(self) -> tuple[Array, Array]:
        """2-D (lat, lon) arrays."""
        lon2, lat2 = np.meshgrid(self.lon, self.lat)
        return lat2, lon2


FINE = TargetGrid(1.0 / 12.0)  # 5 arc-minutes, ETOPO5 native
MEDIUM = TargetGrid(0.25)
COARSE = TargetGrid(0.5)


def interp_to(values: Array, lat: Array, lon: Array, target: TargetGrid) -> Array:
    """Bilinearly interpolate a global grid (``lat`` asc, ``lon`` asc in [-180,180)) to ``target``.

    Longitude is treated as periodic and latitude is padded with edge rows to reach the poles,
    so no target pixel is left without data.
    """
    lon_ext = np.concatenate([lon[-1:] - 360.0, lon, lon[:1] + 360.0])
    vals = np.concatenate([values[..., -1:], values, values[..., :1]], axis=-1)
    if lat[0] > -90.0:
        lat = np.concatenate([[-90.0], lat])
        vals = np.concatenate([vals[..., :1, :], vals], axis=-2)
    if lat[-1] < 90.0:
        lat = np.concatenate([lat, [90.0]])
        vals = np.concatenate([vals, vals[..., -1:, :]], axis=-2)
    lat_ext = lat
    tlat, tlon = target.mesh()
    pts = np.column_stack([tlat.ravel(), tlon.ravel()])
    lead = vals.shape[:-2]
    flat = vals.reshape(-1, *vals.shape[-2:])
    out = np.empty((flat.shape[0], pts.shape[0]))
    for i, layer in enumerate(flat):
        f = RegularGridInterpolator((lat_ext, lon_ext), layer, method="linear", bounds_error=False)
        out[i] = f(pts)
    return out.reshape(*lead, *tlat.shape)


def block_mean(values: Array, factor: int) -> Array:
    """Mean over non-overlapping ``factor``×``factor`` blocks (last two axes)."""
    *lead, ny, nx = values.shape
    v = values.reshape(*lead, ny // factor, factor, nx // factor, factor)
    return v.mean(axis=(-3, -1))


def write_geotiff(path: Path, data: Array, target: TargetGrid) -> Path:
    """Write a float32 GeoTIFF (EPSG:4326, north-up) from a lat-ascending array."""
    path.parent.mkdir(parents=True, exist_ok=True)
    arr = np.flipud(data).astype("float32")
    transform = from_origin(-180.0, 90.0, target.step, target.step)
    profile = {
        "driver": "GTiff",
        "height": arr.shape[0],
        "width": arr.shape[1],
        "count": 1,
        "dtype": "float32",
        "crs": "EPSG:4326",
        "transform": transform,
        "nodata": np.nan,
        "compress": "deflate",
        "predictor": 3,
        "tiled": True,
    }
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(arr, 1)
    return path


@dataclass
class FieldCache:
    """Lazily computed shared fields on the fine grid."""

    _store: dict[str, Array] = field(default_factory=dict)

    def get(self, key: str, fn: Callable[[], Array]) -> Array:
        """Return cached field ``key``, computing it with ``fn`` on first use."""
        if key not in self._store:
            log.info("computing field %s", key)
            self._store[key] = fn()
        return self._store[key]

    # -- shared fields -------------------------------------------------------------
    def elevation(self) -> Array:
        """ETOPO5 land elevation (m), ocean clipped to 0, on the fine grid."""

        def _f() -> Array:
            z, _, _ = sources.read_etopo5()
            return np.maximum(z, 0.0)

        return self.get("elevation", _f)

    def relief(self) -> Array:
        """Raw ETOPO5 relief (m, negative over ocean)."""
        return self.get("relief", lambda: sources.read_etopo5()[0])

    def t_monthly(self) -> Array:
        """Lapse-rate downscaled ERA5 monthly temperature (°C), shape (12, lat, lon)."""

        def _f() -> Array:
            t, lat, lon = sources.read_era5_climatology("t2m")
            return physics.lapse_rate_adjust(
                interp_to(t, lat, lon, FINE), self.elevation()[None], self.era5_orography()[None]
            )

        return self.get("t_monthly", _f)

    def era5_orography(self) -> Array:
        """ERA5 model orography (m) interpolated to the fine grid, ocean clipped to 0."""

        def _f() -> Array:
            z, lat, lon = sources.read_era5_climatology("z")
            return np.maximum(interp_to(z, lat, lon, FINE), 0.0)

        return self.get("era5_orography", _f)

    def precip_monthly(self) -> Array:
        """GPCP monthly climatology (mm/day) on the fine grid."""

        def _f() -> Array:
            p, lat, lon = sources.read_gpcp_climatology()
            return np.maximum(interp_to(p, lat, lon, FINE), 0.0)

        return self.get("precip_monthly", _f)


# ---------------------------------------------------------------------- producers
def produce_t_mean(cache: FieldCache) -> tuple[Array, TargetGrid]:
    """Mean annual temperature (°C)."""
    w = physics.DAYS_IN_MONTH.reshape(12, 1, 1)
    return np.sum(cache.t_monthly() * w, axis=0) / w.sum(), FINE


def produce_cdd(cache: FieldCache) -> tuple[Array, TargetGrid]:
    """Cooling degree days, base 18 °C."""
    return physics.cooling_degree_days(cache.t_monthly()), FINE


def produce_aridity(cache: FieldCache) -> tuple[Array, TargetGrid]:
    """UNEP aridity index P / PET (Thornthwaite)."""
    p_annual = np.sum(cache.precip_monthly() * physics.DAYS_IN_MONTH.reshape(12, 1, 1), axis=0)
    lat2, _ = FINE.mesh()
    pet = physics.thornthwaite_pet(cache.t_monthly(), lat2)
    ai = np.where(pet > 1.0, p_annual / np.maximum(pet, 1.0), 5.0)  # frozen: no PET → humid
    return np.clip(ai, 0.0, 5.0), FINE


def produce_wetbulb(cache: FieldCache) -> tuple[Array, TargetGrid]:
    """Wet-bulb temperature of the warmest month (°C), the limit for evaporative cooling.

    Relative humidity comes from ERA5 monthly T and dew point at native resolution and is
    interpolated to 5′; the wet bulb then uses the downscaled temperature (Stull 2011).
    Temperatures are clipped to the fit's −20…50 °C range; below −20 °C the exact value
    does not matter for ranking.
    """
    t, lat, lon = sources.read_era5_climatology("t2m")
    td, _, _ = sources.read_era5_climatology("d2m")
    rh_native = physics.relative_humidity(t, td)
    t_fine = cache.t_monthly()
    warmest = np.full(t_fine.shape[1:], -np.inf)
    for month in range(12):
        rh = np.clip(interp_to(rh_native[month], lat, lon, FINE), 0.0, 100.0)
        tw = physics.wet_bulb_stull(np.clip(t_fine[month], -20.0, 50.0), rh)
        np.maximum(warmest, tw, out=warmest)
    return warmest, FINE


def produce_wind_10m(cache: FieldCache) -> tuple[Array, TargetGrid]:
    """ERA5 1991–2020 mean 10 m wind speed (m/s)."""
    w, lat, lon = sources.read_era5_climatology("si10")
    return interp_to(w.mean(axis=0), lat, lon, FINE), FINE


def produce_solar_ghi(cache: FieldCache) -> tuple[Array, TargetGrid]:
    """All-sky GHI estimate (kWh/m²/yr) on a 0.5° grid.

    Clear-sky GHI from the Ineichen–Perez model (pvlib) for the 15th of every month, hourly
    in local solar time, with the Linke turbidity climatology and elevation; then multiplied
    by the precipitation-based cloud transmittance.
    """
    from pvlib import atmosphere, clearsky, irradiance

    tl, _, _ = sources.read_linke()
    tl_c = block_mean(tl, 6)  # (12, 360, 720) at 0.5°
    alt = block_mean(cache.elevation(), 6)  # (360, 720)
    precip = block_mean(cache.precip_monthly(), 6)  # (12, 360, 720)
    lat = COARSE.lat
    hours = np.arange(24) + 0.5
    total = np.zeros_like(alt)
    for m in range(12):
        doy = physics.MID_MONTH_DOY[m]
        dec = physics.solar_declination(doy)
        omega = np.deg2rad(15.0 * (hours - 12.0))  # (24,)
        phi = np.deg2rad(lat)[:, None]  # (360, 1)
        cosz = np.sin(phi) * np.sin(dec) + np.cos(phi) * np.cos(dec) * np.cos(omega)
        zen = np.rad2deg(np.arccos(np.clip(cosz, -1.0, 1.0)))  # (360, 24)
        am_rel = atmosphere.get_relative_airmass(zen)
        pressure = atmosphere.alt2pres(alt)  # (360, 720)
        am_abs = atmosphere.get_absolute_airmass(am_rel[:, None, :], pressure[:, :, None])
        dni_extra = float(irradiance.get_extra_radiation(doy))
        cs = clearsky.ineichen(
            zen[:, None, :],
            am_abs,
            tl_c[m][:, :, None],
            altitude=alt[:, :, None],
            dni_extra=dni_extra,
        )
        ghi = np.nan_to_num(np.asarray(cs["ghi"]), nan=0.0)  # W/m², (360, 720, 24)
        daily_kwh = ghi.sum(axis=-1) / 1000.0  # 1-h steps
        k = physics.cloud_transmittance(precip[m])
        total += daily_kwh * k * physics.DAYS_IN_MONTH[m]
    return total, COARSE


def produce_seismic(cache: FieldCache, pga_g: float = 0.05) -> tuple[Array, TargetGrid]:
    """Events per 100 yr whose JB81 PGA at the site exceeds ``pga_g`` (0.25° grid)."""
    q = sources.read_quakes()
    years = q["year"].max() - q["year"].min() + 1
    lat2, lon2 = MEDIUM.mesh()
    pts = np.deg2rad(np.column_stack([lat2.ravel(), lon2.ravel()]))
    counts = np.zeros(pts.shape[0])
    radii = physics.jb81_radius_km(q["magnitude"].to_numpy(), pga_g)
    keep = radii > 0
    tree = BallTree(pts, metric="haversine")
    hits = tree.query_radius(
        np.deg2rad(q.loc[keep, ["lat", "lon"]].to_numpy()), r=radii[keep] / physics.EARTH_RADIUS_KM
    )
    for h in hits:
        counts[h] += 1.0
    rate = (counts / years * 100.0).reshape(lat2.shape)
    return smooth_km(rate, MEDIUM, sigma_km=50.0), MEDIUM


def smooth_km(data: Array, grid: TargetGrid, sigma_km: float) -> Array:
    """Gaussian smoothing with a constant ground distance (lon σ widens with 1/cos(lat)).

    Used for Frankel (1995)-style smoothed seismicity: a 52-year catalogue is spatially
    sparse, so the exceedance-rate field is smoothed with σ ≈ 50 km.
    """
    from scipy.ndimage import gaussian_filter1d

    km_per_deg = 111.195
    sig_lat = sigma_km / (km_per_deg * grid.step)
    out = gaussian_filter1d(data, sig_lat, axis=0, mode="nearest")
    for i, lat in enumerate(grid.lat):
        sig_lon = sig_lat / max(np.cos(np.deg2rad(lat)), 0.05)
        out[i] = gaussian_filter1d(out[i], min(sig_lon, data.shape[1] / 4), mode="wrap")
    return out


def _line_vertices(source_id: str, max_scalerank: int | None, spacing_deg: float) -> Array:
    """Densified (lat, lon) vertices of a line dataset."""
    import geopandas as gpd

    from dcsite.download import source_path

    gdf = gpd.read_file(source_path(source_id))
    if max_scalerank is not None and "scalerank" in gdf:
        gdf = gdf[gdf["scalerank"] <= max_scalerank]
    geoms = gdf.geometry.segmentize(spacing_deg).explode(index_parts=False)
    coords = np.vstack([np.asarray(g.coords)[:, :2] for g in geoms if not g.is_empty])
    return coords[:, ::-1]  # → (lat, lon)


def nearest_km(points_latlon: Array, targets_latlon: Array) -> tuple[Array, Array]:
    """Great-circle distance (km) and index of the nearest target for each point."""
    tree = BallTree(np.deg2rad(targets_latlon), metric="haversine")
    dist, idx = tree.query(np.deg2rad(points_latlon), k=1)
    return dist[:, 0] * physics.EARTH_RADIUS_KM, idx[:, 0]


def produce_flood(cache: FieldCache) -> tuple[Array, TargetGrid]:
    """Heuristic flood susceptibility (0–1) on the 5′ grid (land pixels only)."""
    relief = cache.relief()
    lat2, lon2 = FINE.mesh()
    land = relief > 0
    pts = np.column_stack([lat2[land], lon2[land]])
    z = relief[land]

    rivers = _line_vertices("ne_rivers", max_scalerank=8, spacing_deg=0.02)
    d_river, idx = nearest_km(pts, rivers)
    # Elevation of the river vertex, from the smoothed relief to dampen 5′ noise.
    zs = uniform_filter(np.maximum(relief, 0.0), size=3, mode="wrap")
    ri = np.clip(((rivers[:, 0] + 90.0) * 12).astype(int), 0, 2159)
    rj = np.clip(((rivers[:, 1] + 180.0) * 12).astype(int), 0, 4319)
    dz = np.maximum(z - zs[ri, rj][idx], 0.0)
    p_annual = np.sum(cache.precip_monthly() * physics.DAYS_IN_MONTH.reshape(12, 1, 1), axis=0)[
        land
    ]
    wet = p_annual / (p_annual + 500.0)
    f_river = np.exp(-d_river / 15.0) * np.exp(-dz / 25.0) * (0.4 + 0.6 * wet)

    coast = _line_vertices("ne_coastline", max_scalerank=None, spacing_deg=0.05)
    d_coast, _ = nearest_km(pts, coast)
    f_coast = np.exp(-d_coast / 10.0) * np.clip((10.0 - z) / 10.0, 0.0, 1.0)

    out = np.full(relief.shape, np.nan)
    out[land] = np.maximum(f_river, f_coast)
    # Sea pixels stay NaN (nodata) so coastal cells average over land only; cells with no
    # ETOPO5 land pixel at all (tiny islands) are gap-filled from H3 neighbours later.
    return out, FINE


PRODUCERS: dict[str, Callable[[FieldCache], tuple[Array, TargetGrid]]] = {
    "t_mean": produce_t_mean,
    "cdd": produce_cdd,
    "aridity": produce_aridity,
    "wind_10m": produce_wind_10m,
    "wetbulb": produce_wetbulb,
    "solar_ghi": produce_solar_ghi,
    "seismic": produce_seismic,
    "flood": produce_flood,
}


def raster_path(name: str) -> Path:
    """Path of a produced raster."""
    return RASTER_DIR / f"{name}.tif"


def build_rasters(names: list[str] | None = None, force: bool = False) -> dict[str, Path]:
    """Run the requested producers (default: all) and write GeoTIFFs; returns name → path."""
    cache = FieldCache()
    out: dict[str, Path] = {}
    for name, fn in PRODUCERS.items():
        if names and name not in names:
            continue
        path = raster_path(name)
        if path.exists() and not force:
            out[name] = path
            continue
        data, grid = fn(cache)
        out[name] = write_geotiff(path, data, grid)
        log.info("wrote %s  min=%.3g max=%.3g", path.name, np.nanmin(data), np.nanmax(data))
    return out
