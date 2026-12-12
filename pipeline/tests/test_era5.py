"""Tests for the ERA5 climatology builder (no network: the CDS client is never called)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from dcsite import era5


def _year(values_by_month: dict[int, float], shuffle: bool = True) -> xr.Dataset:
    months = list(values_by_month)
    if shuffle:
        months = months[::-1]
    times = pd.to_datetime([f"2000-{m:02d}-01" for m in months])
    data = np.stack([np.full((2, 3), values_by_month[m]) for m in months])
    return xr.Dataset(
        {"t2m": (("valid_time", "latitude", "longitude"), data)},
        coords={"valid_time": times, "latitude": [10.0, -10.0], "longitude": [0.0, 120.0, 240.0]},
    )


def test_monthly_sums_orders_by_calendar_month() -> None:
    ds = _year({m: float(m) for m in range(1, 13)})
    sums, n = era5.monthly_sums(ds, "t2m")
    assert n == 1 and sums.shape == (12, 2, 3)
    assert sums[:, 0, 0].tolist() == [float(m) for m in range(1, 13)]


def test_monthly_sums_over_two_years() -> None:
    a, b = _year({m: 1.0 for m in range(1, 13)}), _year({m: 3.0 for m in range(1, 13)})
    b = b.assign_coords(valid_time=b["valid_time"] + pd.Timedelta(days=366))
    sums, n = era5.monthly_sums(xr.concat([a, b], dim="valid_time"), "t2m")
    assert n == 2
    assert np.allclose(sums / n, 2.0)


def test_monthly_sums_rejects_incomplete_year() -> None:
    ds = _year({m: 0.0 for m in range(1, 12)})
    with pytest.raises(ValueError, match="incomplete years"):
        era5.monthly_sums(ds, "t2m")


def test_standardise_flips_latitude_and_rolls_longitude() -> None:
    lat = np.array([10.0, -10.0])
    lon = np.array([0.0, 120.0, 240.0])
    values = np.array([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]])
    v, la, lo = era5._standardise(values, lat, lon)
    assert la.tolist() == [-10.0, 10.0]
    assert lo.tolist() == [-120.0, 0.0, 120.0]
    assert v.tolist() == [[6.0, 4.0, 5.0], [3.0, 1.0, 2.0]]


def test_request_covers_requested_months() -> None:
    req = era5._request(["2m_temperature"], [1991], list(range(1, 13)))
    assert req["year"] == ["1991"]
    assert req["month"] == [f"{m:02d}" for m in range(1, 13)]
    assert req["product_type"] == ["monthly_averaged_reanalysis"]


def test_missing_key_fails_loudly(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CDSAPI_KEY", raising=False)
    monkeypatch.setenv("CDSAPI_RC", str(tmp_path / "missing.cdsapirc"))
    with pytest.raises(RuntimeError, match="CDSAPI_KEY"):
        era5._client()


def test_retrieve_resumable_no_wait(tmp_path, monkeypatch):  # type: ignore[no-untyped-def]
    """With wait=False a queued job raises Era5PendingError and keeps its job id."""
    import pytest

    from dcsite import era5

    class Remote:
        request_id = "job-1"
        status = "accepted"
        results_ready = False

    class Client:
        submitted = 0

        def submit(self, *_a):  # type: ignore[no-untyped-def]
            Client.submitted += 1
            return Remote()

        def get_remote(self, _id):  # type: ignore[no-untyped-def]
            return Remote()

    monkeypatch.setattr(era5, "_datastores_client", lambda: Client())
    target = tmp_path / "block.nc"
    for _ in range(2):
        with pytest.raises(era5.Era5PendingError):
            era5._retrieve_resumable({}, target, wait=False)
    assert Client.submitted == 1
    assert (tmp_path / "block.job").read_text() == "job-1"
