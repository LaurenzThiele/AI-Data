# Where on Earth should the next AI data centre go?

[![CI](https://github.com/LaurenzThiele/AI-Data/actions/workflows/ci.yml/badge.svg)](https://github.com/LaurenzThiele/AI-Data/actions/workflows/ci.yml)
[![Pages](https://github.com/LaurenzThiele/AI-Data/actions/workflows/pages.yml/badge.svg)](https://github.com/LaurenzThiele/AI-Data/actions/workflows/pages.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab)
![TypeScript](https://img.shields.io/badge/web-TypeScript%20%2B%20deck.gl-3178c6)
![Coverage](https://img.shields.io/badge/coverage-48%25%20overall%20%C2%B7%2088%E2%80%93100%25%20model-informational)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**A global, transparent, multi-criteria site-suitability index for AI data centres. It scores
81,723 land hexagons (H3 resolution 4, ≈ 1,770 km² each) on 17 open indicators. An interactive
map shows how the answer changes with your priorities.**

**▶ Live app:** <https://laurenzthiele.github.io/AI-Data/> (published by the Pages workflow once merged to `main`) ·
**Method:** [`docs/methodology.md`](docs/methodology.md) ·
**Validation notebook:** [`notebooks/validation.ipynb`](notebooks/validation.ipynb)

![The app: balanced weights, top hotspots in Uruguay, Northern Europe and Ireland, with Epoch AI compute sites as dots](docs/img/app-overview.jpg)

![Country focus: Indonesia, its best areas and the country panel with sourced context](docs/img/app-country.jpg)

<p align="center"><img src="docs/img/presets.gif" width="720" alt="Cycling through the five presets: balanced, green energy, low latency, low risk, cool climate"></p>

---

## The question

AI training clusters consume hundreds of megawatts. They need cheap, clean, reliable power,
cooling, water, fibre, staff, and a place that won't shake, flood or expropriate them. These
criteria pull against each other. The sunniest land is hot and dry; the coolest is remote; the
best-connected metros have dirty, congested grids. "Where should it go?" has no single answer.
The defensible answer is a **transparent model**, plus a way to see **which conclusions survive
your choice of weights**.

## Key findings

Numbers are from the v1.1 build (ERA5 1991–2020 climate, Global Solar Atlas, JRC flood,
Aqueduct, IBTrACS, gridfinder).

| Preset | Top 5 countries (mean of each country's best 10 % of cells) |
|---|---|
| **Balanced** | Uruguay · Denmark · Ireland · Switzerland · Finland |
| **Green & cheap energy** | Uruguay · New Zealand · Iceland · Denmark · Norway |
| **Low latency** | United Kingdom · Denmark · Ireland · Netherlands · Uruguay |
| **Low risk** | Uruguay · Norway · Denmark · Ireland · Lithuania |
| **Cool climate** | Switzerland · Iceland · Norway · Denmark · Ireland |

1. **Robustness beats any single strength.** Under 2,000 random weightings (Dirichlet α = 1),
   Denmark is in the global top 10 countries **96 %** of the time, Uruguay 78 %, Ireland 76 %,
   and New Zealand and the UK about 65 %. Denmark's best single-theme rank is only 30th
   (connectivity). It wins because it has no weak theme: low-carbon grid, cool, flat, quake-free,
   and next to dense European fibre and population.
2. **Uruguay is the surprise leader of the balanced preset.** It ranks 2nd in the world on
   political stability, 25th on grid carbon, and has a temperate,
   low-hazard coast next to the Buenos Aires–Montevideo market. The v1.1 data moved it up from
   outside the top five.
3. **The model rediscovers today's industry geography.** We never used existing data centres
   to fit it, yet the balanced score separates the 1,157 cells with known facilities from all
   other land with **ROC AUC 0.88** (low-latency preset: 0.92). The top decile of cells holds
   **5.9×** its share of data centres.
4. **But a population-only baseline does just as well (AUC 0.88).** Most of that
   discrimination is "data centres sit near people and fibre". Cooling (AUC 0.52), renewables
   (0.45), water (0.53) and hazard (0.41) do *not* explain where data centres are today. The
   frontier AI campuses in Epoch AI's GPU-cluster data (116 precisely located sites) tell the same
   story: balanced AUC 0.88, population baseline 0.91. So far the industry has followed latency
   and markets, not power or cooling.
5. **Better data lowered the headline AUC, and that is the honest result.** v1.0 scored 0.90.
   The v1.1 grid (gridfinder) and water (Aqueduct) layers replace proxies that partly encoded
   population, so their themes now discriminate less (grid 0.89 → 0.81, water 0.67 → 0.53).
   We kept the weights as designed rather than tune them back towards the population baseline.
6. **Only 3 cells are top-5 % under every weighting:** Helsinki and Turku in Finland, and the
   Isle of Man. 2,167 cells are top-5 % in most scenarios and 36,117 in at least one. Beyond a
   small robust core, *where to build* is a statement of priorities. The app is designed to make
   that trade-off visible.
7. **Physical suitability is not feasibility.** The index cannot see sanctions, rule of law or
   market access; v1.0 put North Korea in the balanced top 10 (it is now 34th). Treat those as a
   constraint layer you add for your use case.

<table>
<tr>
<td><img src="docs/figures/analysis/validation_roc.png" alt="ROC curves of each preset against existing data-centre locations"></td>
<td><img src="docs/figures/analysis/country_rank_stability.png" alt="Share of random weightings putting each country in the global top 10"></td>
</tr>
</table>

## How it works

```mermaid
flowchart LR
    subgraph Sources["Open sources (checksummed, cached)"]
        NE[Natural Earth<br/>land · admin · places]
        CL[ERA5 1991–2020 · ETOPO5 · GPCP<br/>temperature · wet bulb · wind · rain]
        PV[Global Solar Atlas<br/>PV output]
        HZ[USGS quakes · JRC floods<br/>IBTrACS cyclones]
        WA[Aqueduct water stress]
        GF[gridfinder power grid]
        EN[Ember via OWID<br/>grid carbon]
        GV[WGI via V-Dem<br/>stability]
        CF[Cloudflare PoPs]
        DC[(ATLAS data-centre map<br/>and Epoch AI GPU clusters<br/>validation and overlay)]
    end
    subgraph Pipeline["Python pipeline (dcsite)"]
        G[H3 res-4 land grid<br/>81,723 cells]
        R[Rasters on 5′ grid<br/>downscaling · physics]
        A[exactextract zonal stats<br/>+ point/line distances]
        S[Normalise → themes →<br/>constraints → weighted score]
        V[ROC AUC · Monte Carlo<br/>rank stability · correlation]
        X[Web export<br/>Parquet + JSON, 6.2 MB]
    end
    subgraph Web["Static web app (GitHub Pages)"]
        M[MapLibre + deck.gl<br/>H3HexagonLayer]
        W[Live re-weighting<br/>~16 ms / 81k cells]
    end
    NE & CL & PV & HZ & WA & GF & EN & GV & CF --> R & A
    G --> A
    R --> A --> S --> V
    DC --> V
    DC -.-> M
    S --> X --> M --> W
```

- **Grid.** H3 resolution-4 cells that intersect Natural Earth land with ≥ 0.5 % land cover,
  north of 60° S. The polygons are antimeridian-safe and pole-closed. Areas are computed in
  Mollweide.
- **Indicators (17, 9 themes).** Mean temperature, cooling degree days and the warmest-month
  wet-bulb temperature come from the ERA5 1991–2020 climatology, lapse-rate downscaled to 5′.
  The other indicators are photovoltaic output (Global Solar Atlas), ERA5 10 m wind, grid carbon
  intensity, distance to the gridfinder power grid, aridity, Aqueduct baseline water stress,
  seismic shaking frequency (Joyner–Boore attenuation over USGS events), the JRC 100-year flood
  share, hurricane-strength cyclone frequency (IBTrACS), distance to interconnection PoPs and to
  coast, distance to big cities, population potential, and political stability. Every source, licence and direction
  lives in [`config/layers.yaml`](config/layers.yaml). The source table in
  [`docs/data-sources.md`](docs/data-sources.md) is generated from it. Coverage is 100 % after
  documented neighbour/continent imputation (≤ 2.8 % of cells for any indicator).
- **Scoring.** The score is an additive weighted sum, kept transparent on purpose:
  - each indicator becomes a mid-rank percentile (0 = worst, 1 = best);
  - each theme is the mean of its indicators, so correlated pairs inside a theme count once;
  - the cell score is the weighted mean of the themes;
  - five hard constraints exclude 15.4 % of land: ice sheet, extreme seismicity, extreme flood
    susceptibility, hyper-aridity, > 300 km from the predicted grid.

  All of this is configured in [`config/scoring.yaml`](config/scoring.yaml). Regions and
  countries are ranked by the mean of their best 10 % of cells, so a large country isn't
  penalised for its empty interior.
- **Validation and sensitivity.** ROC AUC, Mann-Whitney and top-decile enrichment against 5,965
  geocoded facilities (after coordinate QA). Rank stability comes from 2,000 Dirichlet weight
  draws, and a Spearman correlation screen checks for double counting. Details are in
  [`docs/methodology.md`](docs/methodology.md).

### The web app

- **Presets and nine weight sliders.** The full score is recomputed in the browser for all
  81,723 cells in ~16 ms, from 8-bit normalised scores
  ([format spec](docs/web-data-format.md)).
- **Existing AI compute sites overlay.** 116 GPU clusters from Epoch AI with site-level
  coordinates, dot area proportional to power, with name, owner, MW and H100-equivalents on hover.
- **Constraint toggles, top-20 hotspots and a country table.** Hotspots are grouped by nearest
  city, so one metro doesn't fill the list.
- **Country focus.** Pick any country (search box or the country table) to zoom to it, fade the
  rest of the world and rank its best areas. A country panel shows its score and world rank, the
  theme profile of its best 10 % of hexagons, how many data centres and AI compute sites it has
  today, what the index cannot see, and curated context notes with sources
  ([`config/country_notes.yaml`](config/country_notes.yaml)). This answers questions like "if
  Indonesia builds, where?" even when the national score is modest.
- **Click any hexagon** for a detail panel with a factor chart, raw values with units and
  percentiles, its rank, and its rank stability under random weights.
- **Methodology and attribution dialog, keyboard-accessible controls, phone layout** with
  tabbed controls and a split screen for details. The
  basemap is bundled GeoJSON, so there is no API key and no third-party tile server.

<table>
<tr>
<td width="70%"><img src="docs/img/app-detail.jpg" alt="Detail panel for the top-ranked hexagon near Carmelo, Uruguay"></td>
<td width="30%"><img src="docs/img/app-mobile.jpg" alt="Mobile layout"></td>
</tr>
</table>

## Reproduce it

Requirements: [uv](https://docs.astral.sh/uv/), Node ≥ 20, `make`, and about 200 MB of disk for
raw downloads.

```bash
git clone https://github.com/LaurenzThiele/AI-Data && cd AI-Data
uv sync                # Python 3.12 env from uv.lock
make lint test         # ruff, mypy, pytest (54 tests)
make all               # download → layers → figures → score → validate → export → web build
make web-dev           # http://localhost:5173
```

Individual steps: `make download grid rasters layers figures score validate export docs`.
Every download is cached in `data/raw/` and verified against `config/checksums.yaml`. A changed
upstream file fails loudly instead of silently changing results. `web/dist/` is a fully static
site; serve it with any file server (`npx vite preview` in `web/`). `dist/data-check.html`
loads the assets and checks them against the spec.

**Deploy.** `.github/workflows/pages.yml` runs on every push to `main`. It rebuilds the pipeline
from the public sources (raw downloads cached), builds the app with `VITE_BASE=/<repo>/` and
publishes it to GitHub Pages. Enable *Settings → Pages → Source: GitHub Actions* once.
The ERA5 climatology is the exception: the Copernicus queue can hold each request for hours,
so `.github/workflows/era5-cache.yml` builds it across hourly runs (each repeats the
non-blocking `dcsite era5-step` for up to 35 minutes, using the `CDSAPI_KEY` repository secret),
caches it, and then starts the Pages deploy. When the CDS still holds recent identical requests,
one run is enough. Until that cache exists, the Pages build stops early and the live site is
left unchanged.

```
config/            layer registry, scoring model, checksums
pipeline/src/dcsite/
  grid/            H3 land grid, antimeridian-safe polygons, majority joins
  layers/          physics (lapse rate, CDD, Thornthwaite, JB81), rasters, source readers
  aggregate/       exactextract zonal stats, distances, gap filling, QA
  score/           normalisation, themes, constraints, rankings
  validate/        ROC, Monte Carlo weights, correlations
  export/          compact web assets
notebooks/         validation notebook (generated and executed by `make validate`)
docs/              methodology, decisions log, data sources, rankings, figures
web/               Vite + TypeScript app (MapLibre, deck.gl, hyparquet, Observable Plot)
```

## Limitations

These are stated plainly; more detail is in the
[methodology](docs/methodology.md#6-limitations-documented-not-hidden).

- **Some proxies remain.** Each substitution is logged in [`docs/DECISIONS.md`](docs/DECISIONS.md):
  - catalogue-based shaking frequency instead of a PSHA hazard map;
  - a low-lying-coast term for coastal flooding (the JRC maps cover rivers only);
  - a cloud heuristic for solar north of 65° N, outside the Solar Atlas;
  - ERA5 10 m wind instead of Global Wind Atlas 100 m wind;
  - CDN PoPs instead of PeeringDB, and distance to coast instead of cable landings;
  - a *predicted* grid (gridfinder) that says nothing about voltage or spare capacity.
- **Some factors are missing entirely:** protected areas, electricity prices, grid headroom,
  land prices, permitting and sanctions.
- **The AI-site overlay is partial.** Epoch's public dataset covers roughly 10–20 % of global
  GPU-cluster compute and anonymises China, so Chinese clusters (placed at the country centroid)
  are not drawn.
- **Country-level indicators** (carbon, stability) create steps at borders.
- **Resolution.** H3 res 4 (~45 km across) is for *regional* screening, not parcel selection.
- **Weights are value judgements.** The app and the rank-stability analysis exist to make them
  explicit.

## Optional upgrades

v1.1 added ERA5, Global Solar Atlas, JRC flood maps, Aqueduct, IBTrACS and gridfinder. These remain:

| Upgrade | Replaces | Why it wasn't used |
|---|---|---|
| [Global Wind Atlas](https://globalwindatlas.info) 100 m wind | ERA5 10 m wind | files sit behind a figshare bot check; a manually downloaded file could be added as a local source |
| [PeeringDB](https://www.peeringdb.com) facilities and IXPs | CDN PoPs | declined: its acceptable use policy needs PeeringDB's prior permission to store or reproduce the data |
| [TeleGeography](https://www.submarinecablemap.com) cables | coast distance | licence |
| [GEM Global Seismic Hazard Map](https://www.globalquakemodel.org/gem) | smoothed catalogue shaking | non-commercial licence |
| [GHSL](https://ghsl.jrc.ec.europa.eu) population grid | Natural Earth places | not yet added |
| [WDPA](https://www.protectedplanet.net) protected areas | (missing) exclusion | licence-gated |

Each upgrade is a new `sources:` entry and a reader in `layers/sources.py`; the scoring, the
validation and the app pick it up unchanged.

## Data and licences

Code: MIT ([`LICENSE`](LICENSE)). Data comes from openly licensed sources: Natural Earth (public
domain), Copernicus ERA5 (CC BY 4.0), Global Solar Atlas (CC BY 4.0), JRC/Copernicus flood maps
(CC BY 4.0), WRI Aqueduct (CC BY 4.0), IBTrACS (NOAA, public domain), gridfinder (CC BY 4.0),
ETOPO5 (NOAA), GPCP (NASA), USGS, Ember via Our World in Data (CC BY 4.0), WGI via V-Dem,
Cloudflare edge locations (MIT), and Linke turbidity via pvlib. Validation uses *Data centers (c)
Ringmast4r - Global-Data-Center-Map*; the AI-site overlay uses Epoch AI's *Data on GPU Clusters*
(CC BY). Full attribution is in
[`NOTICE.md`](NOTICE.md) and [`docs/data-sources.md`](docs/data-sources.md).
