# Methodology

> **Question.** Where on Earth is the best place to build the next AI data centre?
>
> **Answer format.** A suitability score from 0 to 1 for each of 81,723 land hexagons (H3 resolution
> 4, ~1,770 km² each). It combines nine themes through transparent hard constraints and adjustable
> weights, and is validated against ~6,000 existing facilities and stress-tested over 2,000 random
> weightings.

## 1. Spatial framework

| Choice | Value | Why |
|---|---|---|
| Grid | Uber H3, resolution 4 (resolution 5 supported via `--res 5`) | Equal-ish area, no edge effects at the poles, hierarchical, native support in deck.gl |
| Land mask | Natural Earth 1:10m land; cells with ≥0.5 % land; south of 60°S dropped | Keeps **coastal cells** (needed for cable-landing and sea-cooling attributes) and drops numerical slivers |
| CRS | WGS84 lon/lat for storage; Mollweide (ESRI:54009) for all area computations | Area shares and overlaps must be computed in an equal-area projection |
| Antimeridian | Crossing cells are unwrapped and split into a MultiPolygon at ±180° | Avoids globe-spanning polygons in zonal statistics and rendering (unit-tested) |
| Poles | Pole-containing cells are closed through the pole | Valid geometry for the few polar cells |
| Admin units | Country = Natural Earth admin-0 covering most of a cell (area-weighted majority), region = admin-1 likewise | Coastal and border cells get one unambiguous label |

Spatial predicates on continent-sized polygons are slow, so land and admin polygons are first cut
into 5° tiles (`tile_polygons`). The union is unchanged, and the grid build drops from more than
10 minutes to about 30 seconds.

## 2. Indicators

Seventeen indicators in nine themes. Every source, licence, resolution and direction lives in
`config/layers.yaml`. The tables in [`data-sources.md`](data-sources.md) are generated from it,
and [`indicator_summary.md`](indicator_summary.md) gives the distributions.

| Theme | Indicator | Direction | How it is built |
|---|---|---|---|
| Cool climate | Mean annual temperature | ↓ | ERA5 1991–2020 monthly T2M (0.25°) → bilinear to 5′ → lapse-rate downscaling (6.5 K/km) from ERA5 model orography to ETOPO5 |
| | Cooling degree days (18 °C) | ↓ | Σ max(0, T_month − 18) × days, from downscaled monthly T |
| | Warmest-month wet-bulb temperature | ↓ | Stull (2011) wet bulb from downscaled T and ERA5 relative humidity (Magnus, from the 2 m dew point); maximum over the 12 climatological months |
| Renewable resource | Solar PV potential (PVOUT) | ↑ | Global Solar Atlas 2.0 long-term yearly PV output (kWh/kWp, 30″), area-averaged to 5′. North of 65 °N (outside the atlas) a pvlib clear-sky × cloud GHI estimate is scaled to PVOUT units by the median PVOUT/GHI ratio at 55–65 °N (1.09) |
| | Wind (10 m speed) | ↑ | ERA5 1991–2020 mean 10 m wind speed (mean of hourly speeds, 0.25°) |
| Grid carbon | Carbon intensity of electricity | ↓ | Ember (via OWID), latest year per country; dependent territories inherit the sovereign state |
| Grid access | Distance to the MV/HV grid | ↓ | Distance to the nearest 5′ pixel crossed by a gridfinder predicted medium/high-voltage line (Arderne et al. 2020) |
| Water availability | Aridity index P/PET | ↑ | GPCP 1979–2010 precipitation / Thornthwaite PET (Willmott extension above 26.5 °C) |
| | Baseline water stress | ↓ | WRI Aqueduct 4.0 withdrawal-to-supply score 0–5 per sub-basin × admin-1 polygon, rasterised to 5′; "arid and low water use" counts as 5 |
| Natural hazards | Seismic shaking frequency | ↓ | Events per 100 yr (USGS M≥5.5, 1965–2016) whose Joyner–Boore (1981) PGA at the site exceeds 0.05 g, Gaussian-smoothed with σ = 50 km (Frankel-style smoothed seismicity) |
| | Flood exposure | ↓ | max(river, coast) per 5′ land pixel: share inundated in a 1-in-100-year river flood (JRC/Copernicus GloFAS hazard maps v2.1, 90 m depth classes, area-averaged), and exp(−d_coast/10 km)·(10 m − z)/10 m for low-lying coast, because the JRC maps cover rivers only |
| | Tropical cyclone frequency | ↓ | Hurricane-strength storms (≥ 64 kt 1-min; WMO 10-min winds ÷ 0.88) passing within 100 km, per 100 years, IBTrACS v04r01 complete seasons 1980–2025; tracks densified to ≤ 25 km and each storm counted once per 0.25° pixel |
| Connectivity | Distance to IXP / PoP | ↓ | Distance to the nearest of 328 Cloudflare edge locations |
| | Distance to coast | ↓ | 0 for coastal cells, otherwise distance to the NE coastline (cable landing / sea cooling proxy) |
| Workforce & market | Distance to ≥1 M city | ↓ | Distance to NE places with POP_MAX ≥ 1,000,000 |
| | Population potential | ↑ | Σ pop · exp(−d/100 km) within 500 km |
| Political stability | WGI political stability | ↑ | World Bank WGI estimate (via V-Dem). Countries missing WGI are imputed by regression on V-Dem rule-of-law and physical-violence indices |

