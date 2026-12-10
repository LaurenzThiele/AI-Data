"""Canonical project paths (all derived from the repository root)."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CONFIG_DIR = ROOT / "config"
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
INTERIM_DIR = DATA_DIR / "interim"
PROCESSED_DIR = DATA_DIR / "processed"
DOCS_DIR = ROOT / "docs"
FIGURES_DIR = DOCS_DIR / "figures"
WEB_DATA_DIR = ROOT / "web" / "public" / "data"


def ensure_dirs() -> None:
    """Create every output directory used by the pipeline."""
    for d in (RAW_DIR, INTERIM_DIR, PROCESSED_DIR, FIGURES_DIR, WEB_DATA_DIR):
        d.mkdir(parents=True, exist_ok=True)


def grid_path(res: int) -> Path:
    """Path of the land H3 grid GeoParquet for a resolution."""
    return PROCESSED_DIR / f"h3_r{res}_grid.parquet"


def indicators_path(res: int) -> Path:
    """Path of the raw indicator table for a resolution."""
    return PROCESSED_DIR / f"h3_r{res}_indicators.parquet"


def scores_path(res: int) -> Path:
    """Path of the scored table for a resolution."""
    return PROCESSED_DIR / f"h3_r{res}_scores.parquet"
