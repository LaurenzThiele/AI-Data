# PROGRESS

## Operating rules (read first on every (re)start)
- **Usage guard (user request, 2026-12-10):** before every major step, read the session's
  `rate_limit_event` (`list_events`, kinds=["rate_limit_event"], limit=100) →
  `unifiedWindows.five_hour.utilization`. If ≥ 0.80: commit + push, update this file with the
  exact next step, schedule a resume message (send_later) ~2 min after `resetsAt`, and stop
  the turn. The resume message continues automatically from this file (user-confirmed).
- Work autonomously phase by phase (0 → 8); record decisions in `docs/DECISIONS.md`.
- Push only to branch `ccr-ef0c8f70-0nybg1`.

## Phase status
| Phase | Status |
|---|---|
| 0 Scaffolding | ✅ done (lint + 27 tests pass) |
| 1 Grid + vertical slice | ✅ done |
| 2 All indicators | ✅ 14 indicators, 100 % coverage, QA figures |
| 3 Scoring | ✅ 5 presets, constraints, rankings, tests |
| 4 Validation + sensitivity | ✅ AUC 0.90, MC 2000, notebook, methodology |
| 5 Web export | ✅ 8.9 MB, format doc, data-check page, tests |
| 6 Web app | ✅ map, presets, sliders, constraints, rankings, detail, mobile; CI + Pages workflow |
| 7 Polish | ✅ README case study, screenshots + GIF, badges, 54 tests (48 % cov) |
| 8 Final audit | ✅ clean clone: `uv sync --frozen && make all` exit 0 (~9 min); all committed docs/figures regenerate byte-identical |

## Phase 1 acceptance criteria
- `make layers` → `data/processed/h3_r4_indicators.parquet` with indicators (≥3: temperature, solar, seismic)
- tests cover grid + aggregation; QA figure per layer in `docs/figures/`; summary stats table

## Next step
v1.1 (in progress): six data upgrades and the Epoch AI-site overlay are coded and pushed. Waiting on the ERA5 CDS download (background build_climatology, sequential 5-year blocks; do not touch the user's own CDS jobs). After it finishes: rebuild rasters (t_mean, cdd, wetbulb, wind_10m, aridity), then layers → score → validate → export → docs; then fill in the numbers in README findings and methodology (AUCs incl. the new ai_sites block, constraint shares, MC), refresh screenshots, and merge into main to deploy.

Done: PR into main opened. Tag v1.0.0 exists locally only: the session proxy refuses tag pushes (403), so tag the merge commit on main. Also enable GitHub Pages (Source: GitHub Actions) after merge.

## Open issues
- Network allowlist is restrictive (only package registries, raw.githubusercontent.com).
  Blocked hosts observed: naciscdn.org, geodata.ucdavis.edu, globalsolaratlas.info,
  globalwindatlas.info, ember-energy.org, zenodo.org, peeringdb.com, api.worldbank.org,
  ncei.noaa.gov, malariaatlas.org, overpass-api.de, jeodpp.jrc.ec.europa.eu, geoboundaries.org,
  submarinecablemap.com, files.wri.org, ghsl.jrc.ec.europa.eu, hazard.openquake.org,
  figshare.com, download.geofabrik.de, huggingface.co, cloud.r-project.org, github.com (web).
