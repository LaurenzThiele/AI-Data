import numpy as np
import pandas as pd
import pytest

from dcsite.config import Constraint, load_scoring
from dcsite.score import model


def test_percentile_rank_ties_and_nan():
    r = model.percentile_rank(np.array([1.0, 2.0, 2.0, 3.0, np.nan]))
    assert r[0] == 0.0 and r[3] == 1.0
    assert r[1] == r[2] == pytest.approx(0.5)
    assert np.isnan(r[4])


def test_normalise_direction():
    v = np.array([10.0, 20.0, 30.0])
    assert np.allclose(model.normalise(v, "higher_is_better"), [0, 0.5, 1])
    assert np.allclose(model.normalise(v, "lower_is_better"), [1, 0.5, 0])


def test_minmax_robust_and_constant():
    v = np.arange(101, dtype=float)
    out = model.minmax(v)
    assert out.min() == 0.0 and out.max() == 1.0
    assert np.all(model.minmax(np.full(5, 3.0)) == 0.5)


def test_constraint_mask_ops():
    t = pd.DataFrame({"a": [1.0, 5.0, 10.0]})
    cs = [
        Constraint(id="hi", label="hi", indicator="a", op=">", value=4),
        Constraint(id="lo", label="lo", indicator="a", op="<", value=2),
    ]
    m = model.constraint_mask(t, cs)
    assert m["x_hi"].tolist() == [False, True, True]
    assert m["x_lo"].tolist() == [True, False, False]
    assert list(model.constraint_mask(t, cs, active={"hi"}).columns) == ["x_hi"]


def test_theme_scores_mean_of_indicators():
    norm = pd.DataFrame({"n_a": [0.0, 1.0], "n_b": [1.0, np.nan]})
    t = model.theme_scores(norm, {"x": ["a", "b"]})
    assert t["t_x"].tolist() == [0.5, 1.0]


def test_weighted_score_renormalises_and_skips_missing():
    theme = pd.DataFrame({"t_a": [1.0, 0.0, np.nan], "t_b": [0.0, 1.0, 0.5]})
    s = model.weighted_score(theme, {"a": 3.0, "b": 1.0})
    assert s[0] == pytest.approx(0.75)
    assert s[1] == pytest.approx(0.25)
    assert s[2] == pytest.approx(0.5)  # only theme b available
    with pytest.raises(ValueError):
        model.weighted_score(theme, {"a": 0.0, "b": 0.0})


def test_score_preset_excludes_and_ranks():
    theme = pd.DataFrame({"t_a": [0.2, 0.9, 0.5]})
    score, rank = model.score_preset(theme, np.array([False, True, False]), {"a": 1.0})
    assert np.isnan(score[1])
    assert rank[2] == 1 and rank[0] == 2


def test_region_ranking_top_decile_and_min_cells():
    cells = pd.DataFrame({"c": ["A"] * 20 + ["B"] * 5 + ["C"] * 2})
    score = np.concatenate([np.linspace(0, 1, 20), np.full(5, 0.6), np.full(2, 0.99)])
    r = model.region_ranking(cells, score, ["c"], "top_decile_mean", min_cells=3)
    assert list(r["c"]) == ["A", "B"]  # C dropped (2 cells)
    assert r.loc[0, "score"] == pytest.approx(np.mean([1.0, np.linspace(0, 1, 20)[-2]]))


def test_every_preset_scores_synthetic_table():
    cfg = load_scoring()
    rng = np.random.default_rng(0)
    theme = pd.DataFrame({f"t_{t}": rng.random(50) for t in cfg.themes})
    for preset in cfg.presets.values():
        score, rank = model.score_preset(theme, np.zeros(50, bool), preset.weights)
        assert np.all((score >= 0) & (score <= 1))
        assert sorted(rank) == list(range(1, 51))
