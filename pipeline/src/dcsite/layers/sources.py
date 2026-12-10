"""Readers that turn raw source files into tidy arrays / tables.

Every reader returns data in a predictable convention:
* gridded data → (values, lat, lon) with ``lat`` ascending and ``lon`` in [-180, 180) ascending
* point data → DataFrame with ``lat``, ``lon`` and attribute columns
* country tables → DataFrame indexed by ISO-3166 alpha-3 code
"""

from __future__ import annotations

import json
import logging

import geopandas as gpd
import numpy as np
import pandas as pd
import xarray as xr

from dcsite.download import source_path
from dcsite.types import Array

log = logging.getLogger(__name__)
Grid = tuple[Array, Array, Array]


def _to_standard(values: Array, lat: Array, lon: Array) -> Grid:
    """Sort latitude ascending and roll longitude to [-180, 180) (last two axes)."""
    lon = np.where(lon >= 180.0, lon - 360.0, lon)
    lon_order = np.argsort(lon)
    lat_order = np.argsort(lat)
    values = values[..., lat_order, :][..., lon_order]
    return values, lat[lat_order], lon[lon_order]


def read_etopo5() -> Grid:
    """ETOPO5 relief (m): 2160×4320 big-endian int16, rows from 90°N, columns from 0°E.

    Values are treated as 5′ pixel centres (half-pixel shift of 2.5′, negligible here).
    """
    raw = np.fromfile(source_path("etopo5"), dtype=">i2").astype("float64")
    z = raw.reshape(2160, 4320)
    lat = 90.0 - (np.arange(2160) + 0.5) / 12.0
    lon = (np.arange(4320) + 0.5) / 12.0
    return _to_standard(z, lat, lon)


def read_era_t2m() -> Grid:
    """ERA-Interim monthly 2 m temperature (°C), shape (12, lat, lon)."""
    with xr.open_dataset(source_path("era_interim_t2m"), decode_times=False) as ds:
        t = ds["T2M"].to_numpy().astype("float64") - 273.15
        lat = ds["lat"].to_numpy().astype("float64")
        lon = ds["lon"].to_numpy().astype("float64")
    return _to_standard(t, lat, lon)


def read_era_wind850() -> Grid:
    """Mean of January and July monthly-mean wind speed at 850 hPa (m/s)."""
    with xr.open_dataset(source_path("era_interim_uvz")) as ds:
        lvl = ds.sel(level=850)
        u = lvl["u"].to_numpy().astype("float64")
        v = lvl["v"].to_numpy().astype("float64")
        speed = np.hypot(u, v).mean(axis=0)  # month axis first
        lat = ds["latitude"].to_numpy().astype("float64")
        lon = ds["longitude"].to_numpy().astype("float64")
    return _to_standard(speed, lat, lon)


def read_gpcp_climatology() -> Grid:
    """GPCP v2.2 monthly climatology (mm/day), shape (12, lat, lon), 1979–2010."""
    with xr.open_dataset(source_path("gpcp"), decode_times=False) as ds:
        prec = ds["PREC"].to_numpy().astype("float64")
        lat = ds["lat"].to_numpy().astype("float64")
        lon = ds["lon"].to_numpy().astype("float64")
    prec = np.where(prec < 0, np.nan, prec)
    n_years = prec.shape[0] // 12
    clim = np.nanmean(prec[: n_years * 12].reshape(n_years, 12, *prec.shape[1:]), axis=0)
    return _to_standard(clim, lat, lon)


def read_linke() -> Grid:
    """Linke turbidity climatology, shape (12, 2160, 4320) at 1/12° (pvlib encoding /20)."""
    import h5py

    with h5py.File(source_path("pvlib_linke"), "r") as fh:
        raw = fh["LinkeTurbidity"][:]  # (lat 2160 from 90N, lon 4320 from -180, 12)
    tl = np.moveaxis(raw.astype("float64") / 20.0, -1, 0)
    lat = 90.0 - (np.arange(2160) + 0.5) / 12.0
    lon = -180.0 + (np.arange(4320) + 0.5) / 12.0
    return _to_standard(tl, lat, lon)


def read_quakes() -> pd.DataFrame:
    """USGS significant earthquakes (M≥5.5, 1965–2016) with ``lat, lon, magnitude, year``."""
    df = pd.read_csv(source_path("usgs_quakes"))
    df = df.rename(columns={"Latitude": "lat", "Longitude": "lon", "Magnitude": "magnitude"})
    df["year"] = pd.to_datetime(df["Date"], format="mixed", errors="coerce", utc=True).dt.year
    return df[["lat", "lon", "magnitude", "year"]].dropna().reset_index(drop=True)


