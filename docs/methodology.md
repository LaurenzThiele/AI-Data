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

Fifteen indicators in nine themes. Every source, licence, resolution and direction lives in
`config/layers.yaml`. The tables in [`data-sources.md`](data-sources.md) are generated from it,
and [`indicator_summary.md`](indicator_summary.md) gives the distributions.

| Theme | Indicator | Direction | How it is built |
|---|---|---|---|
| Cool climate | Mean annual temperature | ↓ | ERA5 1991–2020 monthly T2M (0.25°) → bilinear to 5′ → lapse-rate downscaling (6.5 K/km) from ERA5 model orography to ETOPO5 |
| | Cooling degree days (18 °C) | ↓ | Σ max(0, T_month − 18) × days, from downscaled monthly T |
| | Warmest-month wet-bulb temperature | ↓ | Stull (2011) wet bulb from downscaled T and ERA5 relative humidity (Magnus, from the 2 m dew point); maximum over the 12 climatological months |
| Renewable resource | Solar (all-sky GHI estimate) | ↑ | pvlib Ineichen–Perez clear-sky GHI (Linke turbidity climatology, altitude), hourly on mid-month days, × precipitation-based cloud transmittance |
| | Wind (10 m speed) | ↑ | ERA5 1991–2020 mean 10 m wind speed (mean of hourly speeds, 0.25°) |
| Grid carbon | Carbon intensity of electricity | ↓ | Ember (via OWID), latest year per country; dependent territories inherit the sovereign state |
| Grid access | Distance to nearest settlement | ↓ | Great-circle distance (BallTree, haversine) to Natural Earth populated places |
| Water availability | Aridity index P/PET | ↑ | GPCP 1979–2010 precipitation / Thornthwaite PET (Willmott extension above 26.5 °C) |
| Natural hazards | Seismic shaking frequency | ↓ | Events per 100 yr (USGS M≥5.5, 1965–2016) whose Joyner–Boore (1981) PGA at the site exceeds 0.05 g, Gaussian-smoothed with σ = 50 km (Frankel-style smoothed seismicity) |
| | Flood susceptibility | ↓ | max(river term, coastal term): exp(−d_river/15 km)·exp(−Δz/25 m)·wetness, and exp(−d_coast/10 km) for land below 10 m |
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
   11.3 % of land:

   | Constraint | Rule | Cells excluded |
   |---|---|---|
   | Ice | > 50 % glaciated (NE glaciated areas) | 1,375 |
   | Extreme seismic | > 10 events ≥0.05 g per 100 yr (≈ top 1.5 %) | 1,187 |
   | Extreme flood | susceptibility > 0.45 (≈ top 1.5 %) | 922 |
   | Hyper-arid | aridity index < 0.03 | 1,878 |
   | Remote | > 250 km from any settlement | 5,323 |

5. **Presets** re-weight the themes. The table shows the top countries by the mean score of their
   best 10 % of cells:

   | Preset | Emphasis | Top 5 countries |
   |---|---|---|
   | Balanced | equal | Denmark, Ireland, United Kingdom, Sweden, Finland |
   | Green & cheap energy | renewables ×3, carbon ×3, grid ×2 | Costa Rica, Denmark, Bhutan, Norway, Sweden |
   | Low latency | connectivity ×3, workforce ×3, grid ×2 | Denmark, Ireland, United Kingdom, South Korea, Uruguay |
   | Low risk | hazards ×3, stability ×3, water ×2 | Norway, Denmark, Uruguay, Ireland, Greenland |
   | Cool climate | cooling ×4 | Denmark, Norway, Bhutan, Ireland, Finland |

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
because 3.3 % of data-centre cells fall in excluded land, for example Tokyo under the seismic
constraint.

| Score | AUC | Top-decile enrichment |
|---|---|---|
| Balanced | **0.90** | 6.6× |
| Low latency | 0.93 | 7.7× |
| Green energy | 0.85 | 5.5× |
| Low risk | 0.80 | 3.9× |
| Cool climate | 0.77 | 3.4× |
| *Baseline: population potential only* | 0.88 | 5.7× |

![Distribution](figures/analysis/validation_distribution.png)
![Theme AUC](figures/analysis/validation_theme_auc.png)

