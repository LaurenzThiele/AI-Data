import numpy as np
import pytest

from dcsite.layers import physics


def test_lapse_rate_adjust_cools_with_height():
    t = physics.lapse_rate_adjust(15.0, z_fine=1000.0, z_coarse=0.0)
    assert t == pytest.approx(15.0 - 6.5)


def test_cooling_degree_days():
    t = np.full(12, 20.0)
    assert physics.cooling_degree_days(t) == pytest.approx(2.0 * physics.DAYS_IN_MONTH.sum())
    assert physics.cooling_degree_days(np.full(12, 10.0)) == 0.0
    with pytest.raises(ValueError):
        physics.cooling_degree_days(np.zeros(11))


def test_cdd_broadcasts_over_grid():
    t = np.full((12, 3, 4), 19.0)
    out = physics.cooling_degree_days(t)
    assert out.shape == (3, 4)


def test_day_length_equator_and_polar():
    assert physics.day_length_hours(0.0, 80) == pytest.approx(12.0, abs=0.1)
    assert physics.day_length_hours(80.0, 172) == pytest.approx(24.0)
    assert physics.day_length_hours(80.0, 355) == pytest.approx(0.0)


def test_thornthwaite_pet_plausible_ranges():
    lat = np.array([0.0, 52.0])
    tropical = np.full(12, 27.0)
    temperate = np.array([3, 4, 7, 10, 14, 17, 19, 19, 16, 12, 7, 4], dtype=float)
    t = np.stack([tropical, temperate], axis=1)
    pet = physics.thornthwaite_pet(t, lat)
    assert 1500 < pet[0] < 2200  # humid tropics ~1,600-1,900 mm
    assert 450 < pet[1] < 750  # NW Europe ~550-650 mm


def test_thornthwaite_zero_for_frozen_climate():
    pet = physics.thornthwaite_pet(np.full((12, 1), -10.0), np.array([75.0]))
    assert pet[0] == 0.0


def test_jb81_pga_decreases_with_distance_and_grows_with_magnitude():
    assert physics.jb81_pga(6.0, 10.0) > physics.jb81_pga(6.0, 50.0)
    assert physics.jb81_pga(7.0, 50.0) > physics.jb81_pga(6.0, 50.0)


def test_jb81_radius_inverts_pga():
    r = physics.jb81_radius_km(np.array([5.5, 7.0]), 0.05)
    assert np.allclose(physics.jb81_pga(np.array([5.5, 7.0]), r), 0.05, rtol=1e-6)
    assert 30 < r[0] < 45 and 60 < r[1] < 85


def test_cloud_transmittance_bounds():
    k = physics.cloud_transmittance(np.array([0.0, 2.0, 50.0]))
    assert k[0] == pytest.approx(1.0)
    assert 0.64 < k[2] < 0.66
    assert k[0] > k[1] > k[2]


def test_haversine_known_distance():
    # London → Paris ≈ 344 km
    assert physics.haversine_km(51.5074, -0.1278, 48.8566, 2.3522) == pytest.approx(344, abs=3)
