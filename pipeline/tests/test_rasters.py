"""Tests for the raster helpers (interpolation, aggregation, smoothing, nearest distance)."""

from __future__ import annotations

import numpy as np

from dcsite.layers.rasters import COARSE, TargetGrid, block_mean, interp_to, nearest_km, smooth_km


def test_target_grid_covers_globe() -> None:
    g = TargetGrid(10.0)
    assert g.lat.shape == (18,) and g.lon.shape == (36,)
    assert g.lat[0] == -85.0 and g.lon[-1] == 175.0
    lat2, lon2 = g.mesh()
    assert lat2.shape == lon2.shape == (18, 36)


def test_interp_reproduces_linear_field_and_wraps_longitude() -> None:
    lat = np.arange(-88.75, 90, 2.5)
    lon = np.arange(-180, 180, 2.5)
    lat2, _ = np.meshgrid(lat, lon, indexing="ij")
    out = interp_to(lat2.copy(), lat, lon, COARSE)
    tlat, _ = COARSE.mesh()
    inside = np.abs(tlat) < 88
    assert np.allclose(out[inside], tlat[inside], atol=1e-9)
    assert np.isfinite(out).all()
    # periodic longitude: a field depending on lon only stays continuous across ±180
    lon2 = np.broadcast_to(np.cos(np.deg2rad(lon)), (lat.size, lon.size)).copy()
    wrapped = interp_to(lon2, lat, lon, COARSE)
    assert abs(wrapped[180, 0] - wrapped[180, -1]) < 1e-3


def test_block_mean() -> None:
    a = np.arange(16, dtype=float).reshape(4, 4)
    assert np.array_equal(block_mean(a, 2), np.array([[2.5, 4.5], [10.5, 12.5]]))


def test_smooth_km_conserves_constant_and_spreads_spike() -> None:
    g = TargetGrid(1.0)
    const = np.full((180, 360), 3.0)
    assert np.allclose(smooth_km(const, g, 100.0), 3.0)
    spike = np.zeros((180, 360))
    spike[90, 180] = 1.0
    sm = smooth_km(spike, g, 200.0)
    assert sm[90, 180] < 1.0 and sm[90, 181] > 0 and sm[91, 180] > 0
    assert abs(sm.sum() - 1.0) < 0.05


def test_nearest_km() -> None:
    targets = np.array([[0.0, 0.0], [0.0, 90.0]])
    dist, idx = nearest_km(np.array([[0.0, 1.0], [0.0, 89.0]]), targets)
    assert list(idx) == [0, 1]
    assert np.allclose(dist, 111.19, atol=0.1)


def test_densify_track_limits_step_and_crosses_antimeridian() -> None:
    from dcsite.layers import physics
    from dcsite.layers.rasters import _densify_track

    track = np.array([[10.0, 179.0], [10.0, -179.0]])  # 2° east across the antimeridian
    pts = _densify_track(track, max_step_km=25.0)
    steps = physics.haversine_km(pts[:-1, 0], pts[:-1, 1], pts[1:, 0], pts[1:, 1])
    assert steps.max() <= 25.0 + 1e-6
    assert len(pts) >= 9  # ~219 km in ≤ 25 km steps
    assert np.all(np.abs(pts[:, 1]) >= 179.0 - 1e-9)  # never wraps the long way round
    assert _densify_track(track[:1], 25.0).shape == (1, 2)
