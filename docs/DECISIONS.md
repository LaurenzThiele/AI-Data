# Decision log

| Date | Decision | Alternatives | Reason |
|---|---|---|---|
| 2026-12-10 | Work within the session's network allowlist (PyPI, npm, raw.githubusercontent.com); substitute blocked sources. | Ask for host allowlisting | User instruction: treat blocked hosts as gated sources and continue. |
| 2026-12-10 | Develop on session branch `ccr-ef0c8f70-0nybg1` instead of `build/v1`. | build/v1 | Cloud session only permits pushing to its assigned branch. |
| 2026-12-10 | Temperature: ERA-Interim 2005 monthly T2M (0.7°, via NCAR geocat-datafiles) downscaled to 5′ with a 6.5 K/km lapse rate on ETOPO5. | ERA5-Land (CDS login), WorldClim 2.1 (host blocked) | Only reachable global temperature reanalysis; lapse-rate downscaling is standard practice. One year (2005) rather than a 30-yr normal: interannual noise of about ±0.5 °C is small next to the global range. |
| 2026-12-10 | Humidity / wet-bulb indicator dropped. | NCEP June-only RH climatology | The only reachable humidity field covered a single month at 2.8°, too weak to support an indicator. |
| 2026-12-10 | Solar: clear-sky GHI (pvlib Ineichen–Perez, bundled Linke turbidity climatology, ETOPO5 altitude) × precipitation-based cloud transmittance heuristic. | Global Solar Atlas PVOUT (blocked) | No reachable irradiance product. The heuristic is documented and flagged; the Global Solar Atlas is listed as an upgrade. |
| 2026-12-10 | Wind: ERA-Interim 850 hPa monthly-mean wind speed (Jan + Jul). | Global Wind Atlas (blocked) | Only reachable wind field. Captures the large-scale regimes (trade winds, westerlies), not local terrain. |
| 2026-12-10 | Grid carbon: OWID energy dataset (`carbon_intensity_elec`, from Ember) via GitHub. | Ember direct (blocked) | Same underlying Ember data, CC BY 4.0. |
| 2026-12-10 | Political stability: WGI estimate (`e_wbgi_pve`) taken from the V-Dem dataset on GitHub. | World Bank API (blocked) | Same WGI estimate, redistributed by V-Dem. |
| 2026-12-10 | Seismic: rate of USGS M≥5.5 (1965–2016) events whose Joyner–Boore (1981) PGA exceeds 0.05 g. | GEM GSHM (blocked, non-commercial) | An empirical catalogue-based shaking frequency stands in for a PSHA map; no depth column, so deep events are over-counted. |
| 2026-12-10 | Flood: heuristic susceptibility index (river proximity × height above river × wetness, plus low-lying coast). | JRC flood hazard maps (blocked) | Transparent proxy; flagged in limitations. |
| 2026-12-10 | Water: UNEP aridity index (GPCP precipitation / Thornthwaite PET). | WRI Aqueduct 4.0 (blocked) | Physical water availability; ignores human withdrawals. |
| 2026-12-10 | Tropical cyclone indicator dropped. | IBTrACS (blocked) | No reachable track archive. Documented gap. |
| 2026-12-10 | Grid access: distance to nearest Natural Earth populated place (proxy). | gridfinder (Zenodo blocked), OSM power (blocked) | No reachable transmission data. |
| 2026-12-10 | Connectivity: Cloudflare edge locations (npm) as interconnection hubs; distance to coast as cable-landing proxy. | PeeringDB, TeleGeography (blocked) | Reachable, MIT-licensed proxies. |
| 2026-12-10 | Population / workforce: Natural Earth populated places (distance to ≥1 M city, gravity-weighted population potential). | GHSL, MAP travel time (blocked) | Reachable, public-domain proxy. |
| 2026-12-10 | Protected-area exclusion dropped. | WDPA (licence-gated), OSM (blocked) | No reachable global dataset; documented limitation. Glaciated areas (Natural Earth) are excluded instead. |
| 2026-12-10 | Validation set: ATLAS Global Data Center Map (~6,100 geocoded facilities). | OSM `telecom=data_center`, PeeringDB (blocked) | Open, attribution licence; coordinate QA applied. |
| 2026-12-10 | Admin-1 regions from Natural Earth instead of geoBoundaries. | geoBoundaries (blocked) | Public domain, global coverage. |
| 2026-12-10 | Grid: res-4 cells intersecting NE 10m land with ≥0.5 % land cover, south of 60°S dropped (81,723 cells). | Centroid-in-land rule | Keeps coastal cells (needed for coast/cable attributes) while dropping numerical slivers. |
| 2026-12-10 | Land polygons are cut into 5° tiles before spatial predicates. | Direct sjoin on continent polygons | Cuts the grid build from more than 10 min to about 30 s; the result is the same. |
| 2026-12-10 | Web export stores normalised scores as uint8 and raw values as float32 in a single-row-group Parquet file; the browser recomputes the scores. | Pre-computed score per preset | Free re-weighting while keeping the payload at 8.9 MB. Quantisation error is ≤ 0.002. |
| 2026-12-10 | Basemap: bundled, simplified Natural Earth countries GeoJSON rendered by MapLibre. | Vector tile basemap (MapTiler/Carto) | Needs no API key or third-party tile host and works offline from `dist/`. |
| 2026-12-10 | maplibre-gl pinned to v5. | v6 | deck.gl 9.4 interleaved rendering reads `map.transform`, which v6 removed; v6 also needs a separately hosted worker. |
| 2026-12-10 | The Pages workflow rebuilds the full pipeline in CI (raw downloads cached by checksum file) instead of committing derived data. | Commit `web/public/data` | Keeps derived data out of git and proves the data is reproducible; costs CI time (~10–20 min on a cold cache). |
