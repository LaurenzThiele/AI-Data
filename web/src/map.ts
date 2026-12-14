/** MapLibre basemap (self-contained GeoJSON, no API key) + deck.gl H3 hexagon overlay. */
import { MapboxOverlay } from '@deck.gl/mapbox';
import { H3HexagonLayer } from '@deck.gl/geo-layers';
import { ScatterplotLayer } from '@deck.gl/layers';
import * as maplibregl from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';

import { EXCLUDED_COLOR, colorFor } from './colors';
import type { AiSite } from './types';

export interface MapState {
  scores: Float32Array;
  range: [number, number];
  selected: number | null;
  showExcluded: boolean;
  showSites: boolean;
}

export interface HexMap {
  update(state: MapState): void;
  flyTo(lon: number, lat: number, zoom?: number): void;
  resize(): void;
}

export function createMap(
  container: HTMLElement,
  basemap: GeoJSON.FeatureCollection,
  h3: string[],
  onSelect: (i: number | null) => void,
  onHover: (i: number | null, x: number, y: number) => void,
  sites: AiSite[] = [],
  onSiteHover: (s: AiSite | null, x: number, y: number) => void = () => {},
): HexMap {
  const map = new maplibregl.Map({
    container,
    style: {
      version: 8,
      sources: { countries: { type: 'geojson', data: basemap } },
      layers: [
        { id: 'ocean', type: 'background', paint: { 'background-color': '#eef0f0' } },
        { id: 'land', type: 'fill', source: 'countries', paint: { 'fill-color': '#8f9693' } },
        {
          id: 'borders',
          type: 'line',
          source: 'countries',
          paint: { 'line-color': '#121417', 'line-width': 0.6, 'line-opacity': 0.35 },
        },
      ],
    },
    center: [10, 30],
    zoom: 1.4,
    minZoom: 0.8,
    maxZoom: 9,
    attributionControl: false,
    renderWorldCopies: false,
  });
  map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'bottom-right');

  const overlay = new MapboxOverlay({ interleaved: true, layers: [] });
  map.addControl(overlay as unknown as maplibregl.IControl);

  const indices = Array.from({ length: h3.length }, (_, i) => i);
  let state: MapState | null = null;

  function render(): void {
    if (!state) return;
    const { scores, range, selected, showExcluded, showSites } = state;
    const [lo, hi] = range;
    const span = hi - lo || 1;
    const colors = new Uint8Array(indices.length * 4);
    for (let i = 0; i < indices.length; i++) {
      const s = scores[i];
      let c: number[];
      if (Number.isFinite(s)) c = [...colorFor((s - lo) / span), 235];
      else c = showExcluded ? EXCLUDED_COLOR : [0, 0, 0, 0];
      colors.set(c, i * 4);
    }
    const layers = [
      new H3HexagonLayer<number>({
        id: 'hex',
        // Interleaved rendering: draw hexagons below the country borders.
        ...({ beforeId: 'borders' } as Record<string, unknown>),
        data: indices,
        getHexagon: (i) => h3[i],
        getFillColor: (i) => colors.subarray(i * 4, i * 4 + 4) as unknown as [number, number, number, number],
        extruded: false,
        stroked: false,
        pickable: true,
        highPrecision: false,
        updateTriggers: { getFillColor: [scores, range, showExcluded] },
        onClick: (info) => onSelect(info.index >= 0 ? (info.object as number) : null),
        onHover: (info) => onHover(info.index >= 0 ? (info.object as number) : null, info.x, info.y),
      }),
      ...(selected !== null
        ? [
            new H3HexagonLayer<number>({
              id: 'selected',
              data: [selected],
              getHexagon: (i) => h3[i],
              filled: true,
              getFillColor: [255, 194, 14, 255],
              stroked: true,
              getLineColor: [18, 20, 23, 255],
              lineWidthMinPixels: 3,
              extruded: false,
            }),
          ]
        : []),
      ...(showSites && sites.length
        ? [
            new ScatterplotLayer<AiSite>({
              id: 'ai-sites',
              data: sites,
              getPosition: (d) => [d.lon, d.lat],
              // Area proportional to power; unknown power drawn at the minimum size.
              getRadius: (d) => Math.sqrt(Math.max(d.powerMw ?? 0, 1)),
              radiusUnits: 'pixels',
              radiusScale: 1.1,
              radiusMinPixels: 3,
              radiusMaxPixels: 20,
              getFillColor: [18, 20, 23, 175],
              stroked: true,
              getLineColor: [255, 255, 255, 255],
              lineWidthMinPixels: 1,
              pickable: true,
              onHover: (info) => onSiteHover(info.object ?? null, info.x, info.y),
            }),
          ]
        : []),
    ];
    overlay.setProps({ layers });
  }

  map.on('load', () => render());

  return {
    update(next) {
      state = next;
      render();
    },
    flyTo(lon, lat, zoom = 5) {
      map.flyTo({ center: [lon, lat], zoom, duration: 1200 });
    },
    resize() {
      map.resize();
    },
  };
}
