"""Scoring model: normalisation, hard constraints, weighted theme combination and ranking.

Everything here is pure (DataFrame / array in, DataFrame / array out) and unit-tested; the
orchestration that reads and writes files lives in :mod:`dcsite.score.run`.
"""

from __future__ import annotations

import operator
from collections.abc import Callable, Mapping

import numpy as np
import pandas as pd

from dcsite.config import Constraint, Layer, ScoringConfig
from dcsite.types import Array

_OPS: dict[str, Callable[[Array, float], Array]] = {
    ">": operator.gt,
    "<": operator.lt,
    ">=": operator.ge,
    "<=": operator.le,
}


def percentile_rank(values: Array) -> Array:
    """Mid-rank percentile in [0, 1]; ties share their average rank, NaN stays NaN."""
    s = pd.Series(values, dtype="float64")
    n = s.notna().sum()
    if n <= 1:
        return np.where(s.notna(), 0.5, np.nan)
    ranks = s.rank(method="average")
    return ((ranks - 1.0) / (n - 1.0)).to_numpy()


def minmax(values: Array, lo_q: float = 0.01, hi_q: float = 0.99) -> Array:
    """Min–max scaling to [0, 1] between robust quantiles (clipped outside them)."""
    v = np.asarray(values, dtype="float64")
    lo, hi = np.nanquantile(v, [lo_q, hi_q])
    if hi <= lo:
        return np.where(np.isnan(v), np.nan, 0.5)
    return np.clip((v - lo) / (hi - lo), 0.0, 1.0)


def normalise(values: Array, direction: str, method: str = "percentile") -> Array:
    """Normalise an indicator to [0, 1] where 1 is the most favourable value."""
    scaled = percentile_rank(values) if method == "percentile" else minmax(values)
    return scaled if direction == "higher_is_better" else 1.0 - scaled


def normalise_table(
    table: pd.DataFrame, layers: list[Layer], method: str = "percentile"
) -> pd.DataFrame:
    """Normalised score (``n_<id>``) for every layer present in ``table``."""
    out = pd.DataFrame(index=table.index)
    for layer in layers:
        out[f"n_{layer.id}"] = normalise(
            table[layer.id].to_numpy(dtype="float64"), layer.direction, method
        )
    return out


def constraint_mask(
    table: pd.DataFrame, constraints: list[Constraint], active: set[str] | None = None
) -> pd.DataFrame:
    """Boolean column ``x_<id>`` per constraint: True where the cell is *excluded*."""
    out = pd.DataFrame(index=table.index)
    for c in constraints:
        if active is not None and c.id not in active:
            continue
        values = table[c.indicator].to_numpy(dtype="float64")
        out[f"x_{c.id}"] = _OPS[c.op](values, c.value)
    return out


def theme_scores(norm: pd.DataFrame, themes: Mapping[str, list[str]]) -> pd.DataFrame:
    """Mean normalised score per theme (``t_<theme>``); NaN-aware."""
    out = pd.DataFrame(index=norm.index)
    for theme, indicators in themes.items():
        cols = [f"n_{i}" for i in indicators if f"n_{i}" in norm]
        out[f"t_{theme}"] = norm[cols].mean(axis=1, skipna=True)
    return out


def weighted_score(theme: pd.DataFrame, weights: Mapping[str, float]) -> Array:
    """Weighted mean of theme scores; weights are renormalised to sum to 1.

    Themes with weight 0 are ignored. A cell missing a theme is scored on the remaining
    themes (renormalising its weights), so a single gap does not drop the cell.
    """
    names = [t for t, w in weights.items() if w > 0]
    if not names:
        raise ValueError("at least one theme weight must be positive")
    w = np.array([weights[t] for t in names], dtype="float64")
    m = theme[[f"t_{t}" for t in names]].to_numpy(dtype="float64")
    valid = ~np.isnan(m)
    num = np.nansum(m * w, axis=1)
    den = (valid * w).sum(axis=1)
    return np.where(den > 0, num / np.where(den > 0, den, 1.0), np.nan)


def score_preset(
    theme: pd.DataFrame, excluded: Array, weights: Mapping[str, float]
) -> tuple[Array, Array]:
    """Score (NaN where excluded) and global rank (1 = best) for one weight vector."""
    score = weighted_score(theme, weights)
    score = np.where(excluded, np.nan, score)
    rank = pd.Series(score).rank(ascending=False, method="min").to_numpy()
    return score, rank


def region_ranking(
    cells: pd.DataFrame,
    score: Array,
    by: list[str],
    stat: str = "top_decile_mean",
    min_cells: int = 3,
) -> pd.DataFrame:
    """Rank regions (countries / admin-1) by a statistic of their cells' scores.

    ``top_decile_mean`` (default) averages the best 10 % of a region's scored cells (at least
    one), rewarding regions that contain excellent sites without penalising large regions for
    also containing poor land. Regions with fewer than ``min_cells`` scored cells are dropped.
    """
    df = cells[by].copy()
    df["score"] = score

    def _stat(s: pd.Series) -> float:
        v = np.sort(s.dropna().to_numpy())[::-1]
        if v.size == 0:
            return float("nan")
        if stat == "mean":
            return float(v.mean())
        if stat == "max":
            return float(v[0])
        k = max(1, int(np.ceil(0.1 * v.size)))
        return float(v[:k].mean())

    grouped = df.groupby(by, dropna=False)["score"]
    out = pd.DataFrame(
        {
            "score": grouped.apply(_stat),
            "n_scored": grouped.count(),
            "n_cells": grouped.size(),
        }
    ).reset_index()
    out = out[out["n_scored"] >= min_cells].sort_values("score", ascending=False)
    out["rank"] = np.arange(1, len(out) + 1)
    return out.reset_index(drop=True)


def themes_from_config(cfg: ScoringConfig) -> dict[str, list[str]]:
    """Theme → indicator ids, from the scoring configuration."""
    return {name: theme.indicators for name, theme in cfg.themes.items()}
