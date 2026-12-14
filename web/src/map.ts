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
  /** Country index in focus: other countries' cells are faded. */
  focus: number | null;
}

export interface HexMap {
  update(state: MapState): void;
  flyTo(lon: number, lat: number, zoom?: number): void;
  /** Zoom in on a point and centre it in the part of the map the details panel leaves free. */
  centerOn(lon: number, lat: number): void;
  fitBounds(west: number, south: number, east: number, north: number): void;
  resize(): void;
}

export function createMap(
  container: HTMLElement,
  basemap: GeoJSON.FeatureCollection,
  h3: string[],
  country: Uint16Array,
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
  let colors = new Uint8Array(0);
  let hovered: number | null = null;

  function recolor(): void {
    if (!state) return;
    const { scores, range, showExcluded, focus } = state;
    const [lo, hi] = range;
    const span = hi - lo || 1;
    colors = new Uint8Array(indices.length * 4);
    for (let i = 0; i < indices.length; i++) {
      const s = scores[i];
      let c: number[];
      if (Number.isFinite(s)) c = [...colorFor((s - lo) / span), 235];
      else c = showExcluded ? [...EXCLUDED_COLOR] : [0, 0, 0, 0];
      if (focus !== null && country[i] !== focus) {
        // Fade towards white so the focused country reads first.
        c = [c[0] + (255 - c[0]) * 0.72, c[1] + (255 - c[1]) * 0.72, c[2] + (255 - c[2]) * 0.72, c[3] * 0.55];
      }
      colors.set(c, i * 4);
    }
  }

  function setHover(i: number | null): void {
    if (i === hovered) return;
    hovered = i;
    render();
  }

  function render(): void {
    if (!state) return;
    const { scores, range, selected, showExcluded, showSites, focus } = state;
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
        updateTriggers: { getFillColor: [scores, range, showExcluded, focus] },
        onClick: (info) => onSelect(info.index >= 0 ? (info.object as number) : null),
        onHover: (info) => {
          const i = info.index >= 0 ? (info.object as number) : null;
          setHover(i);
          onHover(i, info.x, info.y);
        },
      }),
      ...(hovered !== null && hovered !== selected
        ? [
            // Outline the hexagon the tooltip describes.
            new H3HexagonLayer<number>({
              id: 'hovered',
              data: [hovered],
              getHexagon: (i) => h3[i],
              filled: false,
              stroked: true,
              getLineColor: [18, 20, 23, 255],
              lineWidthMinPixels: 2,
              extruded: false,
            }),
          ]
        : []),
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
  // Panels drawn over the map (details, legend) swallow pointer events, so deck.gl never
  // sees the pointer leave a hexagon: clear the hover state when the pointer leaves the canvas.
  map.getCanvas().addEventListener('pointerleave', () => {
    setHover(null);
    onHover(null, 0, 0);
    onSiteHover(null, 0, 0);
  });

  return {
    update(next) {
      state = next;
      recolor();
      render();
    },
    flyTo(lon, lat, zoom = 5) {
      map.flyTo({ center: [lon, lat], zoom, duration: 1200 });
    },
    centerOn(lon, lat) {
      const w = container.clientWidth;
      // Desktop: the details panel covers about 420 px on the right. Phones: the panel sits
      // below the map, which is then the visible area.
      const offset: [number, number] = w > 760 ? [-Math.min(420, w / 2) / 2, 0] : [0, 0];
      const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      map.flyTo({
        center: [lon, lat],
        zoom: Math.min(Math.max(map.getZoom(), 5), map.getMaxZoom()),
        offset,
        duration: reduce ? 0 : 900,
        essential: false,
      });
    },
    fitBounds(west, south, east, north) {
      const pad = Math.round(Math.min(container.clientWidth, container.clientHeight) * 0.1);
      // The country panel covers the right edge on wide screens: keep the country clear of it.
      // On phones it sits below the map instead.
      const panel = container.clientWidth > 760 ? 420 : 0;
      map.fitBounds(
        [
          [west, south],
          [east, north],
        ],
        { padding: { top: pad + 70, bottom: pad, left: pad, right: pad + panel }, maxZoom: 5.5, duration: 1200 },
      );
    },
    resize() {
      map.resize();
    },
  };
}
