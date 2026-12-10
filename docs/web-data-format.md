# Web data format

`make export` (`dcsite export`) writes three static files to `web/public/data/`. The web app
loads them at startup and needs no server-side code. Total size is **≈ 8.9 MB**; the export
fails if it goes over the 15 MB budget.

| File | Size | Content |
|---|---|---|
| `cells.parquet` | ≈ 7.2 MB | one row per land H3 cell (81,723 cells at resolution 4) |
| `meta.json` | ≈ 0.1 MB | layers, themes, presets, constraints, lookup tables, attribution |
| `basemap.geojson` | ≈ 1.6 MB | Natural Earth admin-0 countries, simplified (0.04°), 3-decimal coordinates |

## `cells.parquet`

Snappy-compressed Parquet with **one row group**, so the whole file is read in one pass
(the app uses [hyparquet](https://github.com/hyparam/hyparquet)).

| Column | Type | Meaning |
|---|---|---|
| `h3` | string | H3 cell index (resolution given in `meta.resolution`) |
| `c` | uint16 | index into `meta.countries` / `meta.country_iso3` |
| `r` | uint16 | index into `meta.regions` (Natural Earth admin-1 name) |
| `p` | uint16 | index into `meta.places`: nearest populated place with ≥ 50 k inhabitants |
| `n_<layer>` | uint8 | normalised indicator score × 255, where **255 is the most favourable**. This is the mid-rank percentile from the Python model, with its direction already applied. Missing values are stored as 128 (neutral). |
| `v_<layer>` | float32 | raw indicator value in the units given in `meta.layers[].units`, used for the detail panel and the constraint thresholds |
| `v_ice_fraction` | float32 | glaciated share of the cell (0–1), used by the ice constraint |
| `stab` | uint8 | rank stability × 255: the share of 2,000 Dirichlet(1) random weightings that put the cell in the global top 5 % |

There is one `n_` and one `v_` column for each `meta.layers[].id`.

## `meta.json`

```jsonc
{
  "version": "1.0.0",            // package version that produced the export
  "resolution": 4,               // H3 resolution
  "n_cells": 81723,
  "layers": [{ "id", "name", "theme", "units", "direction", "description", "sources": [..] }],
  "themes": [{ "id", "label", "indicators": ["t_mean", "cdd"] }],
  "presets": [{ "id", "label", "weights": { "<theme>": 1.0 } }],
  "constraints": [{ "id", "label", "indicator", "op": ">" | "<" | ">=" | "<=", "value", "default" }],
  "countries": [..], "country_iso3": [..], "regions": [..], "places": [..],
  "ranking": { "min_cells_region": 3, "top_n": 20 },
  "attribution": [..]
}
```

## Recomputing the score in the browser

Scoring works exactly as in `pipeline/src/dcsite/score/model.py`, apart from 8-bit
quantisation (scores agree with the Python model to about ±0.002):

1. theme score = mean of `n_<layer> / 255` over the theme's indicators;
2. cell score = Σ wₜ · themeₜ / Σ wₜ over the themes with positive weight;
3. a cell is excluded (score = NaN) if any active constraint `v_<indicator> <op> value` holds;
4. regional rankings use the mean of the top decile of cell scores in each group, and only
   groups with at least `min_cells_region` cells.

`web/data-check.html` (built to `dist/data-check.html`) is a minimal loader page. It
reads both files, checks the row count and lookup indices, scores the balanced preset and
reports the top cell and the timings.