**Aggregation.** Rasters are aggregated to cells with `exactextract` (exact fractional pixel
coverage, NaN-aware means). Cells without any valid pixel, such as tiny islands below the 5′
resolution, are filled with the mean of their nearest H3 neighbours (rings k = 1…5). Any remaining
gaps get the continent median. Every fill is counted per indicator in
`data/processed/h3_r4_qa.json` and reported in `data-sources.md`. **Coverage is 100 % for every
indicator.** At most 2.8 % of cells use neighbour filling (flood), and at most 0.3 % use
continent-median imputation.

## 3. Scoring model

1. **Normalisation.** Each indicator becomes a mid-rank percentile in [0, 1], flipped for
   "lower is better" so that 1 is always favourable. Percentiles are robust to the heavy tails
   of distance and hazard variables. Min–max between the 1st and 99th percentiles is available via
   `normalization: minmax`.
2. **Themes.** Indicators are averaged within their theme. Strongly correlated pairs sit within
   one theme (see §5), so they do not get double weight.
3. **Weights.** score = Σ w_t · theme_t / Σ w_t. Missing themes are renormalised per cell.
4. **Hard constraints** (configurable in `config/scoring.yaml`, toggleable in the app) exclude
   15.4 % of land (12,602 cells; one cell can fail several rules):

   | Constraint | Rule | Cells excluded |
   |---|---|---|
   | Ice | > 50 % glaciated (NE glaciated areas) | 1,375 |
   | Extreme seismic | > 10 events ≥0.05 g per 100 yr (≈ top 1.5 %) | 1,187 |
   | Extreme flood | > 80 % of the cell floods in a 100-year event (≈ top 1.4 %) | 1,179 |
   | Hyper-arid | aridity index < 0.03 | 1,835 |
   | Remote | > 300 km from the predicted MV/HV grid | 9,038 |

5. **Presets** re-weight the themes. The table shows the top countries by the mean score of their
   best 10 % of cells:

   | Preset | Emphasis | Top 5 countries |
   |---|---|---|
   | Balanced | equal | Uruguay, Denmark, Ireland, Switzerland, Finland |
   | Green & cheap energy | renewables ×3, carbon ×3, grid ×2 | Uruguay, New Zealand, Iceland, Denmark, Norway |
   | Low latency | connectivity ×3, workforce ×3, grid ×2 | United Kingdom, Denmark, Ireland, Netherlands, Uruguay |
   | Low risk | hazards ×3, stability ×3, water ×2 | Uruguay, Norway, Denmark, Ireland, Lithuania |
   | Cool climate | cooling ×4 | Switzerland, Iceland, Norway, Denmark, Ireland |

   Full tables: [`rankings.md`](rankings.md) and `data/processed/rankings/*.csv`.

![Balanced suitability](figures/score_balanced.png)

## 4. Validation against existing data centres

**Data.** The ATLAS Global Data Center Map lists 6,131 facilities with coordinates. Coordinate QA
keeps a point only if it falls inside, or within 25 km of, the country its record names. Points
whose latitude or longitude sign was flipped (e.g. "Singapore" at 1.35°S) are repaired when the
flipped location lands in the right country. Result: 5,965 points kept (74 repaired) in 1,157
H3 cells.

**Test.** We compare the *unconstrained* score of those cells with all other land cells, using
ROC AUC, a one-sided Mann–Whitney U test and top-decile enrichment. Unconstrained matters
because 2.6 % of data-centre cells fall in excluded land, for example Tokyo under the seismic
constraint.

| Score | AUC | Top-decile enrichment |
|---|---|---|
| Balanced | **0.88** | 5.9× |
| Low latency | 0.92 | 7.2× |
| Green energy | 0.81 | 3.9× |
| Low risk | 0.78 | 3.4× |
| Cool climate | 0.70 | 2.4× |
| *Baseline: population potential only* | 0.88 | 5.7× |

![Distribution](figures/analysis/validation_distribution.png)
![Theme AUC](figures/analysis/validation_theme_auc.png)

**Interpretation, stated honestly.** The index ranks today's data-centre locations highly
(AUC 0.88), but a demand-only baseline does just as well (0.88). The themes that discriminate are
workforce/market (0.88), connectivity (0.84) and grid access (0.81), which all measure proximity
to existing metropolitan areas. Cooling (0.52), water (0.53) and renewables (0.45) carry
essentially no signal, and natural hazards are *anti*-correlated (0.41): existing facilities
cluster in coastal, river-side and seismically active metros (Tokyo, the Bay Area, Singapore).
This does **not** say the index is wrong. Existing sites reflect yesterday's priorities (latency
to users, fibre, real estate), while power-hungry AI training campuses are less latency-bound and
more energy-, cooling- and risk-bound. The validation shows the index captures the established
logic, and the theme analysis shows where a forward-looking siting strategy departs from it.

