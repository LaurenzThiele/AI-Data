# Data sources

_Generated from `config/layers.yaml` by `dcsite docs`; do not edit by hand._

Every source is downloaded by `dcsite download` and verified against the SHA-256 in `config/checksums.yaml`. **Substitutes** replace datasets from the original design that were gated or unreachable from the build environment (see `docs/DECISIONS.md`).

## Sources

| Dataset | Provider | Resolution | Year | Licence | Used by | Substitute for |
|---|---|---|---|---|---|---|
| [Natural Earth 1:10m land polygons](https://www.naturalearthdata.com/) | Natural Earth | 1:10,000,000 vector | v5.1 | Public domain | grid / validation | — |
| [Natural Earth 1:10m admin-0 countries](https://www.naturalearthdata.com/) | Natural Earth | 1:10,000,000 vector | v5.1 | Public domain | grid / validation | — |
| [Natural Earth 1:10m admin-1 states and provinces](https://www.naturalearthdata.com/) | Natural Earth | 1:10,000,000 vector | v5.1 | Public domain | grid / validation | geoBoundaries ADM1 (host blocked) |
| [Natural Earth 1:10m populated places](https://www.naturalearthdata.com/) | Natural Earth | ~7,300 points | v5.1 | Public domain | `dist_city`, `pop_potential` | GHSL population grid; MAP travel-time-to-cities (hosts blocked) |
| [Natural Earth 1:10m coastline](https://www.naturalearthdata.com/) | Natural Earth | 1:10,000,000 vector | v5.1 | Public domain | `flood`, `dist_coast` | — |
| [Natural Earth 1:10m glaciated areas](https://www.naturalearthdata.com/) | Natural Earth | 1:10,000,000 vector | v5.1 | Public domain | grid / validation | — |
| [ERA5 monthly averaged reanalysis on single levels, 1991–2020 climatology (2 m temperature, 2 m dew point, 10 m wind speed, orography)](https://cds.climate.copernicus.eu/datasets/reanalysis-era5-single-levels-monthly-means) | Copernicus Climate Change Service (C3S) / ECMWF, via the Climate Data Store API | 0.25° (~28 km), monthly, 30-year mean | 1991–2020 | CC-BY 4.0 (free CDS account and API key; accept the licence on the dataset page) | `t_mean`, `cdd`, `wetbulb`, `wind`, `aridity` | — |
| [ETOPO5 global relief (5 arc-minute)](https://github.com/NCAR/geocat-datafiles) | NOAA NGDC, redistributed in NCAR geocat-datafiles | 5 arc-minutes (~9 km) | 1988 | Public domain (US Government work) | `t_mean`, `cdd`, `wetbulb`, `solar`, `aridity`, `flood` | — |
| [GPCP v2.2 monthly precipitation](https://github.com/NCAR/geocat-datafiles) | NASA GSFC (Huffman et al. 2009), redistributed in NCAR geocat-datafiles | 2.5°, monthly | 1979-2010 | Public domain (NASA), citation requested | `solar`, `aridity` | WRI Aqueduct 4.0 baseline water stress (host blocked) |
| [Linke turbidity climatology (Remund et al.), bundled with pvlib](https://pvlib-python.readthedocs.io/) | pvlib-python / SoDa (Remund et al. 2003) | 1/12°, monthly | climatology | BSD-3-Clause (pvlib); data per SoDa/Meteotest terms as redistributed by pvlib | `solar` | Global Solar Atlas PVOUT (host blocked) |
| [USGS significant earthquakes M≥5.5, 1965–2016 (via plotly/datasets)](https://github.com/plotly/datasets) | USGS NEIC, redistributed in plotly/datasets | 23,412 epicentres | 1965-2016 | Public domain (USGS); repository MIT | `seismic` | GEM Global Seismic Hazard Map (host blocked, non-commercial licence) |
| [Our World in Data energy dataset (carbon intensity of electricity, from Ember)](https://github.com/owid/energy-data) | Our World in Data / Ember | country, annual | latest available per country | CC BY 4.0 | `carbon` | Ember direct download (host blocked); same underlying data |
| [V-Dem dataset (incl. World Bank WGI political stability, e_wbgi_pve)](https://github.com/vdeminstitute/vdemdata) | V-Dem Institute (vdemdata R package) | country, annual | latest available per country | CC BY-SA 4.0 (V-Dem); WGI CC BY 4.0 | `stability` | World Bank WGI API (host blocked); same WGI estimate via V-Dem |
| [Cloudflare edge locations (npm cloudflare-edge-locations 0.1.11)](https://github.com/tobilg/cloudflare-edge-locations) | tobilg/cloudflare-edge-locations | 328 points | 2023 | MIT | `dist_ixp` | PeeringDB interconnection facilities (host blocked) |
| [ATLAS Global Data Center Map (facilities with GPS coordinates)](https://github.com/Ringmast4r/Global-Data-Center-Map) | Ringmast4r / Global-Data-Center-Map | ~6,100 points | 2026 | Free use with attribution ("Data centers (c) Ringmast4r - Global-Data-Center-Map") | grid / validation | OpenStreetMap data_center features / PeeringDB (hosts blocked) |
| [Epoch AI GPU Clusters dataset (existing AI supercomputers with coordinates)](https://epoch.ai/data/gpu-clusters) | Epoch AI | ~480 clusters; site-level coordinates for about half, country centroids otherwise | 2026 (continuously updated; snapshot pinned by checksum) | Creative Commons Attribution (CC BY, per the dataset page); cite Epoch AI | grid / validation | none (overlay and secondary validation set, not a scored indicator) |
| [Global Solar Atlas 2.0 — photovoltaic power potential (PVOUT), long-term yearly average](https://globalsolaratlas.info/download/world) | World Bank Group / ESMAP, data by Solargis | 30 arc-seconds (~1 km), 60°S–65°N | 1994/1999/2007–2018 (region-dependent) | CC BY 4.0 | `solar` | — |
| [Global river flood hazard maps v2.1 (GloFAS), 100-year return period, depth classes → flooded share per 5′](https://data.jrc.ec.europa.eu/collection/id-0054) | European Commission JRC / Copernicus Emergency Management Service | 3 arc-seconds (~90 m), 271 tiles; aggregated to 5′ | v2.1.2 (2025) | CC BY 4.0 (copyright.txt; the README lists ODbL 1.0) | `flood` | — |
| [Aqueduct 4.0 water risk data — baseline annual water stress](https://www.wri.org/data/aqueduct-global-maps-40-data) | World Resources Institute | HydroBASINS level 6 × GADM admin-1 polygons | 2023 (baseline 1979–2019) | CC BY 4.0 | `water_stress` | — |
| [IBTrACS v04r01 tropical cyclone best tracks, since 1980](https://www.ncei.noaa.gov/products/international-best-track-archive) | NOAA National Centers for Environmental Information | 3-hourly track points | 1980–present (complete seasons 1980–2025 used) | Public domain (US Government work); cite Knapp et al. (2010) | `cyclone` | — |
| [gridfinder predicted global medium- and high-voltage power grid](https://gridfinder.org/) | Arderne et al. (2020), Scientific Data; via Zenodo | line network (derived from night-time lights and OpenStreetMap) | 2020 | CC BY 4.0 | `dist_grid` | — |

## Indicators

| Id | Indicator | Theme | Units | Direction | Method | How it is built |
|---|---|---|---|---|---|---|
| `t_mean` | Mean annual air temperature | cooling | °C | ↓ lower is better | raster_zonal | ERA5 1991–2020 mean 2 m temperature, bilinearly interpolated from 0.25° to 5′ and downscaled with a 6.5 K/km lapse rate from ERA5 model orography to ETOPO5 relief. |
| `cdd` | Cooling degree days (base 18 °C) | cooling | °C days/yr | ↓ lower is better | raster_zonal | Sum over months of max(0, T_month − 18 °C) × days in month, from downscaled T. |
| `wetbulb` | Warmest-month wet-bulb temperature | cooling | °C | ↓ lower is better | raster_zonal | Wet-bulb temperature of the warmest month (Stull 2011) from downscaled ERA5 1991–2020 temperature and relative humidity derived from the ERA5 dew point. It sets the limit for evaporative and free cooling: humid heat costs more to reject than dry heat. |
| `solar` | Solar PV power potential (PVOUT) | energy | kWh/kWp/yr | ↑ higher is better | raster_zonal | Global Solar Atlas long-term yearly PV output of a reference system, averaged to 5′. North of 65°N (outside the atlas) a clear-sky × cloud GHI estimate is scaled to PVOUT units by the median PVOUT/GHI ratio of 55–65°N. |
| `wind` | Wind resource (10 m mean wind speed) | energy | m/s | ↑ higher is better | raster_zonal | ERA5 1991–2020 mean 10 m wind speed (mean of hourly speeds). Hub-height resource is higher, but the ranking is similar; 0.25° misses ridge- and gap-scale effects. |
| `carbon` | Electricity carbon intensity | carbon | gCO₂/kWh | ↓ lower is better | country_join | Latest available national carbon intensity of electricity generation (Ember via OWID). |
| `dist_grid` | Distance to the medium/high-voltage grid | grid | km | ↓ lower is better | point_distance | Great-circle distance from the cell centre to the nearest line of the gridfinder predicted medium- and high-voltage network (rasterised at 5′, so distances below ~5 km are not resolved). 0 when a line crosses the cell. |
| `aridity` | Aridity index (P / PET) | water | ratio | ↑ higher is better | raster_zonal | UNEP aridity index: annual precipitation (GPCP 1979–2010) divided by Thornthwaite potential evapotranspiration from downscaled monthly temperature. |
| `water_stress` | Baseline water stress (Aqueduct 4.0) | water | score 0–5 | ↓ lower is better | raster_zonal | Ratio of human water withdrawals to available renewable supply, scored 0 (low) to 5 (extremely high) per sub-basin; "arid and low water use" counts as 5. Complements the purely physical aridity index with competition for water. |
| `seismic` | Seismic shaking frequency | hazard | events ≥0.05 g /100 yr | ↓ lower is better | raster_zonal | Rate of historical earthquakes (M≥5.5, 1965–2016) whose Joyner–Boore (1981) predicted PGA at the site exceeds 0.05 g, per 100 years. |
| `flood` | Flood exposure (100-year river flood share, low-lying coast) | hazard | share 0–1 | ↓ lower is better | raster_zonal | Per 5′ pixel, the larger of (a) the share of land inundated in a 1-in-100-year river flood (JRC/Copernicus GloFAS hazard maps, 90 m) and (b) a coastal term for low-lying land near the sea (exp(−d/10 km) × (10 m − z)/10 m), because the JRC maps cover rivers only; averaged over the cell's land. |
| `cyclone` | Tropical cyclone frequency (hurricane strength) | hazard | storms/100 yr | ↓ lower is better | raster_zonal | Number of tropical cyclones at hurricane/typhoon strength (≥ 64 kt, 1-min sustained) passing within 100 km, per 100 years (IBTrACS complete seasons 1980–2025). |
| `dist_ixp` | Distance to nearest internet exchange PoP | connectivity | km | ↓ lower is better | point_distance | Distance to the nearest of 328 Cloudflare edge locations (proxy for interconnection hubs). |
| `dist_coast` | Distance to coast | connectivity | km | ↓ lower is better | line_distance | Distance to the coastline: proxy for submarine-cable landing access and sea-water cooling, because the TeleGeography landing-point data were unreachable. |
| `dist_city` | Distance to nearest major city (≥1 M people) | access | km | ↓ lower is better | point_distance | Distance to the nearest Natural Earth place with POP_MAX ≥ 1,000,000 (workforce, market). |
| `pop_potential` | Population potential | access | million people (distance-weighted) | ↑ higher is better | point_gravity | Σ population_i × exp(−d_i / 100 km) over Natural Earth places within 500 km. Proxy for the local labour pool and demand (GHSL was unreachable). |
| `stability` | Political stability (WGI estimate) | stability | WGI score (−2.5…2.5) | ↑ higher is better | country_join | World Bank WGI "Political Stability and Absence of Violence" estimate, latest year available in the V-Dem dataset. |

## Coverage and gap-filling (H3 res 4)

| Indicator | Missing before filling | H3-neighbour filled | Sovereign-state fallback | Continent-median imputed | Missing after |
|---|---|---|---|---|---|
| `t_mean` | 0 | 0 | 0 | 0 | 0 |
| `cdd` | 0 | 0 | 0 | 0 | 0 |
| `wetbulb` | 0 | 0 | 0 | 0 | 0 |
| `solar` | 2041 | 1749 | 0 | 292 | 0 |
| `wind` | 0 | 0 | 0 | 0 | 0 |
| `carbon` | 28 | 0 | 215 | 28 | 0 |
| `dist_grid` | 0 | 0 | 0 | 0 | 0 |
| `aridity` | 0 | 0 | 0 | 0 | 0 |
| `water_stress` | 1890 | 334 | 0 | 1556 | 0 |
| `seismic` | 0 | 0 | 0 | 0 | 0 |
| `flood` | 2296 | 2041 | 0 | 255 | 0 |
| `cyclone` | 0 | 0 | 0 | 0 | 0 |
| `dist_ixp` | 0 | 0 | 0 | 0 | 0 |
| `dist_coast` | 0 | 0 | 0 | 0 | 0 |
| `dist_city` | 0 | 0 | 0 | 0 | 0 |
| `pop_potential` | 0 | 0 | 0 | 0 | 0 |
| `stability` | 232 | 0 | 1730 | 232 | 0 |

## Source URLs

- `ne_land`: <https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_land.geojson>
- `ne_countries`: <https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_admin_0_countries.geojson>
- `ne_admin1`: <https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_admin_1_states_provinces.geojson>
- `ne_populated_places`: <https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_populated_places.geojson>
- `ne_coastline`: <https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_coastline.geojson>
- `ne_glaciated`: <https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_glaciated_areas.geojson>
- `era5_monthly`: <https://cds.climate.copernicus.eu/api>
- `etopo5`: <https://raw.githubusercontent.com/NCAR/geocat-datafiles/main/binary_files/ETOPO5.DAT>
- `gpcp`: <https://raw.githubusercontent.com/NCAR/geocat-datafiles/main/netcdf_files/V22_GPCP.1979-2010.nc>
- `pvlib_linke`: <package://pvlib/data/LinkeTurbidities.h5>
- `usgs_quakes`: <https://raw.githubusercontent.com/plotly/datasets/master/earthquakes-23k.csv>
- `owid_energy`: <https://raw.githubusercontent.com/owid/energy-data/master/owid-energy-data.csv>
- `vdem`: <https://raw.githubusercontent.com/vdeminstitute/vdemdata/master/data/vdem.RData>
- `cloudflare_pops`: <https://registry.npmjs.org/cloudflare-edge-locations/-/cloudflare-edge-locations-0.1.11.tgz>
- `dc_atlas`: <https://raw.githubusercontent.com/ringmast4r/global-data-center-map/main/datacenters.geojson>
- `epoch_gpu_clusters`: <https://epoch.ai/data/gpu_clusters.csv>
- `gsa_pvout`: <https://api.globalsolaratlas.info/download/World/World_PVOUT_GISdata_LTAy_AvgDailyTotals_GlobalSolarAtlas-v2_GEOTIFF.zip>
- `jrc_flood`: <https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/CEMS-GLOFAS/flood_hazard/>
- `aqueduct`: <https://files.wri.org/aqueduct/aqueduct-4-0-water-risk-data.zip>
- `ibtracs`: <https://www.ncei.noaa.gov/data/international-best-track-archive-for-climate-stewardship-ibtracs/v04r01/access/csv/ibtracs.since1980.list.v04r01.csv>
- `gridfinder`: <https://zenodo.org/api/records/3628142/files/grid.gpkg/content>
