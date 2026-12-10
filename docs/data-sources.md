# Data sources

_Generated from `config/layers.yaml` by `dcsite docs`; do not edit by hand._

Every source is downloaded by `dcsite download` and verified against the SHA-256 in `config/checksums.yaml`. **Substitutes** replace datasets from the original design that were gated or unreachable from the build environment (see `docs/DECISIONS.md`).

## Sources

| Dataset | Provider | Resolution | Year | Licence | Used by | Substitute for |
|---|---|---|---|---|---|---|
| [Natural Earth 1:10m land polygons](https://www.naturalearthdata.com/) | Natural Earth | 1:10,000,000 vector | v5.1 | Public domain | grid / validation | — |
| [Natural Earth 1:10m admin-0 countries](https://www.naturalearthdata.com/) | Natural Earth | 1:10,000,000 vector | v5.1 | Public domain | grid / validation | — |
| [Natural Earth 1:10m admin-1 states and provinces](https://www.naturalearthdata.com/) | Natural Earth | 1:10,000,000 vector | v5.1 | Public domain | grid / validation | geoBoundaries ADM1 (host blocked) |
| [Natural Earth 1:10m populated places](https://www.naturalearthdata.com/) | Natural Earth | ~7,300 points | v5.1 | Public domain | `dist_settlement`, `dist_city`, `pop_potential` | GHSL population grid; MAP travel-time-to-cities (hosts blocked) |
| [Natural Earth 1:10m rivers and lake centrelines](https://www.naturalearthdata.com/) | Natural Earth | 1:10,000,000 vector | v5.1 | Public domain | `flood` | — |
| [Natural Earth 1:10m coastline](https://www.naturalearthdata.com/) | Natural Earth | 1:10,000,000 vector | v5.1 | Public domain | `flood`, `dist_coast` | — |
| [Natural Earth 1:10m glaciated areas](https://www.naturalearthdata.com/) | Natural Earth | 1:10,000,000 vector | v5.1 | Public domain | grid / validation | — |
| [ERA-Interim monthly mean 2 m air temperature (2005)](https://github.com/NCAR/geocat-datafiles) | ECMWF, redistributed in NCAR geocat-datafiles | T255 Gaussian (~0.7°), monthly | 2005 | ECMWF ERA-Interim public dataset licence (attribution); repository Apache-2.0 | `t_mean`, `cdd`, `aridity` | ERA5-Land monthly (Copernicus CDS, login) / WorldClim 2.1 (host blocked) |
| [ERA-Interim monthly mean wind (u, v) at 200/500/850 hPa, January and July](https://github.com/pydata/xarray-data) | ECMWF, redistributed in pydata/xarray-data | 0.75°, Jan + Jul climatology | 1979-2017 climatology | ECMWF ERA-Interim public dataset licence (attribution); repository Apache-2.0 | `wind` | Global Wind Atlas 100 m wind power density (host blocked) |
| [ETOPO5 global relief (5 arc-minute)](https://github.com/NCAR/geocat-datafiles) | NOAA NGDC, redistributed in NCAR geocat-datafiles | 5 arc-minutes (~9 km) | 1988 | Public domain (US Government work) | `t_mean`, `cdd`, `solar`, `aridity`, `flood` | — |
| [GPCP v2.2 monthly precipitation](https://github.com/NCAR/geocat-datafiles) | NASA GSFC (Huffman et al. 2009), redistributed in NCAR geocat-datafiles | 2.5°, monthly | 1979-2010 | Public domain (NASA), citation requested | `solar`, `aridity`, `flood` | WRI Aqueduct 4.0 baseline water stress (host blocked) |
| [Linke turbidity climatology (Remund et al.), bundled with pvlib](https://pvlib-python.readthedocs.io/) | pvlib-python / SoDa (Remund et al. 2003) | 1/12°, monthly | climatology | BSD-3-Clause (pvlib); data per SoDa/Meteotest terms as redistributed by pvlib | `solar` | Global Solar Atlas PVOUT (host blocked) |
| [USGS significant earthquakes M≥5.5, 1965–2016 (via plotly/datasets)](https://github.com/plotly/datasets) | USGS NEIC, redistributed in plotly/datasets | 23,412 epicentres | 1965-2016 | Public domain (USGS); repository MIT | `seismic` | GEM Global Seismic Hazard Map (host blocked, non-commercial licence) |
| [Our World in Data energy dataset (carbon intensity of electricity, from Ember)](https://github.com/owid/energy-data) | Our World in Data / Ember | country, annual | latest available per country | CC BY 4.0 | `carbon` | Ember direct download (host blocked); same underlying data |
| [V-Dem dataset (incl. World Bank WGI political stability, e_wbgi_pve)](https://github.com/vdeminstitute/vdemdata) | V-Dem Institute (vdemdata R package) | country, annual | latest available per country | CC BY-SA 4.0 (V-Dem); WGI CC BY 4.0 | `stability` | World Bank WGI API (host blocked); same WGI estimate via V-Dem |
| [Cloudflare edge locations (npm cloudflare-edge-locations 0.1.11)](https://github.com/tobilg/cloudflare-edge-locations) | tobilg/cloudflare-edge-locations | 328 points | 2023 | MIT | `dist_ixp` | PeeringDB interconnection facilities (host blocked) |
| [ATLAS Global Data Center Map (facilities with GPS coordinates)](https://github.com/Ringmast4r/Global-Data-Center-Map) | Ringmast4r / Global-Data-Center-Map | ~6,100 points | 2026 | Free use with attribution ("Data centers (c) Ringmast4r - Global-Data-Center-Map") | grid / validation | OpenStreetMap data_center features / PeeringDB (hosts blocked) |

## Indicators

| Id | Indicator | Theme | Units | Direction | Method | How it is built |
|---|---|---|---|---|---|---|
| `t_mean` | Mean annual air temperature | cooling | °C | ↓ lower is better | raster_zonal | ERA-Interim 2 m temperature (2005 monthly means) bilinearly interpolated to 5′ and downscaled with a 6.5 K/km lapse rate against ETOPO5 relief. |
| `cdd` | Cooling degree days (base 18 °C) | cooling | °C·day/yr | ↓ lower is better | raster_zonal | Sum over months of max(0, T_month − 18 °C) × days in month, from downscaled T. |
| `solar` | Solar resource (all-sky GHI estimate) | energy | kWh/m²/yr | ↑ higher is better | raster_zonal | Annual clear-sky GHI (Ineichen–Perez model, Linke turbidity climatology, elevation) attenuated by a precipitation-based cloudiness factor. A heuristic proxy for PVOUT. |
| `wind` | Wind resource (850 hPa mean wind speed) | energy | m/s | ↑ higher is better | raster_zonal | Mean of January and July monthly-mean wind speed at 850 hPa (~1.5 km). A large-scale proxy for hub-height wind resource; it misses local terrain effects. |
| `carbon` | Electricity carbon intensity | carbon | gCO₂/kWh | ↓ lower is better | country_join | Latest available national carbon intensity of electricity generation (Ember via OWID). |
| `dist_settlement` | Distance to nearest settlement (grid-access proxy) | grid | km | ↓ lower is better | point_distance | Great-circle distance from the cell centre to the nearest Natural Earth populated place. Proxy for transmission access, because open global grid data were unreachable. |
| `aridity` | Aridity index (P / PET) | water | ratio | ↑ higher is better | raster_zonal | UNEP aridity index: annual precipitation (GPCP 1979–2010) divided by Thornthwaite potential evapotranspiration from downscaled monthly temperature. |
| `seismic` | Seismic shaking frequency | hazard | events ≥0.05 g /100 yr | ↓ lower is better | raster_zonal | Rate of historical earthquakes (M≥5.5, 1965–2016) whose Joyner–Boore (1981) predicted PGA at the site exceeds 0.05 g, per 100 years. |
| `flood` | Flood susceptibility index | hazard | index 0–1 | ↓ lower is better | raster_zonal | Heuristic: proximity to major rivers combined with low height above the river and wetness, plus low-lying coastal land (<10 m). Proxy for JRC flood hazard maps. |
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
| `solar` | 0 | 0 | 0 | 0 | 0 |
| `wind` | 0 | 0 | 0 | 0 | 0 |
| `carbon` | 28 | 0 | 215 | 28 | 0 |
| `dist_settlement` | 0 | 0 | 0 | 0 | 0 |
| `aridity` | 0 | 0 | 0 | 0 | 0 |
| `seismic` | 0 | 0 | 0 | 0 | 0 |
| `flood` | 2296 | 2041 | 0 | 255 | 0 |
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
- `ne_rivers`: <https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_rivers_lake_centerlines.geojson>
- `ne_coastline`: <https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_coastline.geojson>
- `ne_glaciated`: <https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_glaciated_areas.geojson>
- `era_interim_t2m`: <https://raw.githubusercontent.com/NCAR/geocat-datafiles/main/netcdf_files/T2M_ERAINT_rectilinear_grid_2D.nc>
- `era_interim_uvz`: <https://raw.githubusercontent.com/pydata/xarray-data/master/eraint_uvz.nc>
- `etopo5`: <https://raw.githubusercontent.com/NCAR/geocat-datafiles/main/binary_files/ETOPO5.DAT>
- `gpcp`: <https://raw.githubusercontent.com/NCAR/geocat-datafiles/main/netcdf_files/V22_GPCP.1979-2010.nc>
- `pvlib_linke`: <package://pvlib/data/LinkeTurbidities.h5>
- `usgs_quakes`: <https://raw.githubusercontent.com/plotly/datasets/master/earthquakes-23k.csv>
- `owid_energy`: <https://raw.githubusercontent.com/owid/energy-data/master/owid-energy-data.csv>
- `vdem`: <https://raw.githubusercontent.com/vdeminstitute/vdemdata/master/data/vdem.RData>
- `cloudflare_pops`: <https://registry.npmjs.org/cloudflare-edge-locations/-/cloudflare-edge-locations-0.1.11.tgz>
- `dc_atlas`: <https://raw.githubusercontent.com/ringmast4r/global-data-center-map/main/datacenters.geojson>
