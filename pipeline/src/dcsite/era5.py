"""ERA5 1991–2020 monthly climatology from the Copernicus Climate Data Store (CDS).

The CDS serves monthly means per year; a 30-year request at 0.25° is ~1.9 GB. This module
fetches one year per request, folds it into running monthly sums and deletes the yearly
file, so peak disk use stays near 70 MB. The result is a single compact netCDF:

* ``t2m``  (month, lat, lon) 2 m air temperature, °C
* ``d2m``  (month, lat, lon) 2 m dew-point temperature, °C
* ``si10`` (month, lat, lon) 10 m wind speed, m/s (mean of hourly speeds, not of vectors)
* ``z``    (lat, lon) ERA5 model orography, m (geopotential / g)

Authentication: the CDS API key is read from ``CDSAPI_KEY`` (or ``~/.cdsapirc``), see
https://cds.climate.copernicus.eu/how-to-api. The account must have accepted the dataset's
CC-BY licence on the dataset page. Progress is checkpointed, so an interrupted build resumes.
"""

from __future__ import annotations

import logging
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import xarray as xr

from dcsite.types import Array

log = logging.getLogger(__name__)

DATASET = "reanalysis-era5-single-levels-monthly-means"
YEARS = tuple(range(1991, 2021))
VARIABLES = {"2m_temperature": "t2m", "2m_dewpoint_temperature": "d2m", "10m_wind_speed": "si10"}
G0 = 9.80665  # m/s², standard gravity
DEFAULT_URL = "https://cds.climate.copernicus.eu/api"


def _client():  # type: ignore[no-untyped-def]
    import cdsapi

    url = os.environ.get("CDSAPI_URL", DEFAULT_URL)
    key = os.environ.get("CDSAPI_KEY")
    rc = Path(os.environ.get("CDSAPI_RC", Path.home() / ".cdsapirc"))
    if not key and not rc.exists():
        raise RuntimeError(
            "ERA5 needs a Copernicus CDS API key: set CDSAPI_KEY (or create ~/.cdsapirc). "
            "Get it from your profile at https://cds.climate.copernicus.eu/profile and accept "
            "the CC-BY licence on the ERA5 monthly-means dataset page."
        )
    if key:
        return cdsapi.Client(url=url, key=key, quiet=True, progress=False)
    return cdsapi.Client(quiet=True, progress=False)


def _request(variables: list[str], years: list[int], months: list[int]) -> dict[str, object]:
    return {
        "product_type": ["monthly_averaged_reanalysis"],
        "variable": variables,
        "year": [str(y) for y in years],
        "month": [f"{m:02d}" for m in months],
        "time": ["00:00"],
        "data_format": "netcdf",
        "download_format": "unarchived",
    }


def _standardise(values: Array, lat: Array, lon: Array) -> tuple[Array, Array, Array]:
    """Latitude ascending, longitude rolled to [-180, 180) (last two axes)."""
    lon = np.where(lon >= 180.0, lon - 360.0, lon)
    lo, la = np.argsort(lon), np.argsort(lat)
    return values[..., la, :][..., lo], lat[la], lon[lo]


def monthly_from_year(ds: xr.Dataset, name: str) -> Array:
    """(12, lat, lon) array for one variable of a one-year download, ordered Jan…Dec."""
    da = ds[name]
    time_dim = "valid_time" if "valid_time" in da.dims else "time"
    months = da[time_dim].dt.month.to_numpy()
    if sorted(months.tolist()) != list(range(1, 13)):
        raise ValueError(f"expected 12 months for {name}, got {months.tolist()}")
    return da.to_numpy()[np.argsort(months)].astype("float64")


def _fetch_year(year: int, folder: Path) -> Path:
    target = folder / f"era5_{year}.nc"
    if not target.exists():
        part = target.with_suffix(".nc.part")
        log.info("ERA5: requesting %d", year)
        _client().retrieve(DATASET, _request(list(VARIABLES), [year], list(range(1, 13))), part)
        part.replace(target)
    return target


def _fetch_orography(folder: Path) -> tuple[Array, Array, Array]:
    """ERA5 model orography (m) with its native latitude / longitude axes."""
    target = folder / "era5_orography.nc"
    if not target.exists():
        part = target.with_suffix(".nc.part")
        _client().retrieve(DATASET, _request(["geopotential"], [2020], [1]), part)
        part.replace(target)
    with xr.open_dataset(target) as ds:
        z = np.asarray(ds["z"].to_numpy()[0], dtype="float64") / G0
        lat = ds["latitude"].to_numpy().astype("float64")
        lon = ds["longitude"].to_numpy().astype("float64")
    return z, lat, lon


def build_climatology(out: Path, years: tuple[int, ...] = YEARS, workers: int = 4) -> Path:
    """Download ERA5 monthly means for ``years`` and write the monthly climatology to ``out``."""
    folder = out.parent / "era5_work"
    folder.mkdir(parents=True, exist_ok=True)
    state_path = folder / "accumulator.npz"
    if state_path.exists():
        state = dict(np.load(state_path))
        done = {int(y) for y in state.pop("years")}
    else:
        state, done = {}, set()
    todo = [y for y in years if y not in done]
    log.info("ERA5: %d of %d years cached, fetching %d", len(done), len(years), len(todo))
    z, lat, lon = _fetch_orography(folder)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for year, path in zip(todo, pool.map(lambda y: _fetch_year(y, folder), todo), strict=True):
            with xr.open_dataset(path) as ds:
                if not np.allclose(ds["latitude"].to_numpy(), lat):
                    raise ValueError(f"ERA5 {year}: grid differs from the orography grid")
                for name in VARIABLES.values():
                    state[name] = state.get(name, 0.0) + monthly_from_year(ds, name)
            done.add(year)
            np.savez(state_path, years=np.array(sorted(done)), **state)
            path.unlink()
            log.info("ERA5: folded %d (%d/%d)", year, len(done), len(years))
    n = len(done)
    data = {name: state[name] / n for name in VARIABLES.values()}
    data["t2m"] -= 273.15
    data["d2m"] -= 273.15
    out_vars: dict[str, tuple[tuple[str, ...], Array]] = {}
    for name, values in data.items():
        v, _, _ = _standardise(values, lat, lon)
        out_vars[name] = (("month", "lat", "lon"), v.astype("float32"))
    zs, la, lo = _standardise(z, lat, lon)
    out_vars["z"] = (("lat", "lon"), zs.astype("float32"))
    ds_out = xr.Dataset(
        out_vars,
        coords={"month": np.arange(1, 13), "lat": la, "lon": lo},
        attrs={
            "title": f"ERA5 monthly climatology {min(done)}-{max(done)}",
            "source": f"Copernicus Climate Change Service, {DATASET}",
            "licence": "CC-BY 4.0",
            "units": "t2m, d2m: degC; si10: m/s; z: m",
        },
    )
    enc = {k: {"zlib": True, "complevel": 4} for k in out_vars}
    part = out.with_suffix(".nc.part")
    ds_out.to_netcdf(part, encoding=enc)
    part.replace(out)
    log.info("ERA5: wrote %s (%.1f MB)", out, out.stat().st_size / 1e6)
    return out
