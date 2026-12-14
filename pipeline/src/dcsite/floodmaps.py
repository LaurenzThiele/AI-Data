"""JRC / Copernicus EMS global river flood hazard maps → flooded share on the 5′ grid.

The GloFAS flood hazard maps (v2.1, 3″ ≈ 90 m) are published as 271 tiles of 10° per return
period. For the 100-year return period we read the categorised depth tiles
(``*_RP100_depth_reclass.tif``: 1 = <1 m … 4 = >10 m, permanent water excluded), turn them
into a flooded / not-flooded mask, and area-average that mask onto the global 5′ grid. The
output is the share (0–1) of each 5′ pixel inundated in a 1-in-100-year river flood.

Each tile is downloaded, reduced and deleted, so disk use stays small; the per-tile 5′
results are checkpointed and an interrupted build resumes.
"""

from __future__ import annotations

import json
import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import rasterio
import requests
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject

from dcsite.types import Array

log = logging.getLogger(__name__)

BASE_URL = "https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/CEMS-GLOFAS/flood_hazard"
RETURN_PERIOD = 100
STEP = 1.0 / 12.0  # 5 arc-minutes, the pipeline's FINE grid
NY, NX = 2160, 4320


def tile_names(extents: dict[str, object]) -> list[str]:
    """``ID<n>_<name>`` stems from the published ``tile_extents.geojson``."""
    features = extents["features"]
    assert isinstance(features, list)
    return [f"ID{f['properties']['id']}_{f['properties']['name']}" for f in features]


def flooded_mask(classes: Array, nodata: float | None) -> Array:
    """1.0 where a depth class 1–4 is present, else 0.0 (no flood, permanent water, nodata)."""
    valid = (classes >= 1) & (classes <= 4)
    if nodata is not None and not np.isnan(nodata):
        valid &= classes != nodata
    return valid.astype("float32")


def _download(url: str, dest: Path) -> None:
    part = dest.with_suffix(dest.suffix + ".part")
    with requests.get(url, stream=True, timeout=600) as resp:
        resp.raise_for_status()
        with part.open("wb") as fh:
            for block in resp.iter_content(1 << 20):
                fh.write(block)
    part.replace(dest)


def _reduce_tile(stem: str, work: Path) -> Path:
    """Download one tile and store its flooded share on the global 5′ grid (sparse window)."""
    out = work / f"{stem}.npz"
    if out.exists():
        return out
    name = f"{stem}_RP{RETURN_PERIOD}_depth_reclass.tif"
    tif = work / name
    if not tif.exists():
        _download(f"{BASE_URL}/RP{RETURN_PERIOD}/{name}", tif)
    with rasterio.open(tif) as src:
        mask = flooded_mask(src.read(1), src.nodata)
        left, bottom, right, top = src.bounds
        src_transform, src_crs = src.transform, src.crs
    # 5′ window covering the tile (pixel-aligned to the global grid, one pixel of margin)
    col0 = max(int(np.floor((left + 180.0) / STEP)) - 1, 0)
    col1 = min(int(np.ceil((right + 180.0) / STEP)) + 1, NX)
    row0 = max(int(np.floor((90.0 - top) / STEP)) - 1, 0)
    row1 = min(int(np.ceil((90.0 - bottom) / STEP)) + 1, NY)
    dst = np.full((row1 - row0, col1 - col0), np.nan, dtype="float32")
    reproject(
        mask,
        dst,
        src_transform=src_transform,
        src_crs=src_crs,
        dst_transform=from_origin(-180.0 + col0 * STEP, 90.0 - row0 * STEP, STEP, STEP),
        dst_crs="EPSG:4326",
        resampling=Resampling.average,
        src_nodata=None,
        dst_nodata=np.nan,
    )
    np.savez_compressed(out, row0=row0, col0=col0, share=dst)
    tif.unlink()
    return out


def build_flood_share(out: Path, workers: int = 8) -> Path:
    """Build the global 5′ GeoTIFF of 100-year river flood share (north-up, EPSG:4326)."""
    work = out.parent / "jrc_work"
    work.mkdir(parents=True, exist_ok=True)
    extents_path = work / "tile_extents.geojson"
    if not extents_path.exists():
        _download(f"{BASE_URL}/tile_extents.geojson", extents_path)
    stems = tile_names(json.loads(extents_path.read_text(encoding="utf-8")))
    log.info("JRC flood: %d tiles (RP%d)", len(stems), RETURN_PERIOD)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        parts = list(pool.map(lambda s: _reduce_tile(s, work), stems))
    share = np.zeros((NY, NX), dtype="float32")  # outside tiles: no mapped river flooding
    for part in parts:
        with np.load(part) as d:
            r0, c0, win = int(d["row0"]), int(d["col0"]), d["share"]
        view = share[r0 : r0 + win.shape[0], c0 : c0 + win.shape[1]]
        np.fmax(view, np.nan_to_num(win, nan=0.0), out=view)
    profile = {
        "driver": "GTiff",
        "height": NY,
        "width": NX,
        "count": 1,
        "dtype": "float32",
        "crs": "EPSG:4326",
        "transform": from_origin(-180.0, 90.0, STEP, STEP),
        "compress": "deflate",
        "predictor": 3,
        "tiled": True,
    }
    part_path = out.with_suffix(".tif.part")
    with rasterio.open(part_path, "w", **profile) as dst:
        dst.write(share, 1)
    part_path.replace(out)
    flooded = 100 * float((share > 0).mean())
    log.info("JRC flood: wrote %s (%.1f %% of pixels with any flooding)", out, flooded)
    return out