**Interpretation, stated honestly.** The index ranks today's data-centre locations highly
(AUC 0.90), but a demand-only baseline gets almost as far (0.88). The themes that discriminate are
grid access, workforce/market and connectivity, which all measure proximity to existing
metropolitan areas. Cooling (0.54) and renewables (0.50) carry essentially no signal, and natural
hazards are *anti*-correlated (0.36): existing facilities cluster in coastal, river-side and
seismically active metros (Tokyo, the Bay Area, Singapore). This does **not** say the index is
wrong. Existing sites reflect yesterday's priorities (latency to users, fibre, real estate), while
power-hungry AI training campuses are less latency-bound and more energy-, cooling- and
risk-bound. The validation shows the index captures the established logic, and the theme analysis
shows where a forward-looking siting strategy departs from it.

## 5. Sensitivity and robustness

**Monte Carlo weights.** We draw 2,000 weight vectors from a symmetric Dirichlet(α = 1), uniform
over the 9-simplex, and record each cell's share of scenarios in the global top 5 %:

- 36,538 cells are top-5 % in at least one scenario. 2,431 are in it in the majority of scenarios.
  8 cells are in it in ≥ 99 % of scenarios, all in Denmark (Vejle, Flensburg area, Århus, Odense).
- Country level (top-10 by best-decile mean, 500 scenarios): Denmark 92 %, Ireland 81 %,
  United Kingdom 71 %, Sweden 53 %, Norway 53 %, Finland 53 %, Uruguay 45 %, Switzerland 45 %,
  South Korea 44 %.

![Rank stability](figures/rank_stability.png)
![Country stability](figures/analysis/country_rank_stability.png)

**Correlation check.** Spearman |ρ| ≥ 0.7 pairs: temperature ↔ CDD (0.97), city distance ↔
population potential (−0.91), IXP distance ↔ population potential (−0.78), and IXP distance ↔ city
distance (0.77). The first two pairs are within-theme and are averaged before weighting. The
cross-theme proximity overlap means connectivity and workforce partly reward the same thing. Users
who want to avoid this can zero one of the two themes in the app.

![Correlation](figures/analysis/indicator_correlation.png)

## 6. Limitations (documented, not hidden)

- **Restricted data access.** The build environment could reach only package registries and
  GitHub-hosted files. Several indicators therefore use the best reachable proxy instead of the
  reference dataset (Global Solar Atlas, Global Wind Atlas, GEM, JRC, Aqueduct, gridfinder,
  PeeringDB, TeleGeography, GHSL, WDPA). Climate inputs use ERA5 1991–2020 via the CDS API. See `DECISIONS.md` and the README's *Optional upgrades*.
- **Solar** uses a precipitation-based cloud heuristic. It underestimates cloudiness in
  mid-latitude stratiform regimes, so it overrates NW Europe somewhat relative to PVOUT.
- **Wind** is ERA5 10 m mean speed at 0.25°. It ranks regions well but misses ridge- and
  gap-scale resource and is not a hub-height power density (Global Wind Atlas would be).
- **Wet bulb** uses monthly means: Stull's fit applied to mean T and mean RH is not the mean
  of hourly wet bulbs, and it ignores pressure (altitude). It ranks humid heat correctly but
  underestimates design-day extremes.
- **Seismic**: a 52-year catalogue without depth over-counts deep-focus events (e.g. Hindu Kush,
  Fiji) and misses long-recurrence faults. It is not a PSHA.
- **Flood** is a geomorphological heuristic at 5′ (~9 km), not a hydrodynamic model. Small rivers
  are treated like large ones.
- **Tropical cyclones and protected areas** are not covered (no reachable data).
- **Grid access, fibre capacity, electricity prices and grid headroom** are poorly covered by
  open data. Proxies (settlement distance, CDN PoPs, coast) stand in.
- **Country-level indicators** (carbon, stability) create artificial steps at borders, and
  regression-imputed WGI values (e.g. Somalia) are less certain.
- **Weights are subjective.** The Monte Carlo analysis and the interactive app are the response:
  results that survive most weightings are robust; others are preference-driven.
- **Licences.** Some upgrade datasets (GEM, WDPA, TeleGeography) are non-commercial or
  restricted. This project uses only openly licensed inputs (see `data-sources.md`).
