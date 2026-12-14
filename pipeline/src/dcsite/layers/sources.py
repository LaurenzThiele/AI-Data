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


def read_era5_climatology(variable: str) -> Grid:
    """One variable of the ERA5 1991–2020 monthly climatology.

    ``t2m`` / ``d2m`` (°C) and ``si10`` (m/s) have shape (12, lat, lon); ``z`` (model
    orography, m) has shape (lat, lon).

    The file written by :func:`dcsite.era5.build_climatology` is already on the standard
    grid convention (lat ascending, lon in [-180, 180)).
    """
    with xr.open_dataset(source_path("era5_monthly")) as ds:
        values = ds[variable].to_numpy().astype("float64")
        lat = ds["lat"].to_numpy().astype("float64")
        lon = ds["lon"].to_numpy().astype("float64")
    return values, lat, lon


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


def _zip_member(source_id: str, member: str) -> str:
    """GDAL ``/vsizip`` path to a file inside a downloaded zip (read without extracting)."""
    return f"/vsizip/{source_path(source_id)}/{member}"


GSA_PVOUT_MEMBER = "World_PVOUT_GISdata_LTAy_AvgDailyTotals_GlobalSolarAtlas-v2_GEOTIFF/PVOUT.tif"
AQUEDUCT_GDB = "Aqueduct40_waterrisk_download_Y2023M07D05/GDB/Aq40_Y2023D07M05.gdb"


def pvout_path() -> str:
    """Global Solar Atlas PVOUT GeoTIFF (kWh/kWp per day, long-term yearly average)."""
    return _zip_member("gsa_pvout", GSA_PVOUT_MEMBER)


def read_aqueduct_baseline() -> gpd.GeoDataFrame:
    """Aqueduct 4.0 baseline annual water stress per sub-basin × admin-1 polygon.

    ``bws`` is the 0–5 score; "arid and low water use" (−1) counts as 5 (no water to
    compete for) and "no data" (−9999) becomes NaN.
    """
    gdf = gpd.read_file(
        _zip_member("aqueduct", AQUEDUCT_GDB),
        layer="baseline_annual",
        columns=["bws_score", "bws_label"],
    )
    score = gdf["bws_score"].astype("float64")
    score = score.where(score != -1.0, 5.0)
    gdf["bws"] = score.where(score >= 0.0)
    return gdf[["bws", "geometry"]]


def read_ibtracs(min_wind_kt: float = 64.0) -> pd.DataFrame:
    """IBTrACS (since 1980) track points at hurricane / typhoon strength.

    Wind is the US agency estimate (1-min sustained, kt) where present, otherwise the WMO
    agency's (mostly 10-min; scaled by 1/0.88 to a 1-min equivalent). Returns ``sid``,
    ``year``, ``lat``, ``lon``, ``wind_kt``.
    """
    cols = ["SID", "SEASON", "ISO_TIME", "LAT", "LON", "USA_WIND", "WMO_WIND", "WMO_AGENCY"]
    df = pd.read_csv(
        source_path("ibtracs"), usecols=cols, skiprows=[1], low_memory=False, na_values=[" "]
    )
    usa = pd.to_numeric(df["USA_WIND"], errors="coerce")
    wmo = pd.to_numeric(df["WMO_WIND"], errors="coerce")
    is_usa = df["WMO_AGENCY"].astype(str).isin(["hurdat_atl", "hurdat_epa", "atcf", "cphc"])
    wmo_1min = np.where(is_usa, wmo, wmo / 0.88)
    wind = usa.fillna(pd.Series(wmo_1min, index=df.index))
    out = pd.DataFrame(
        {
            "sid": df["SID"].astype(str),
            "year": pd.to_numeric(df["SEASON"], errors="coerce"),
            "lat": pd.to_numeric(df["LAT"], errors="coerce"),
            "lon": pd.to_numeric(df["LON"], errors="coerce"),
            "wind_kt": wind,
        }
    ).dropna()
    out["lon"] = ((out["lon"] + 180.0) % 360.0) - 180.0
    return out[out["wind_kt"] >= min_wind_kt].reset_index(drop=True)


def read_gridfinder_lines() -> gpd.GeoSeries:
    """Predicted (gridfinder) medium- and high-voltage network (line geometries, EPSG:4326)."""
    gdf = gpd.read_file(source_path("gridfinder"), columns=[])
    return gdf.geometry


def read_epoch_clusters() -> pd.DataFrame:
    """Epoch AI GPU clusters, one row per site, with a flag for site-level coordinates.

    Epoch places clusters whose address is unknown (including all of China, which the public
    dataset anonymises) at the country centroid. Those rows have ``precise = False``. A site
    with several build phases (for example three Colossus phases at one address) keeps the
    phase with the most compute, since the phases share one location.
    """
    raw = pd.read_csv(source_path("epoch_gpu_clusters"))
    raw = raw[raw["latitude"].notna() & raw["longitude"].notna()]
    loc = raw["Location"].fillna("").astype(str).str.strip()
    country = raw["Country"].fillna("").astype(str).str.strip()
    df = pd.DataFrame(
        {
            "name": raw["Name"].astype(str),
            "owner": raw["Owner"].fillna("").astype(str),
            "country": country,
            "sector": raw["Sector"].fillna("").astype(str),
            "certainty": raw["Certainty"].fillna("").astype(str),
            "first_operational": raw["First Operational Date"].fillna("").astype(str),
            "power_mw": pd.to_numeric(raw["Power Capacity (MW)"], errors="coerce"),
            "h100e": pd.to_numeric(raw["H100 equivalents"], errors="coerce"),
            "lat": raw["latitude"].astype("float64"),
            "lon": raw["longitude"].astype("float64"),
            "precise": (loc != "") & (loc != country),
        }
    )
    key = [df["lat"].round(3), df["lon"].round(3)]
    df = df.sort_values("h100e", ascending=False, na_position="last")
    sites = df.groupby(key, sort=False).head(1).copy()
    sites["n_entries"] = df.groupby(key, sort=False)["name"].transform("size").loc[sites.index]
    return sites.reset_index(drop=True)
