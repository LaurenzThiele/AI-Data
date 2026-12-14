/** Load the exported web assets (Parquet via hyparquet, JSON metadata). */
import { parquetMetadata, parquetRead } from 'hyparquet';
import type { AiSite, Cells, CountryNotes, Meta } from './types';

const BASE = `${import.meta.env.BASE_URL}data/`;

export async function loadMeta(): Promise<Meta> {
  const res = await fetch(`${BASE}meta.json`);
  if (!res.ok) throw new Error(`meta.json: HTTP ${res.status}`);
  return (await res.json()) as Meta;
}

export async function loadBasemap(): Promise<GeoJSON.FeatureCollection> {
  const res = await fetch(`${BASE}basemap.geojson`);
  if (!res.ok) throw new Error(`basemap.geojson: HTTP ${res.status}`);
  return (await res.json()) as GeoJSON.FeatureCollection;
}

type SiteRow = [
  string, string, string, number | null, number | null, string, string, number, number, number, number?,
];

/** Existing AI compute sites; an empty list if the file is missing (the overlay is optional). */
export async function loadAiSites(): Promise<AiSite[]> {
  const res = await fetch(`${BASE}ai_sites.json`);
  if (!res.ok) return [];
  const body = (await res.json()) as { sites: SiteRow[] };
  return body.sites.map(([name, owner, country, powerMw, h100e, since, certainty, lon, lat, n, c]) => ({
    name,
    owner,
    country,
    powerMw,
    h100e,
    since,
    certainty,
    lon,
    lat,
    n,
    c: c ?? -1,
  }));
}

/** Curated country notes; empty if the file is missing (the notes are optional). */
export async function loadCountryNotes(): Promise<CountryNotes> {
  const empty: CountryNotes = { accessed: null, countries: {} };
  try {
    const res = await fetch(`${BASE}country_notes.json`);
    if (!res.ok) return empty;
    return (await res.json()) as CountryNotes;
  } catch {
    return empty;
  }
}

type Column = ArrayLike<unknown>;

/** Read every column of cells.parquet into typed arrays. */
export async function loadCells(meta: Meta, onProgress?: (f: number) => void): Promise<Cells> {
  const res = await fetch(`${BASE}cells.parquet`);
  if (!res.ok || !res.body) throw new Error(`cells.parquet: HTTP ${res.status}`);
  const total = Number(res.headers.get('content-length')) || 0;
  const reader = res.body.getReader();
  const chunks: Uint8Array[] = [];
  let received = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    chunks.push(value);
    received += value.length;
    if (total && onProgress) onProgress(received / total);
  }
  const buf = new Uint8Array(received);
  let offset = 0;
  for (const c of chunks) {
    buf.set(c, offset);
    offset += c.length;
  }
  const file = buf.buffer;
  const metadata = parquetMetadata(file);
  const columns: Record<string, Column> = {};
  await parquetRead({
    file,
    metadata,
    onChunk: ({ columnName, columnData, rowStart }) => {
      if (rowStart !== 0 && columns[columnName]) {
        // Multiple row groups: append (exported with a single row group, so rarely used).
        columns[columnName] = [...Array.from(columns[columnName]), ...Array.from(columnData)];
      } else {
        columns[columnName] = columnData;
      }
    },
  });
  const n = Number(metadata.num_rows);
  const u8 = (name: string) => Uint8Array.from(columns[name] as ArrayLike<number>);
  const u16 = (name: string) => Uint16Array.from(columns[name] as ArrayLike<number>);
  const f32 = (name: string) => Float32Array.from(columns[name] as ArrayLike<number>);
  const norm: Record<string, Uint8Array> = {};
  const raw: Record<string, Float32Array> = {};
  for (const layer of meta.layers) {
    norm[layer.id] = u8(`n_${layer.id}`);
    raw[layer.id] = f32(`v_${layer.id}`);
  }
  if (columns.v_ice_fraction) raw.ice_fraction = f32('v_ice_fraction');
  return {
    n,
    h3: Array.from(columns.h3 as ArrayLike<string>),
    country: u16('c'),
    region: u16('r'),
    place: u16('p'),
    norm,
    raw,
    stab: u8('stab'),
  };
}