def read_populated_places() -> pd.DataFrame:
    """Natural Earth populated places with ``name, iso3, pop, lat, lon``."""
    gdf = gpd.read_file(
        source_path("ne_populated_places"),
        columns=["NAME", "ADM0_A3", "ADM1NAME", "POP_MAX", "LATITUDE", "LONGITUDE"],
    )
    return pd.DataFrame(
        {
            "name": gdf["NAME"],
            "iso3": gdf["ADM0_A3"],
            "admin1": gdf["ADM1NAME"],
            "pop": gdf["POP_MAX"].clip(lower=0).astype("float64"),
            "lat": gdf["LATITUDE"].astype("float64"),
            "lon": gdf["LONGITUDE"].astype("float64"),
        }
    )


def read_cloudflare_pops() -> pd.DataFrame:
    """Cloudflare edge locations with ``code, city, lat, lon``."""
    data = json.loads(source_path("cloudflare_pops").read_text(encoding="utf-8"))
    rows = [
        {
            "code": k,
            "city": v["city"],
            "iso2": v.get("countryCode"),
            "lat": v["latitude"],
            "lon": v["longitude"],
        }
        for k, v in data.items()
    ]
    return pd.DataFrame(rows)


def read_dc_atlas() -> gpd.GeoDataFrame:
    """ATLAS data-centre points (raw, before QA) with name, company, city, country."""
    gdf = gpd.read_file(source_path("dc_atlas"))
    gdf["lon"] = gdf.geometry.x
    gdf["lat"] = gdf.geometry.y
    return gdf


def read_carbon_intensity() -> pd.DataFrame:
    """Latest national carbon intensity of electricity (gCO₂/kWh) by ISO-3 code."""
    df = pd.read_csv(
        source_path("owid_energy"), usecols=["country", "year", "iso_code", "carbon_intensity_elec"]
    )
    df = df.dropna(subset=["iso_code", "carbon_intensity_elec"])
    df = df[~df["iso_code"].str.startswith("OWID")]
    latest = df.sort_values("year").groupby("iso_code").tail(1)
    out = latest.set_index("iso_code")[["carbon_intensity_elec", "year"]]
    return out.rename(columns={"carbon_intensity_elec": "value"})


def read_political_stability() -> pd.DataFrame:
    """Latest WGI political-stability estimate (``e_wbgi_pve``) by ISO-3 code, via V-Dem.

    Countries that V-Dem covers but whose WGI estimate is missing (e.g. Somalia) are imputed
    with a linear regression of WGI on V-Dem's rule-of-law (``v2x_rule``) and physical-
    violence (``v2x_clphy``) indices, fitted on countries that have all three. Imputed rows
    are flagged in the ``imputed`` column.
    """
    import pyreadr

    frame = next(iter(pyreadr.read_r(source_path("vdem")).values()))
    cols = ["country_text_id", "year", "e_wbgi_pve", "v2x_rule", "v2x_clphy"]
    df = frame[cols]
    wgi = df.dropna(subset=["e_wbgi_pve"]).sort_values("year").groupby("country_text_id").tail(1)
    vdem = (
        df[df["year"] >= 2015]
        .dropna(subset=["v2x_rule", "v2x_clphy"])
        .sort_values("year")
        .groupby("country_text_id")
        .tail(1)
        .set_index("country_text_id")
    )
    out = wgi.set_index("country_text_id")[["e_wbgi_pve", "year"]].rename(
        columns={"e_wbgi_pve": "value"}
    )
    out["imputed"] = False
    train = out.join(vdem[["v2x_rule", "v2x_clphy"]], how="inner")
    design = np.column_stack([np.ones(len(train)), train["v2x_rule"], train["v2x_clphy"]])
    coef, *_ = np.linalg.lstsq(design, train["value"].to_numpy(), rcond=None)
    missing = vdem.index.difference(out.index)
    if len(missing):
        m = vdem.loc[missing]
        pred = coef[0] + coef[1] * m["v2x_rule"] + coef[2] * m["v2x_clphy"]
        extra = pd.DataFrame(
            {"value": np.clip(pred, -2.5, 2.5), "year": m["year"], "imputed": True}, index=missing
        )
        out = pd.concat([out, extra])
    out.index.name = "iso_code"
    return out
