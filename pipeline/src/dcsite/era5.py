"""ERA5 1991–2020 monthly climatology from the Copernicus Climate Data Store (CDS).

The CDS serves monthly means per year; a 30-year request at 0.25° is ~1.9 GB. This module
fetches five years per request, one request at a time (the CDS rejects scripts that queue
many jobs), folds each block into running monthly sums and deletes it, so peak disk use
stays near 350 MB. The result is a single compact netCDF:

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


def monthly_sums(ds: xr.Dataset, name: str) -> tuple[Array, int]:
    """Sum of one variable per calendar month over a multi-year download.

    Returns a (12, lat, lon) array ordered Jan…Dec and the number of years, after checking
    that every month appears equally often (a complete block of years).
    """
    da = ds[name]
    time_dim = "valid_time" if "valid_time" in da.dims else "time"
    months = da[time_dim].dt.month.to_numpy()
    counts = np.bincount(months, minlength=13)[1:]
    if counts.min() == 0 or counts.min() != counts.max():
        raise ValueError(f"incomplete years for {name}: months per calendar month {counts}")
    values = da.to_numpy().astype("float64")
    sums = np.stack([values[months == m].sum(axis=0) for m in range(1, 13)])
    return sums, int(counts[0])


def _datastores_client():  # type: ignore[no-untyped-def]
    """ecmwf-datastores client (installed with cdsapi), used for resumable jobs."""
    from ecmwf.datastores import Client

    _client()  # same key checks and error message
    url = os.environ.get("CDSAPI_URL", DEFAULT_URL)
    key = os.environ.get("CDSAPI_KEY")
    return Client(url=url, key=key, progress=False) if key else Client(progress=False)


class Era5PendingError(RuntimeError):
    """A CDS job is still queued or running and ``wait=False`` was asked for."""


def _retrieve_resumable(
    request: dict[str, object], target: Path, poll_s: float = 60.0, wait: bool = True
) -> Path:
    """Submit ``request`` once and download its result to ``target``.

    The job id is saved next to the target, so a restarted process re-attaches to the queued
    job instead of submitting a duplicate (CDS queues can take hours per request).
    """
    import time

    if target.exists():
        return target
    client = _datastores_client()
    job_file = target.with_suffix(".job")
    remote = None
    if job_file.exists():
        remote = client.get_remote(job_file.read_text().strip())
        if remote.status in {"failed", "rejected", "dismissed", "deleted"}:
            log.warning("ERA5: job %s is %s; resubmitting", remote.request_id, remote.status)
            remote = None
    if remote is None:
        remote = client.submit(DATASET, request)
        job_file.write_text(remote.request_id)
        log.info("ERA5: submitted job %s for %s", remote.request_id, target.name)
    else:
        log.info("ERA5: re-attached to job %s for %s", remote.request_id, target.name)
    while not remote.results_ready:
        if not wait and remote.status not in {"failed", "rejected", "dismissed"}:
            msg = f"ERA5 job {remote.request_id} for {target.name} is {remote.status}"
            raise Era5PendingError(msg)
        if remote.status in {"failed", "rejected", "dismissed"}:
            job_file.unlink(missing_ok=True)
            raise RuntimeError(f"ERA5 job {remote.request_id} {remote.status}")
        time.sleep(poll_s)
    part = target.with_suffix(target.suffix + ".part")
    remote.download(str(part))
    part.replace(target)
    job_file.unlink(missing_ok=True)
    return target


def _fetch_block(block: tuple[int, ...], folder: Path, wait: bool = True) -> Path:
    target = folder / f"era5_{block[0]}_{block[-1]}.nc"
    if not target.exists():
        log.info("ERA5: requesting %d-%d", block[0], block[-1])
        request = _request(list(VARIABLES), list(block), list(range(1, 13)))
        _retrieve_resumable(request, target, wait=wait)
    return target


def _fetch_orography(folder: Path, wait: bool = True) -> tuple[Array, Array, Array]:
    """ERA5 model orography (m) with its native latitude / longitude axes."""
    target = folder / "era5_orography.nc"
    _retrieve_resumable(_request(["geopotential"], [2020], [1]), target, wait=wait)
    with xr.open_dataset(target) as ds:
        z = np.asarray(ds["z"].to_numpy()[0], dtype="float64") / G0
        lat = ds["latitude"].to_numpy().astype("float64")
        lon = ds["longitude"].to_numpy().astype("float64")
    return z, lat, lon


def build_climatology(
    out: Path, years: tuple[int, ...] = YEARS, block_years: int = 5, wait: bool = True
) -> Path:
    """Download ERA5 monthly means for ``years`` and write the monthly climatology to ``out``.

    Requests run one at a time, as the CDS asks (it rejects scripts that queue many jobs
    per dataset); 5-year blocks keep each request ~300 MB and the total to 7 requests.
    With ``wait=False`` it folds whatever has finished, submits the next request and raises
    :class:`Era5PendingError` instead of waiting in the CDS queue, so it can run on a schedule.
    """
    folder = out.parent / "era5_work"
    folder.mkdir(parents=True, exist_ok=True)
    state_path = folder / "accumulator.npz"
    if state_path.exists():
        state = dict(np.load(state_path))
        done = {int(y) for y in state.pop("years")}
    else:
        state, done = {}, set()
    todo = [y for y in years if y not in done]
    blocks = [tuple(todo[i : i + block_years]) for i in range(0, len(todo), block_years)]
    log.info("ERA5: %d of %d years cached, %d requests to go", len(done), len(years), len(blocks))
    grid = None
    for block in blocks:
        path = _fetch_block(block, folder, wait=wait)
        with xr.open_dataset(path) as ds:
            for name in VARIABLES.values():
                sums, n_years = monthly_sums(ds, name)
                if n_years != len(block):
                    raise ValueError(f"ERA5 {block}: got {n_years} years of {name}")
                state[name] = state.get(name, 0.0) + sums
            grid = ds["latitude"].to_numpy(), ds["longitude"].to_numpy()
        done.update(block)
        np.savez(state_path, years=np.array(sorted(done)), **state)
        path.unlink()
        log.info("ERA5: folded %d-%d (%d/%d years)", block[0], block[-1], len(done), len(years))
    z, lat, lon = _fetch_orography(folder, wait=wait)
    if grid is not None and not (np.allclose(grid[0], lat) and np.allclose(grid[1], lon)):
        raise ValueError("ERA5 data grid differs from the orography grid")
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
