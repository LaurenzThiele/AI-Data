"""Validation orchestration: write results JSON, rank stability and publication figures."""

from __future__ import annotations

import json
import logging

import geopandas as gpd
import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from dcsite.config import load_registry, load_scoring
from dcsite.download import source_path
from dcsite.figures import hex_image, map_figure, pixel_index
from dcsite.layers.sources import read_dc_atlas, read_epoch_clusters
from dcsite.paths import DOCS_DIR, FIGURES_DIR, PROCESSED_DIR, scores_path
from dcsite.score.model import weighted_score
from dcsite.validate import analysis

mpl.use("Agg")
log = logging.getLogger(__name__)
OUT = FIGURES_DIR / "analysis"
INK, MUTED, ACCENT, GREY = "#1f2933", "#7b8794", "#2a6f97", "#c9d1d9"


def _style(ax: plt.Axes) -> None:
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.spines["left"].set_color(GREY)
    ax.spines["bottom"].set_color(GREY)
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.yaxis.label.set_color(INK)
    ax.xaxis.label.set_color(INK)


def _save(fig: plt.Figure, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(OUT / name, dpi=150, bbox_inches="tight")
    plt.close(fig)


def load_validation_points(res: int) -> gpd.GeoDataFrame:
    """Cleaned ATLAS data-centre points with their H3 cell."""
    countries = gpd.read_file(
        source_path("ne_countries"), columns=["NAME", "NAME_LONG", "ADMIN", "ADM0_A3", "ISO_A3_EH"]
    )
    countries["iso3"] = np.where(
        countries["ISO_A3_EH"].isin(["-99", None]), countries["ADM0_A3"], countries["ISO_A3_EH"]
    )
    countries["geometry"] = countries.geometry.make_valid()
    pts = analysis.clean_dc_points(read_dc_atlas(), countries)
    pts["h3"] = analysis.points_to_cells(pts["lat"].to_numpy(), pts["lon"].to_numpy(), res)
    return pts


def run_validation(res: int = 4) -> dict[str, object]:
    """Run all analyses for resolution ``res``; returns the results dictionary."""
    cfg = load_scoring()
    scored = pd.read_parquet(scores_path(res))
    themes = list(cfg.themes)
    theme_m = scored[[f"t_{t}" for t in themes]].to_numpy(dtype="float64")
    excluded = scored["excluded"].to_numpy()
    results: dict[str, object] = {}

    # ---------------------------------------------------------------- validation
    raw = read_dc_atlas()
    pts = load_validation_points(res)
    dc_cells = set(pts["h3"])
    positive = scored["h3"].isin(dc_cells).to_numpy()
    results["validation_points"] = {
        "raw_points": len(raw),
        "kept_points": len(pts),
        "repaired_sign_flips": int((pts["qa"] == "repaired").sum()),
        "cells_with_dc": int(positive.sum()),
        "cells_with_dc_in_grid": len(dc_cells & set(scored["h3"])),
    }
    disc: dict[str, dict[str, float]] = {}
    for name in cfg.presets:
        # Unconstrained score: existing sites may sit in excluded cells (e.g. seismic Japan).
        s = weighted_score(scored[[f"t_{t}" for t in themes]], cfg.presets[name].weights)
        disc[name] = analysis.discrimination(s, positive)
    for t in themes:
        disc[f"theme:{t}"] = analysis.discrimination(scored[f"t_{t}"].to_numpy(), positive)
    disc["baseline:pop_potential"] = analysis.discrimination(
        scored["pop_potential"].to_numpy(dtype="float64"), positive
    )
    results["discrimination"] = disc

    # Secondary set: AI compute sites (Epoch AI GPU clusters with site-level coordinates).
    ai = read_epoch_clusters()
    ai = ai[ai["precise"]]
    ai_cells = set(analysis.points_to_cells(ai["lat"].to_numpy(), ai["lon"].to_numpy(), res))
    ai_pos = scored["h3"].isin(ai_cells).to_numpy()
    ai_disc = {
        name: analysis.discrimination(
            weighted_score(scored[[f"t_{t}" for t in themes]], cfg.presets[name].weights), ai_pos
        )
        for name in cfg.presets
    }
    ai_disc["baseline:pop_potential"] = analysis.discrimination(
        scored["pop_potential"].to_numpy(dtype="float64"), ai_pos
    )
    results["ai_sites"] = {
        "sites": len(ai),
        "cells_with_site": int(ai_pos.sum()),
        "excluded_share": float(excluded[ai_pos].mean()) if ai_pos.any() else float("nan"),
        "discrimination": ai_disc,
    }
    log.info("AI-site AUC (balanced) = %.3f", ai_disc["balanced"]["auc"])
    results["dc_cells_excluded_share"] = float(excluded[positive].mean())
    log.info("balanced AUC = %.3f", disc["balanced"]["auc"])

    # ---------------------------------------------------------------- sensitivity
    sc = cfg.sensitivity
    weights = analysis.dirichlet_weights(len(themes), sc.n_scenarios, sc.dirichlet_alpha, sc.seed)
    stab = analysis.rank_stability(theme_m, excluded, weights, sc.top_fraction)
    scored["stab_top5"] = stab.astype("float32")
    scored.to_parquet(scores_path(res), index=False)
    country_stab = analysis.country_rank_stability(
        theme_m, excluded, scored["iso3"].to_numpy(), weights[: min(500, len(weights))], top_n=10
    )
    names = scored.drop_duplicates("iso3").set_index("iso3")["country"]
    country_stab["country"] = country_stab["iso3"].map(names)
    country_stab.to_csv(PROCESSED_DIR / "rankings" / "country_rank_stability.csv", index=False)
    results["sensitivity"] = {
        "n_scenarios": sc.n_scenarios,
        "dirichlet_alpha": sc.dirichlet_alpha,
        "cells_always_top5": int((stab >= 0.99).sum()),
        "cells_top5_majority": int((stab >= 0.5).sum()),
        "cells_ever_top5": int((stab > 0).sum()),
        "top_countries": country_stab.head(15).to_dict(orient="records"),
    }

    # ---------------------------------------------------------------- correlation
    ids = [layer.id for layer in load_registry().layers if layer.id in scored]
    corr = analysis.spearman_matrix(scored, ids)
    corr.to_csv(PROCESSED_DIR / "indicator_correlation.csv")
    pairs = analysis.strong_pairs(corr, 0.7)
    results["strong_correlations"] = [{"a": a, "b": b, "rho": r} for a, b, r in pairs]

    (DOCS_DIR / "validation_results.json").write_text(
        json.dumps(results, indent=2, default=float), encoding="utf-8"
    )
    make_figures(res, scored, positive, disc, stab, country_stab, corr)
    return results


def make_figures(
    res: int,
    scored: pd.DataFrame,
    positive: np.ndarray,
    disc: dict[str, dict[str, float]],
    stab: np.ndarray,
    country_stab: pd.DataFrame,
    corr: pd.DataFrame,
) -> None:
    """Publication figures for the methodology write-up."""
    cfg = load_scoring()
    idx = pixel_index(scored["h3"], res)

    # Headline score map (excluded cells grey).
    s = scored["s_balanced"].to_numpy(dtype="float64")
    img = hex_image(s, idx)
    land = hex_image(np.ones(len(scored)), idx)
    map_figure(
        img,
        "AI data-centre suitability, balanced weights",
        "suitability score (0–1, higher is better)",
        FIGURES_DIR / "score_balanced.png",
        cmap="viridis",
        vmin=float(np.nanpercentile(s, 2)),
        vmax=float(np.nanpercentile(s, 99.5)),
        grey_img=land,
        note=f"H3 res {res} · grey = excluded by hard constraints (ice, extreme seismic/flood, "
        "hyper-arid, >250 km from settlements)",
    )
    for name in cfg.presets:
        if name == "balanced":
            continue
        v = scored[f"s_{name}"].to_numpy(dtype="float64")
        map_figure(
            hex_image(v, idx),
            f"Suitability: {cfg.presets[name].label}",
            "score (0–1)",
            FIGURES_DIR / f"score_{name}.png",
            vmin=float(np.nanpercentile(v, 2)),
            vmax=float(np.nanpercentile(v, 99.5)),
            grey_img=land,
        )
    map_figure(
        hex_image(np.where(scored["excluded"], np.nan, stab), idx),
        "Rank stability: share of 2,000 random weightings placing a cell in the global top 5 %",
        "share of scenarios",
        FIGURES_DIR / "rank_stability.png",
        cmap="magma",
        vmin=0.0,
        vmax=1.0,
        grey_img=land,
    )

    # Distribution comparison.
    fig, ax = plt.subplots(figsize=(7, 3.6))
    bins = np.linspace(0, 1, 51).tolist()
    from dcsite.score.model import weighted_score

    s_unc = weighted_score(scored[[f"t_{t}" for t in cfg.themes]], cfg.presets["balanced"].weights)
    ax.hist(s_unc[~positive], bins=bins, density=True, color=GREY, label="all other land cells")
    ax.hist(
        s_unc[positive],
        bins=bins,
        density=True,
        histtype="step",
        lw=2,
        color=ACCENT,
        label="cells with ≥1 existing data centre",
    )
    ax.set_xlabel("balanced suitability score (before constraints)")
    ax.set_ylabel("density")
    ax.legend(frameon=False, fontsize=9)
    ax.set_title(
        f"Existing data centres sit in higher-scoring cells (AUC = {disc['balanced']['auc']:.2f})",
        loc="left",
        fontsize=11,
        color=INK,
    )
    _style(ax)
    _save(fig, "validation_distribution.png")

    # ROC curves.
    fig, ax = plt.subplots(figsize=(4.6, 4.4))
    for name, color in (
        ("balanced", ACCENT),
        ("low_latency", "#e07a5f"),
        ("green_energy", "#3d9970"),
    ):
        sv = weighted_score(scored[[f"t_{t}" for t in cfg.themes]], cfg.presets[name].weights)
        fpr, tpr = analysis.roc_points(sv, positive)
        ax.plot(fpr, tpr, color=color, lw=2, label=f"{name} (AUC {disc[name]['auc']:.2f})")
    fpr, tpr = analysis.roc_points(scored["pop_potential"].to_numpy(dtype="float64"), positive)
    ax.plot(
        fpr,
        tpr,
        color=MUTED,
        lw=1.5,
        ls="--",
        label=f"population only (AUC {disc['baseline:pop_potential']['auc']:.2f})",
    )
    ax.plot([0, 1], [0, 1], color=GREY, lw=1)
    ax.set_xlabel("false-positive rate")
    ax.set_ylabel("true-positive rate")
    ax.legend(frameon=False, fontsize=8, loc="lower right")
    _style(ax)
    _save(fig, "validation_roc.png")

    # Theme-level AUC.
    themes = list(cfg.themes)
    aucs = [disc[f"theme:{t}"]["auc"] for t in themes]
    order = np.argsort(aucs)
    fig, ax = plt.subplots(figsize=(6, 3.8))
    labels = [cfg.themes[themes[i]].label for i in order]
    vals = [aucs[i] for i in order]
    ax.barh(
        labels,
        [v - 0.5 for v in vals],
        left=0.5,
        color=[ACCENT if v >= 0.5 else "#e07a5f" for v in vals],
    )
    ax.axvline(0.5, color=MUTED, lw=1)
    ax.set_xlim(min(0.3, min(vals) - 0.05), max(vals) + 0.06)
    for y, v in enumerate(vals):
        ax.text(
            v + (0.005 if v >= 0.5 else -0.005),
            y,
            f"{v:.2f}",
            va="center",
            ha="left" if v >= 0.5 else "right",
            fontsize=8,
            color=INK,
        )
    ax.set_xlabel("AUC of theme score for existing data-centre cells (0.5 = no signal)")
    _style(ax)
    _save(fig, "validation_theme_auc.png")

    # Country rank stability.
    top = country_stab.head(20).iloc[::-1]
    fig, ax = plt.subplots(figsize=(6, 5))
    ax.barh(top["country"], top["share_top"] * 100, color=ACCENT)
    ax.set_xlabel("% of random weightings with the country in the top 10")
    ax.set_xlim(0, 100)
    _style(ax)
    _save(fig, "country_rank_stability.png")

    # Correlation heatmap.
    fig, ax = plt.subplots(figsize=(7.2, 6.2))
    im = ax.imshow(corr.to_numpy(), cmap="RdBu_r", vmin=-1, vmax=1)
    ax.set_xticks(range(len(corr)), corr.columns, rotation=60, ha="right", fontsize=8)
    ax.set_yticks(range(len(corr)), corr.index, fontsize=8)
    for i in range(len(corr)):
        for j in range(len(corr)):
            v = corr.to_numpy()[i, j]
            if i != j and abs(v) >= 0.5:
                ax.text(
                    j,
                    i,
                    f"{v:.2f}",
                    ha="center",
                    va="center",
                    fontsize=6,
                    color="white" if abs(v) > 0.75 else INK,
                )
    fig.colorbar(im, ax=ax, fraction=0.04, label="Spearman ρ")
    ax.set_title("Indicator rank correlations (|ρ| ≥ 0.5 labelled)", loc="left", fontsize=11)
    _save(fig, "indicator_correlation.png")
