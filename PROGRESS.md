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
| 1 Grid + vertical slice | 🔄 in progress (grid ✅ 81,723 cells; rasters running) |
| 2 All indicators | ⏳ |
| 3 Scoring | ⏳ |
| 4 Validation + sensitivity | ⏳ |
| 5 Web export | ⏳ |
| 6 Web app | ⏳ |
| 7 Polish | ⏳ |
| 8 Final audit | ⏳ |

## Phase 1 acceptance criteria
- `make layers` → `data/processed/h3_r4_indicators.parquet` with indicators (≥3: temperature, solar, seismic)
- tests cover grid + aggregation; QA figure per layer in `docs/figures/`; summary stats table

## Next step
Run `dcsite layers`, add figures module, check value ranges.

## Open issues
- Network allowlist is restrictive (only package registries, raw.githubusercontent.com).
  Blocked hosts observed: naciscdn.org, geodata.ucdavis.edu, globalsolaratlas.info,
  globalwindatlas.info, ember-energy.org, zenodo.org, peeringdb.com, api.worldbank.org,
  ncei.noaa.gov, malariaatlas.org, overpass-api.de, jeodpp.jrc.ec.europa.eu, geoboundaries.org,
  submarinecablemap.com, files.wri.org, ghsl.jrc.ec.europa.eu, hazard.openquake.org,
  figshare.com, download.geofabrik.de, huggingface.co, cloud.r-project.org, github.com (web).
