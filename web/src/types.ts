/** Shapes of the exported web assets (see docs/web-data-format.md). */

export type Direction = 'higher_is_better' | 'lower_is_better';

export interface LayerMeta {
  id: string;
  name: string;
  theme: string;
  units: string;
  direction: Direction;
  description: string;
  sources: string[];
}

export interface ThemeMeta {
  id: string;
  label: string;
  indicators: string[];
}

export interface PresetMeta {
  id: string;
  label: string;
  weights: Record<string, number>;
}

export interface ConstraintMeta {
  id: string;
  label: string;
  indicator: string;
  op: '>' | '<' | '>=' | '<=';
  value: number;
  default: boolean;
}

export interface Meta {
  version: string;
  resolution: number;
  n_cells: number;
  layers: LayerMeta[];
  themes: ThemeMeta[];
  presets: PresetMeta[];
  constraints: ConstraintMeta[];
  countries: string[];
  country_iso3: string[];
  regions: string[];
  places: string[];
  ranking: { min_cells_region: number; top_n: number };
  attribution: string[];
  /** Cleaned ATLAS data-centre facilities per country (index-aligned with `countries`). */
  country_dc?: number[];
}

/** One curated, sourced fact about a country (config/country_notes.yaml). */
export interface CountryNote {
  text: string;
  source: string;
  url: string;
  date: string;
}

export interface CountryNotes {
  accessed: string | null;
  /** Keyed by ISO3 code. */
  countries: Record<string, { name?: string; notes: CountryNote[] }>;
}

/** Column-oriented cell table held in typed arrays. */
export interface Cells {
  n: number;
  h3: string[];
  country: Uint16Array;
  region: Uint16Array;
  place: Uint16Array;
  /** Normalised indicator scores, 0–255 (255 = most favourable). */
  norm: Record<string, Uint8Array>;
  /** Raw indicator values in their native units; empty until cells_values.parquet loads. */
  raw: Record<string, Float32Array>;
  /** Share of Monte Carlo weightings placing the cell in the global top 5 %, 0–255. */
  stab: Uint8Array;
  /** Bit k set where the cell fails constraint k of meta.constraints. */
  excl: Uint8Array;
}

/** Existing AI compute site (Epoch AI GPU clusters with site-level coordinates). */
export interface AiSite {
  name: string;
  owner: string;
  country: string;
  powerMw: number | null;
  h100e: number | null;
  since: string;
  certainty: string;
  lon: number;
  lat: number;
  /** Number of Epoch entries (build phases or separate clusters) at this location. */
  n: number;
  /** Index into `meta.countries` (via the site's H3 cell), or -1. */
  c: number;
}
