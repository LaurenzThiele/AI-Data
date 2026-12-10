import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import box

from dcsite.validate import analysis


def test_discrimination_perfect_and_random():
    score = np.linspace(0, 1, 100)
    pos = score > 0.8
    d = analysis.discrimination(score, pos)
    assert d["auc"] == pytest.approx(1.0)
    assert d["top_decile_enrichment"] > 4
    rng = np.random.default_rng(1)
    d2 = analysis.discrimination(rng.random(4000), rng.random(4000) > 0.9)
    assert 0.45 < d2["auc"] < 0.55


def test_dirichlet_weights_rows_sum_to_one():
    w = analysis.dirichlet_weights(9, 50, 1.0, 0)
    assert w.shape == (50, 9)
    assert np.allclose(w.sum(axis=1), 1.0)


def test_rank_stability_dominant_cell_always_top():
    rng = np.random.default_rng(0)
    m = rng.random((200, 3)) * 0.5
    m[0] = 1.0  # best on every theme
    excluded = np.zeros(200, bool)
    excluded[1] = True
    m[1] = 1.0  # excluded even though perfect
    w = analysis.dirichlet_weights(3, 100, 1.0, 0)
    stab = analysis.rank_stability(m, excluded, w, top_fraction=0.05)
    assert stab[0] == 1.0
    assert stab[1] == 0.0
    assert stab.min() >= 0 and stab.max() <= 1


def test_country_rank_stability_orders_groups():
    m = np.vstack([np.full((5, 2), 0.9), np.full((5, 2), 0.1), np.full((5, 2), 0.5)])
    groups = np.array(["A"] * 5 + ["B"] * 5 + ["C"] * 5)
    w = analysis.dirichlet_weights(2, 20, 1.0, 0)
    out = analysis.country_rank_stability(m, np.zeros(15, bool), groups, w, top_n=1)
    assert out.iloc[0]["iso3"] == "A"
    assert out.iloc[0]["share_top"] == 1.0


def test_spearman_and_strong_pairs():
    x = np.arange(50, dtype=float)
    t = pd.DataFrame({"a": x, "b": x**2, "c": -x, "d": np.sin(x)})
    corr = analysis.spearman_matrix(t, ["a", "b", "c", "d"])
    pairs = analysis.strong_pairs(corr, 0.9)
    names = {(a, b) for a, b, _ in pairs}
    assert ("a", "b") in names and ("a", "c") in names
    assert all(abs(r) >= 0.9 for *_, r in pairs)


def test_clean_dc_points_repairs_sign_flip_and_drops_bad():
    countries = gpd.GeoDataFrame(
        {"NAME": ["Testland"], "NAME_LONG": ["Testland"], "ADMIN": ["Testland"], "iso3": ["TST"]},
        geometry=[box(100.0, 0.5, 105.0, 3.0)],
        crs="EPSG:4326",
    )
    pts = gpd.GeoDataFrame(
        {"country": ["Testland", "Testland", "Testland", "Nowhere"]},
        geometry=gpd.points_from_xy([103.8, 103.8, 50.0, 103.8], [1.35, -1.35, 50.0, 1.35]),
        crs="EPSG:4326",
    )
    pts["lon"], pts["lat"] = pts.geometry.x, pts.geometry.y
    out = analysis.clean_dc_points(pts, countries)
    assert len(out) == 2
    assert list(out["qa"]) == ["ok", "repaired"]
    assert out["lat"].tolist() == [1.35, 1.35]
