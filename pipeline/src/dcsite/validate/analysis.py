"""Validation, weight-sensitivity and correlation analyses (pure functions, unit-tested)."""

from __future__ import annotations

import geopandas as gpd
import h3
import numpy as np
import pandas as pd
from scipy.stats import mannwhitneyu, spearmanr
from sklearn.metrics import roc_auc_score, roc_curve

from dcsite.types import Array

# ATLAS country labels that differ from Natural Earth NAME / NAME_LONG values.
COUNTRY_ALIASES = {
    "United States": "United States of America",
    "USA": "United States of America",
    "UK": "United Kingdom",
    "Russia": "Russia",
    "Czech Republic": "Czechia",
    "South Korea": "South Korea",
    "Korea": "South Korea",
    "Hong Kong": "Hong Kong",
    "UAE": "United Arab Emirates",
}


def clean_dc_points(points: gpd.GeoDataFrame, countries: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Coordinate QA for the data-centre atlas.

    A point is kept when it falls inside (or within ~25 km of) the country its record names.
    Points whose latitude or longitude sign was evidently flipped (e.g. Singapore at 1.35°S)
    are repaired when the flipped location lands in the named country; others are dropped.
    Adds ``qa`` ∈ {ok, repaired} and ``iso3`` columns.
    """
    names = countries[["NAME", "NAME_LONG", "ADMIN", "iso3", "geometry"]].copy()
    lookup: dict[str, str] = {}
    for col in ("NAME", "NAME_LONG", "ADMIN"):
        lookup.update({str(k).lower(): v for k, v in zip(names[col], names["iso3"], strict=True)})
    for alias, target in COUNTRY_ALIASES.items():
        if target.lower() in lookup:
            lookup[alias.lower()] = lookup[target.lower()]
    pts = points.copy()
    pts["claimed"] = pts["country"].astype(str).str.lower().map(lookup)
    pts = pts.dropna(subset=["claimed"]).reset_index(drop=True)
    geo = names.set_index("iso3").geometry
    buffered = gpd.GeoSeries(geo.to_crs("ESRI:54009").buffer(25_000), crs="ESRI:54009").to_crs(
        "EPSG:4326"
    )
    buffered = buffered[~buffered.index.duplicated()]

    def _inside(lon: Array, lat: Array) -> Array:
        cand = gpd.GeoSeries(gpd.points_from_xy(lon, lat), crs="EPSG:4326")
        shapes = buffered.reindex(pts["claimed"]).reset_index(drop=True)
        ok = np.zeros(len(pts), dtype=bool)
        has = shapes.notna().to_numpy()
        ok[has] = cand[has].within(gpd.GeoSeries(shapes[has], crs="EPSG:4326")).to_numpy()
        return ok

    lon, lat = pts["lon"].to_numpy(), pts["lat"].to_numpy()
    ok = _inside(lon, lat)
    qa = np.where(ok, "ok", "")
    for flon, flat in ((lon, -lat), (-lon, lat), (-lon, -lat)):
        fixable = (qa == "") & _inside(flon, flat)
        lon = np.where(fixable, flon, lon)
        lat = np.where(fixable, flat, lat)
        qa = np.where(fixable, "repaired", qa)
    pts["lon"], pts["lat"], pts["qa"] = lon, lat, qa
    pts = pts[pts["qa"] != ""].copy()
    pts["iso3"] = pts["claimed"]
    pts["geometry"] = gpd.points_from_xy(pts["lon"], pts["lat"])
    return pts.drop(columns=["claimed"]).reset_index(drop=True)


def points_to_cells(lat: Array, lon: Array, res: int) -> pd.Series:
    """H3 cell of each point."""
    return pd.Series([h3.latlng_to_cell(a, b, res) for a, b in zip(lat, lon, strict=True)])


def discrimination(score: Array, positive: Array) -> dict[str, float]:
    """ROC AUC, Mann–Whitney p-value and top-decile enrichment of ``score`` for ``positive``."""
    valid = ~np.isnan(score)
    s, y = score[valid], positive[valid].astype(bool)
    auc = float(roc_auc_score(y, s))
    p = float(mannwhitneyu(s[y], s[~y], alternative="greater").pvalue)
    top = s >= np.quantile(s, 0.9)
    enrichment = float(y[top].mean() / y.mean()) if y.mean() > 0 else float("nan")
    return {
        "auc": auc,
        "mannwhitney_p": p,
        "top_decile_enrichment": enrichment,
        "n_positive": int(y.sum()),
        "n_total": int(y.size),
        "median_positive": float(np.median(s[y])),
        "median_other": float(np.median(s[~y])),
    }


def roc_points(score: Array, positive: Array) -> tuple[Array, Array]:
    """False- and true-positive rates for an ROC plot."""
    valid = ~np.isnan(score)
    fpr, tpr, _ = roc_curve(positive[valid].astype(bool), score[valid])
    return fpr, tpr


def dirichlet_weights(n_themes: int, n: int, alpha: float, seed: int) -> Array:
    """``n`` random weight vectors (rows sum to 1) from a symmetric Dirichlet(α)."""
    rng = np.random.default_rng(seed)
    return rng.dirichlet(np.full(n_themes, alpha), size=n)


def rank_stability(
    theme_matrix: Array,
    excluded: Array,
    weights: Array,
    top_fraction: float = 0.05,
    chunk: int = 100,
) -> Array:
    """Share of weight scenarios in which each cell is in the global top ``top_fraction``.

    ``theme_matrix`` is (cells × themes) with NaN for missing themes (renormalised per cell,
    as in the main model); excluded cells always get 0.
    """
    m = np.nan_to_num(theme_matrix, nan=0.0)
    valid = (~np.isnan(theme_matrix)).astype("float64")
    eligible = ~excluded
    k = max(1, round(top_fraction * int(eligible.sum())))
    hits = np.zeros(len(m))
    for start in range(0, len(weights), chunk):
        w = weights[start : start + chunk].T  # themes × scenarios
        scores = (m @ w) / np.maximum(valid @ w, 1e-12)  # cells × scenarios
        scores[~eligible] = -np.inf
        thresh = np.partition(scores, -k, axis=0)[-k]
        hits += (scores >= thresh).sum(axis=1)
    return hits / len(weights)


def country_rank_stability(
    theme_matrix: Array,
    excluded: Array,
    groups: Array,
    weights: Array,
    top_n: int = 10,
) -> pd.DataFrame:
    """Share of scenarios in which each country is in the top ``top_n`` (best-decile mean)."""
    m = np.nan_to_num(theme_matrix, nan=0.0)
    valid = (~np.isnan(theme_matrix)).astype("float64")
    keep = ~excluded
    codes, inverse = np.unique(groups[keep], return_inverse=True)
    counts = np.bincount(inverse)
    eligible = counts >= 3
    order_in_group = np.argsort(inverse, kind="stable")
    starts = np.concatenate([[0], np.cumsum(counts)[:-1]])
    in_top = np.zeros(len(codes))
    rank_sum = np.zeros(len(codes))
    for w in weights:
        s = (m[keep] @ w) / np.maximum(valid[keep] @ w, 1e-12)
        sorted_s = s[order_in_group]
        stat = np.full(len(codes), -np.inf)
        for g in np.flatnonzero(eligible):
            vals = np.sort(sorted_s[starts[g] : starts[g] + counts[g]])[::-1]
            kk = max(1, int(np.ceil(0.1 * vals.size)))
            stat[g] = vals[:kk].mean()
        ranks = np.empty(len(codes))
        ranks[np.argsort(-stat)] = np.arange(1, len(codes) + 1)
        in_top += ranks <= top_n
        rank_sum += ranks
    return (
        pd.DataFrame(
            {
                "iso3": codes,
                "share_top": in_top / len(weights),
                "mean_rank": rank_sum / len(weights),
                "eligible": eligible,
            }
        )
        .query("eligible")
        .drop(columns="eligible")
        .sort_values(["share_top", "mean_rank"], ascending=[False, True])
        .reset_index(drop=True)
    )


def spearman_matrix(table: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    """Spearman rank correlation between indicators."""
    rho, _ = spearmanr(table[columns].to_numpy(), nan_policy="omit")
    return pd.DataFrame(rho, index=columns, columns=columns)


def strong_pairs(corr: pd.DataFrame, threshold: float = 0.7) -> list[tuple[str, str, float]]:
    """Indicator pairs with |ρ| ≥ threshold (possible double counting)."""
    cols = list(corr.columns)
    out = []
    for i, a in enumerate(cols):
        for b in cols[i + 1 :]:
            r = float(corr.to_numpy()[i, cols.index(b)])
            if abs(r) >= threshold:
                out.append((a, b, r))
    return sorted(out, key=lambda x: -abs(x[2]))
