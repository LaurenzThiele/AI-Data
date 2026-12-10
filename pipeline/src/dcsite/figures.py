"""QA quick-look maps and summary statistics for every indicator.

Maps are drawn by rasterising H3 cells onto a fine lon/lat image (each pixel looks up the cell
that contains it), which renders the true hexagon mosaic quickly without drawing ~80k polygons.
"""

from __future__ import annotations

import logging
from pathlib import Path

import h3
import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from dcsite.config import Layer, load_registry
from dcsite.paths import DOCS_DIR, FIGURES_DIR, INTERIM_DIR, indicators_path
from dcsite.types import Array

mpl.use("Agg")
log = logging.getLogger(__name__)

STEP = 0.2  # degrees per pixel of the quick-look image
EXTENT = (-180.0, 180.0, -60.0, 84.0)


def pixel_index(cells: pd.Series, res: int, step: float = STEP) -> Array:
    """Map each image pixel to a row of ``cells`` (−1 where the pixel is not in the grid)."""
    cache = INTERIM_DIR / f"pixel_index_r{res}_{step}.npy"
    lookup = pd.Series(np.arange(len(cells)), index=cells.to_numpy())
    if cache.exists():
        idx = np.load(cache)
        if idx.max() < len(cells):
            return idx
    lon0, lon1, lat0, lat1 = EXTENT
    lons = np.arange(lon0 + step / 2, lon1, step)
    lats = np.arange(lat1 - step / 2, lat0, -step)
    ids = [h3.latlng_to_cell(lat, lon, res) for lat in lats for lon in lons]
    idx = (
        pd.Series(ids).map(lookup).fillna(-1).to_numpy(dtype="int64").reshape(len(lats), len(lons))
    )
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.save(cache, idx)
    return idx


def hex_image(values: Array, idx: Array) -> Array:
    """Image of per-cell ``values`` using a pixel index from :func:`pixel_index`."""
    img = np.full(idx.shape, np.nan)
    inside = idx >= 0
    img[inside] = values[idx[inside]]
    return img


def map_figure(
    img: Array,
    title: str,
    label: str,
    path: Path,
    cmap: str = "viridis",
    vmin: float | None = None,
    vmax: float | None = None,
    note: str = "",
    log_scale: bool = False,
    grey_img: Array | None = None,
) -> Path:
    """Save a world quick-look map of a hexagon image with colour bar and caption."""
    fig, ax = plt.subplots(figsize=(11, 5.0), dpi=110)
    ax.set_facecolor("#e9eef2")
    if grey_img is not None:
        grey = np.where(np.isfinite(grey_img), 1.0, np.nan)
        ax.imshow(
            grey,
            extent=EXTENT,
            cmap=mpl.colors.ListedColormap(["#b8bec6"]),
            interpolation="nearest",
        )
    norm = mpl.colors.LogNorm(vmin=vmin, vmax=vmax) if log_scale else None
    if log_scale and vmin is not None:
        img = np.where(np.isfinite(img), np.maximum(img, vmin), np.nan)  # zeros → floor colour
    im = ax.imshow(
        img,
        extent=EXTENT,
        cmap=cmap,
        vmin=None if log_scale else vmin,
        vmax=None if log_scale else vmax,
        norm=norm,
        interpolation="nearest",
    )
    ax.set_xlim(EXTENT[0], EXTENT[1])
    ax.set_ylim(EXTENT[2], EXTENT[3])
    ax.set_xticks(range(-180, 181, 60))
    ax.set_yticks(range(-60, 81, 30))
    ax.tick_params(labelsize=8, colors="#555")
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.set_title(title, loc="left", fontsize=13, fontweight="bold")
    cb = fig.colorbar(im, ax=ax, orientation="horizontal", fraction=0.05, pad=0.08, aspect=50)
    cb.set_label(label, fontsize=9)
    if note:
        fig.text(0.01, 0.01, note, fontsize=7, color="#666")
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def _layer_style(layer: Layer, values: Array) -> dict[str, object]:
    """Colour map and range: favourable values are always bright (viridis, reversed if needed)."""
    finite = values[np.isfinite(values)]
    lo, hi = np.percentile(finite, [2, 98]) if finite.size else (0.0, 1.0)
    cmap = "viridis" if layer.direction == "higher_is_better" else "viridis_r"
    style: dict[str, object] = {"cmap": cmap, "vmin": float(lo), "vmax": float(hi)}
    skewed = finite.size and finite.min() >= 0 and hi > 20 * max(np.median(finite), 1e-9)
    if skewed:
        style.update(log_scale=True, vmin=max(float(np.percentile(finite[finite > 0], 2)), 1e-3))
    return style


def summary_table(table: pd.DataFrame, layers: list[Layer]) -> pd.DataFrame:
    """Per-indicator distribution summary over land cells."""
    rows = []
    for layer in layers:
        v = table[layer.id].to_numpy(dtype="float64")
        f = v[np.isfinite(v)]
        rows.append(
            {
                "indicator": layer.id,
                "name": layer.name,
                "units": layer.units,
                "direction": "↑" if layer.direction == "higher_is_better" else "↓",
                "min": f.min(),
                "p05": np.percentile(f, 5),
                "median": np.median(f),
                "p95": np.percentile(f, 95),
                "max": f.max(),
                "coverage_%": 100.0 * f.size / v.size,
            }
        )
    return pd.DataFrame(rows)


def indicator_figures(res: int = 4) -> list[Path]:
    """Render one QA map per indicator plus ``docs/indicator_summary.md``."""
    table = pd.read_parquet(indicators_path(res))
    layers = [layer for layer in load_registry().layers if layer.id in table]
    idx = pixel_index(table["h3"], res)
    paths: list[Path] = []
    for layer in layers:
        values = table[layer.id].to_numpy(dtype="float64")
        style = _layer_style(layer, values)
        arrow = "higher is better" if layer.direction == "higher_is_better" else "lower is better"
        path = map_figure(
            hex_image(values, idx),
            title=layer.name,
            label=f"{layer.units}  ({arrow}; bright = favourable)",
            path=FIGURES_DIR / "indicators" / f"{layer.id}.png",
            note=f"H3 res {res} · sources: {', '.join(layer.sources)}",
            **style,  # type: ignore[arg-type]
        )
        paths.append(path)
        log.info("figure %s", path.name)
    summary = summary_table(table, layers)
    md = summary.to_markdown(index=False, floatfmt=".3g")
    (DOCS_DIR / "indicator_summary.md").write_text(
        f"# Indicator summary (H3 res {res}, {len(table):,} land cells)\n\n"
        "Generated by `dcsite figures`. Coverage is the share of cells with a value after "
        "documented gap-filling (see `data/processed/h3_r{res}_qa.json`).\n\n" + md + "\n",
        encoding="utf-8",
    )
    return paths
