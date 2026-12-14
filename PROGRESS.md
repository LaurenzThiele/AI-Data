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
| 5 Web export | ✅ 6.2 MB (1.9 MB before first render), format doc, data-check page, tests |
| 6 Web app | ✅ map, presets, sliders, constraints, rankings, detail, mobile; CI + Pages workflow |
| 7 Polish | ✅ README case study, screenshots + GIF, badges, 54 tests (48 % cov) |
| 9 v1.1 data upgrades | ✅ ERA5, GSA, JRC flood, Aqueduct, IBTrACS, gridfinder, Epoch AI overlay; AUC 0.88 |
| 8 Final audit | ✅ clean clone: `uv sync --frozen && make all` exit 0 (~9 min); all committed docs/figures regenerate byte-identical |

## Phase 1 acceptance criteria
- `make layers` → `data/processed/h3_r4_indicators.parquet` with indicators (≥3: temperature, solar, seismic)
- tests cover grid + aggregation; QA figure per layer in `docs/figures/`; summary stats table

## Next step
v1.1 is live (PR #1, PR #2). PR #3 adds country focus (best area within a country), the
masthead/readout swap and sourced country context: 60 notes for 33 countries in
`config/country_notes.yaml`, each re-checked against search results on 2026-12-14. Two drafts
stay unpublished in `docs/country_notes_unverified.yaml` with reasons (DEU PUE rule, SGP
undated). Next: user reviews and merges PR #3; tag v1.1.0 (user action; tag pushes are refused
by the session proxy). Notes age: re-check them before each release.

## Open issues
- Network allowlist is restrictive (only package registries, raw.githubusercontent.com).
  Blocked hosts observed: naciscdn.org, geodata.ucdavis.edu, globalsolaratlas.info,
  globalwindatlas.info, ember-energy.org, zenodo.org, peeringdb.com, api.worldbank.org,
  ncei.noaa.gov, malariaatlas.org, overpass-api.de, jeodpp.jrc.ec.europa.eu, geoboundaries.org,
  submarinecablemap.com, files.wri.org, ghsl.jrc.ec.europa.eu, hazard.openquake.org,
  figshare.com, download.geofabrik.de, huggingface.co, cloud.r-project.org, github.com (web).