**Why v1.1 scores lower than v1.0 (0.90).** The v1.1 grid layer (gridfinder distance to the
predicted medium-voltage network) and water layer (Aqueduct 4.0 baseline water stress) replace
proxies that were partly population in disguise. Their themes discriminate less (grid
0.89 → 0.81, water 0.67 → 0.53), which pulls the composite down. We did not re-tune weights to
recover the old figure: the weights encode siting priorities, not a fit to today's map.

**Second test: frontier AI compute sites.** Epoch AI's *Data on GPU Clusters* (CC BY) lists AI
supercomputers with coordinates. We keep the 116 entries whose location is more precise than a
country centroid (108 H3 cells; 8 % of them fall in constrained land). Against these the
balanced score reaches AUC 0.88 and the low-latency preset 0.94, but population potential alone
reaches 0.91, and cool climate only 0.69. Today's AI campuses have so far been built where
existing data-centre markets are, not where power and cooling are best. This is a small, recent
and US-heavy sample (42 of 116 sites), so treat it as a sanity check, not a second calibration target.

## 5. Sensitivity and robustness

**Monte Carlo weights.** We draw 2,000 weight vectors from a symmetric Dirichlet(α = 1), uniform
over the 9-simplex, and record each cell's share of scenarios in the global top 5 %:

- 36,117 cells are top-5 % in at least one scenario. 2,167 are in it in the majority of scenarios.
  3 cells are in it in ≥ 99 % of scenarios: Helsinki and Turku (Uusimaa, Finland) and the
  Isle of Man.
- Country level (top-10 by best-decile mean, 500 scenarios): Denmark 96 %, Uruguay 78 %,
  Ireland 76 %, New Zealand 65 %, United Kingdom 64 %, Finland 60 %, Switzerland 60 %,
  Norway 58 %, Sweden 57 %, Iceland 48 %.

![Rank stability](figures/rank_stability.png)
![Country stability](figures/analysis/country_rank_stability.png)

**Correlation check.** Spearman |ρ| ≥ 0.7 pairs: temperature ↔ CDD (0.97), city distance ↔
population potential (−0.91), CDD ↔ wet-bulb (0.89), temperature ↔ wet-bulb (0.88), IXP distance ↔
population potential (−0.78), IXP distance ↔ city distance (0.77), and grid distance ↔ population
potential (−0.75). The temperature pairs are within the cooling theme and are averaged before
weighting. The cross-theme proximity overlap means connectivity, workforce and grid access partly
reward the same thing. Users who want to avoid this can zero one of those themes in the app.

![Correlation](figures/analysis/indicator_correlation.png)

## 6. Limitations (documented, not hidden)

- **Restricted data access.** The build environment could reach only package registries and
  GitHub-hosted files. Several indicators therefore use the best reachable proxy instead of the
  reference dataset (Global Wind Atlas, GEM, PeeringDB, TeleGeography, GHSL, WDPA). Version 1.1
  replaced the climate, solar, flood, water-stress, cyclone and grid proxies with ERA5, the
  Global Solar Atlas, JRC flood maps, Aqueduct, IBTrACS and gridfinder. See `DECISIONS.md` and the README's *Optional upgrades*.
- **Solar** north of 65 °N is still the clear-sky × cloud heuristic (scaled to PVOUT units);
  those cells rank low either way.
- **Wind** is ERA5 10 m mean speed at 0.25°. It ranks regions well but misses ridge- and
  gap-scale resource and is not a hub-height power density (Global Wind Atlas would be).
- **Wet bulb** uses monthly means: Stull's fit applied to mean T and mean RH is not the mean
  of hourly wet bulbs, and it ignores pressure (altitude). It ranks humid heat correctly but
  underestimates design-day extremes.
- **Seismic**: a 52-year catalogue without depth over-counts deep-focus events (e.g. Hindu Kush,
  Fiji) and misses long-recurrence faults. It is not a PSHA.
- **Flood** uses JRC river-flood maps, which omit pluvial (flash) flooding and rivers with
  catchments below ~1,000 km²; the coastal term is still a heuristic (no surge model).
- **Cyclones** count hurricane-strength passes only; weaker storms and rainfall are ignored,
  and 46 seasons are short for rare landfalls (e.g. the South Atlantic).
- **Water stress** is a basin-level ratio; "arid and low water use" basins are scored 5, so
  deserts are penalised by both water indicators.
- **Grid access** is a *predicted* network (night-time lights + OSM), not utility data: it says
  nothing about voltage, capacity or headroom.
- **Protected areas, fibre capacity and electricity prices** are not covered. CDN PoPs and
  distance to coast still stand in for connectivity.
- **Country-level indicators** (carbon, stability) create artificial steps at borders, and
  regression-imputed WGI values (e.g. Somalia) are less certain.
- **Weights are subjective.** The Monte Carlo analysis and the interactive app are the response:
  results that survive most weightings are robust; others are preference-driven.
- **Licences.** Some upgrade datasets (GEM, WDPA, TeleGeography) are non-commercial or
  restricted. This project uses only openly licensed inputs (see `data-sources.md`).
