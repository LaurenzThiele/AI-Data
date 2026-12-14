"""Export compact web assets: one Parquet table of cells plus a JSON metadata file.

Format (documented in ``docs/web-data-format.md``):

* ``cells.parquet`` (snappy): one row per land cell
    - ``h3`` (string), ``c`` country index, ``r`` region index, ``p`` place index (uint16)
    - ``n_<id>``: normalised indicator score × 255 (uint8; 255 = most favourable)
    - ``v_<id>``: raw indicator value (float32) for detail panels and constraint toggles
    - ``stab``: Monte Carlo top-5 % share × 255 (uint8)
* ``meta.json``: layers, themes, presets, constraints, lookup tables, attribution.

Scoring is recomputed in the browser from ``n_*`` (theme means → weighted sum), so weight
sliders are instant and identical to the Python model up to 8-bit quantisation.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import h3
import numpy as np
import pandas as pd
import yaml

from dcsite import __version__
from dcsite.config import load_registry, load_scoring
from dcsite.paths import CONFIG_DIR, WEB_DATA_DIR, scores_path

log = logging.getLogger(__name__)

ATTRIBUTION = [
    "Natural Earth (public domain)",
    "Contains modified Copernicus Climate Change Service information (ERA5, 1991–2020), CC BY 4.0",
    "Global Solar Atlas 2.0 (World Bank Group, ESMAP, Solargis), CC BY 4.0",
    "Flood hazard maps © European Union, JRC / Copernicus EMS, CC BY 4.0",
    "Aqueduct 4.0 (World Resources Institute), CC BY 4.0",
    "IBTrACS v04r01 (NOAA NCEI)",
    "gridfinder (Arderne et al. 2020), CC BY 4.0",
    "ETOPO5 (NOAA NGDC)",
    "GPCP v2.2 (NASA GSFC)",
    "USGS earthquake catalogue",
    "Ember via Our World in Data (CC BY 4.0)",
    "World Bank WGI via V-Dem (CC BY / CC BY-SA)",
    "Cloudflare edge locations (tobilg, MIT)",
    "Data centers (c) Ringmast4r - Global-Data-Center-Map",
    "Linke turbidity (Remund et al.) via pvlib",
    "AI compute sites: Epoch AI, Data on GPU Clusters (CC BY)",
]


def country_index_for_points(
    lat: np.ndarray, lon: np.ndarray, cell_country: dict[str, int], res: int
) -> np.ndarray:
    """Country index of each point via its H3 cell; a ring-1 neighbour if the cell is not land.

    Returns -1 where neither the cell nor any neighbour is in the grid (e.g. far offshore).
    """
    out = np.full(len(lat), -1, dtype="int32")
    for k, (la, lo) in enumerate(zip(lat, lon, strict=True)):
        if not (np.isfinite(la) and np.isfinite(lo)):
            continue
        cell = h3.latlng_to_cell(float(la), float(lo), res)
        if cell in cell_country:
            out[k] = cell_country[cell]
            continue
        for nb in h3.grid_disk(cell, 1):
            if nb in cell_country:
                out[k] = cell_country[nb]
                break
    return out


def _codes(series: pd.Series) -> tuple[np.ndarray, list[str]]:
    cats = pd.Categorical(series.astype(str))
    return cats.codes.astype("uint16"), [str(c) for c in cats.categories]


def build_web_tables(scored: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, object]]:
    """Build the compact cell table and metadata dictionary from the scored table."""
    reg = load_registry()
    cfg = load_scoring()
    layers = [layer for layer in reg.layers if layer.id in scored]
    out = pd.DataFrame({"h3": scored["h3"].astype(str)})
    out["c"], countries = _codes(scored["country"])
    out["r"], regions = _codes(scored["region"])
    out["p"], places = _codes(scored["place"])
    for layer in layers:
        n = scored[f"n_{layer.id}"].to_numpy(dtype="float64")
        out[f"n_{layer.id}"] = np.clip(np.rint(np.nan_to_num(n, nan=0.5) * 255), 0, 255).astype(
            "uint8"
        )
        out[f"v_{layer.id}"] = scored[layer.id].astype("float32")
    out["v_ice_fraction"] = scored["ice_fraction"].astype("float32")
    stab = (
        scored["stab_top5"].to_numpy(dtype="float64")
        if "stab_top5" in scored
        else np.zeros(len(scored))
    )
    out["stab"] = np.clip(np.rint(stab * 255), 0, 255).astype("uint8")
    iso_by_country = scored.drop_duplicates("country").set_index("country")["iso3"]

    meta: dict[str, object] = {
        "version": __version__,
        "resolution": int(h3.get_resolution(str(scored["h3"].iloc[0]))),
        "n_cells": len(out),
        "layers": [
            {
                "id": layer.id,
                "name": layer.name,
                "theme": layer.theme,
                "units": layer.units,
                "direction": layer.direction,
                "description": " ".join(layer.description.split()),
                "sources": [reg.sources[s].name for s in layer.sources],
            }
            for layer in layers
        ],
        "themes": [
            {"id": tid, "label": t.label, "indicators": t.indicators}
            for tid, t in cfg.themes.items()
        ],
        "presets": [
            {"id": pid, "label": p.label, "weights": p.weights} for pid, p in cfg.presets.items()
        ],
        "constraints": [
            {
                "id": c.id,
                "label": c.label,
                "indicator": c.indicator,
                "op": c.op,
                "value": c.value,
                "default": c.default,
            }
            for c in cfg.constraints
        ],
        "countries": countries,
        "country_iso3": [str(iso_by_country.get(c, "")) for c in countries],
        "regions": regions,
        "places": places,
        "ranking": {"min_cells_region": cfg.ranking.min_cells_region, "top_n": 20},
        "attribution": ATTRIBUTION,
    }
    return out, meta


def write_basemap(out_dir: Path, tolerance_deg: float = 0.04) -> Path:
    """Simplified Natural Earth countries as GeoJSON: a self-contained, key-free basemap."""
    import geopandas as gpd

    from dcsite.download import source_path

    gdf = gpd.read_file(source_path("ne_countries"), columns=["NAME"])
    gdf["geometry"] = gdf.geometry.make_valid().simplify(tolerance_deg, preserve_topology=True)
    gdf = gdf[~gdf.geometry.is_empty]
    path = out_dir / "basemap.geojson"
    gdf.to_file(path, driver="GeoJSON", COORDINATE_PRECISION=3)
    return path


def write_ai_sites(out_dir: Path, cell_country: dict[str, int] | None = None, res: int = 4) -> Path:
    """Epoch AI GPU-cluster sites with site-level coordinates, as compact JSON for the overlay.

    Country-centroid placements are left out: a dot in the middle of a country would read as
    a real location.
    """
    from dcsite.layers.sources import read_epoch_clusters

    sites = read_epoch_clusters()
    sites = sites[sites["precise"]].sort_values("power_mw", ascending=False, na_position="last")

    def num(v: object, digits: int) -> float | None:
        return None if pd.isna(v) else round(float(str(v)), digits)

    country = (
        country_index_for_points(
            sites["lat"].to_numpy(dtype="float64"),
            sites["lon"].to_numpy(dtype="float64"),
            cell_country,
            res,
        )
        if cell_country is not None
        else np.full(len(sites), -1)
    )

    fields = ["name", "owner", "country", "power_mw", "h100e", "since", "certainty", "lon", "lat"]
    rows = [
        [
            str(r["name"]),
            str(r["owner"]),
            str(r["country"]),
            num(r["power_mw"], 1),
            num(r["h100e"], 0),
            str(r["first_operational"])[:7],
            str(r["certainty"]),
            num(r["lon"], 4),
            num(r["lat"], 4),
            int(str(r["n_entries"])),
            int(c),
        ]
        for r, c in zip(sites.to_dict(orient="records"), country, strict=True)
    ]
    payload: dict[str, object] = {
        "source": "Epoch AI, Data on GPU Clusters (CC BY)",
        "fields": [*fields, "n", "c"],
        "sites": rows,
    }
    path = out_dir / "ai_sites.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
    log.info("ai_sites.json: %d sites", len(rows))
    return path


NOTE_KEYS = ("text", "source", "url", "date")


def load_country_notes(path: Path = CONFIG_DIR / "country_notes.yaml") -> dict[str, object]:
    """Curated, sourced country notes (``config/country_notes.yaml``); empty if absent.

    Every note needs ``text``, ``source``, an ``https`` ``url`` and a ``date``; the export
    fails on a malformed note rather than publishing an unsourced claim.
    """
    if not path.exists():
        return {"accessed": None, "countries": {}}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    countries = data.get("countries") or {}
    for iso, entry in countries.items():
        for note in entry.get("notes", []):
            missing = [k for k in NOTE_KEYS if not str(note.get(k, "")).strip()]
            if missing:
                raise ValueError(f"country_notes {iso}: note missing {missing}: {note}")
            if not str(note["url"]).startswith("https://"):
                raise ValueError(f"country_notes {iso}: url must be https: {note['url']}")
            if "·" in str(note["text"]):
                raise ValueError(f"country_notes {iso}: interpunct in note text")
    return {"accessed": data.get("accessed"), "countries": countries}


def write_country_notes(out_dir: Path, iso3: list[str]) -> Path:
    """Write the notes for countries present in the grid to ``country_notes.json``."""
    notes = load_country_notes()
    present = set(iso3)
    countries = notes["countries"]
    assert isinstance(countries, dict)
    unknown = sorted(set(countries) - present)
    if unknown:
        log.warning("country_notes: ISO3 codes not in the grid, skipped: %s", unknown)
    kept = {k: v for k, v in countries.items() if k in present}
    payload = {"accessed": notes["accessed"], "countries": kept}
    path = out_dir / "country_notes.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
    log.info("country_notes.json: %d countries", len(kept))
    return path


def count_data_centres(scored: pd.DataFrame, countries: list[str], res: int) -> list[int]:
    """Cleaned ATLAS facilities per country (index-aligned with ``meta.countries``)."""
    from dcsite.validate.run import load_validation_points

    pts = load_validation_points(res)
    lookup = {name: k for k, name in enumerate(countries)}
    cell_country = {
        h: lookup[c]
        for h, c in zip(scored["h3"].astype(str), scored["country"].astype(str), strict=True)
    }
    idx = country_index_for_points(
        pts["lat"].to_numpy(dtype="float64"),
        pts["lon"].to_numpy(dtype="float64"),
        cell_country,
        res,
    )
    counts = np.bincount(idx[idx >= 0], minlength=len(countries))
    return [int(v) for v in counts]


def export_web(res: int = 4, out_dir: Path = WEB_DATA_DIR) -> dict[str, int]:
    """Write ``cells.parquet`` and ``meta.json``; returns file sizes in bytes."""
    scored = pd.read_parquet(scores_path(res))
    table, meta = build_web_tables(scored)
    out_dir.mkdir(parents=True, exist_ok=True)
    table.to_parquet(
        out_dir / "cells.parquet", index=False, compression="snappy", row_group_size=len(table)
    )
    write_basemap(out_dir)
    countries = meta["countries"]
    assert isinstance(countries, list)
    cell_country = dict(zip(table["h3"], table["c"].astype(int), strict=True))
    write_ai_sites(out_dir, cell_country, res)
    meta["country_dc"] = count_data_centres(scored, countries, res)
    iso3 = meta["country_iso3"]
    assert isinstance(iso3, list)
    write_country_notes(out_dir, iso3)
    (out_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, separators=(",", ":")))
    keep = {".parquet", ".json", ".geojson"}
    sizes = {p.name: p.stat().st_size for p in out_dir.iterdir() if p.suffix in keep}
    total = sum(sizes.values())
    log.info("web assets: %s, total %.2f MB", sizes, total / 1e6)
    if total > 15e6:
        raise RuntimeError(f"web payload {total / 1e6:.1f} MB exceeds the 15 MB budget")
    return sizes
