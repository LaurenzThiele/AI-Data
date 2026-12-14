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
  const res = await fetch(`${BASE}basemap.json`);
  if (!res.ok) throw new Error(`basemap.json: HTTP ${res.status}`);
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

/** Download a single-row-group Parquet file and return its row count and columns. */
async function readParquet(
  name: string,
  onProgress?: (f: number) => void,
): Promise<{ n: number; columns: Record<string, Column> }> {
  const res = await fetch(`${BASE}${name}`);
  if (!res.ok || !res.body) throw new Error(`${name}: HTTP ${res.status}`);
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
  return { n: Number(metadata.num_rows), columns };
}

/**
 * Load cells.parquet: everything the first render needs. Raw indicator values come later
 * from {@link loadValues}; until then `raw` is empty.
 */
export async function loadCells(onProgress?: (f: number) => void): Promise<Cells> {
  const { n, columns } = await readParquet('cells.parquet', onProgress);
  const u8 = (name: string) => Uint8Array.from(columns[name] as ArrayLike<number>);
  const u16 = (name: string) => Uint16Array.from(columns[name] as ArrayLike<number>);
  const norm: Record<string, Uint8Array> = {};
  for (const name of Object.keys(columns)) if (name.startsWith('n_')) norm[name.slice(2)] = u8(name);
  return {
    n,
    h3: Array.from(columns.h3 as ArrayLike<string>),
    country: u16('c'),
    region: u16('r'),
    place: u16('p'),
    norm,
    raw: {},
    stab: u8('stab'),
    excl: u8('x'),
  };
}

/** Load cells_values.parquet: raw indicator values keyed by layer id, same row order. */
export async function loadValues(): Promise<Record<string, Float32Array>> {
  const { columns } = await readParquet('cells_values.parquet');
  const raw: Record<string, Float32Array> = {};
  for (const name of Object.keys(columns)) {
    if (name.startsWith('v_')) raw[name.slice(2)] = Float32Array.from(columns[name] as ArrayLike<number>);
  }
  return raw;
}
