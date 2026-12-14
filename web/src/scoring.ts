/**
 * Client-side scoring model. Mirrors dcsite.score.model in Python:
 * theme = mean of normalised indicators; score = Σ w·theme / Σ w; constraints exclude cells.
 */
import type { Cells, ConstraintMeta, ThemeMeta } from './types';

/** Mean normalised score (0–1) per theme, computed once after loading. */
export function themeScores(cells: Cells, themes: ThemeMeta[]): Record<string, Float32Array> {
  const out: Record<string, Float32Array> = {};
  for (const theme of themes) {
    const cols = theme.indicators.map((id) => cells.norm[id]).filter((c): c is Uint8Array => !!c);
    const arr = new Float32Array(cells.n);
    if (cols.length) {
      const k = 1 / (255 * cols.length);
      for (let i = 0; i < cells.n; i++) {
        let s = 0;
        for (const c of cols) s += c[i];
        arr[i] = s * k;
      }
    }
    out[theme.id] = arr;
  }
  return out;
}

/** Boolean mask (1 = excluded) for the active constraints, from the precomputed bits. */
export function exclusionMask(
  cells: Cells,
  constraints: ConstraintMeta[],
  active: ReadonlySet<string>,
): Uint8Array {
  let bits = 0;
  constraints.forEach((c, k) => {
    if (active.has(c.id)) bits |= 1 << k;
  });
  const mask = new Uint8Array(cells.n);
  if (bits) for (let i = 0; i < cells.n; i++) mask[i] = cells.excl[i] & bits ? 1 : 0;
  return mask;
}

/** Constraints (of the active ones) that cell i fails. */
export function failedConstraints<C extends { id: string }>(
  cells: Cells,
  constraints: C[],
  active: ReadonlySet<string>,
  i: number,
): C[] {
  return constraints.filter((c, k) => active.has(c.id) && (cells.excl[i] >> k) & 1);
}

/** Weighted score in [0, 1]; NaN where excluded. Throws if every weight is zero. */
export function weightedScore(
  themes: Record<string, Float32Array>,
  weights: Record<string, number>,
  excluded: Uint8Array,
): Float32Array {
  const ids = Object.keys(weights).filter((t) => weights[t] > 0 && themes[t]);
  const total = ids.reduce((s, t) => s + weights[t], 0);
  if (!ids.length || total <= 0) throw new Error('at least one theme weight must be positive');
  const n = excluded.length;
  const out = new Float32Array(n);
  const cols = ids.map((t) => themes[t]);
  const w = ids.map((t) => weights[t] / total);
  for (let i = 0; i < n; i++) {
    if (excluded[i]) {
      out[i] = NaN;
      continue;
    }
    let s = 0;
    for (let j = 0; j < cols.length; j++) s += cols[j][i] * w[j];
    out[i] = s;
  }
  return out;
}

/** Robust colour range: [p_lo, p_hi] quantiles of the finite scores. */
export function scoreRange(scores: Float32Array, lo = 0.02, hi = 0.995): [number, number] {
  const finite = scores.filter((v) => Number.isFinite(v)).sort();
  if (!finite.length) return [0, 1];
  const q = (p: number) => finite[Math.min(finite.length - 1, Math.floor(p * (finite.length - 1)))];
  const a = q(lo);
  const b = q(hi);
  return b > a ? [a, b] : [a, a + 1e-6];
}

export interface GroupRank {
  index: number;
  score: number;
  nScored: number;
  best: number;
}

/**
 * Rank groups (countries / regions) by the mean of their best 10 % of scored cells,
 * dropping groups with fewer than `minCells` scored cells. Same rule as the Python model.
 */
export function rankGroups(
  scores: Float32Array,
  groups: Uint16Array,
  nGroups: number,
  minCells = 3,
): GroupRank[] {
  const buckets: number[][] = Array.from({ length: nGroups }, () => []);
  for (let i = 0; i < scores.length; i++) {
    const s = scores[i];
    if (Number.isFinite(s)) buckets[groups[i]].push(s);
  }
  const out: GroupRank[] = [];
  buckets.forEach((vals, index) => {
    if (vals.length < minCells) return;
    vals.sort((a, b) => b - a);
    const k = Math.max(1, Math.ceil(0.1 * vals.length));
    let sum = 0;
    for (let j = 0; j < k; j++) sum += vals[j];
    out.push({ index, score: sum / k, nScored: vals.length, best: vals[0] });
  });
  return out.sort((a, b) => b.score - a.score);
}

export interface PlaceRank {
  place: number;
  cell: number;
  score: number;
}

/** Best cell per named place, top `n` places: "hotspots near <place>". */
export function topPlaces(
  scores: Float32Array,
  place: Uint16Array,
  n = 20,
  within?: { groups: Uint16Array; index: number },
): PlaceRank[] {
  const best = new Map<number, PlaceRank>();
  for (let i = 0; i < scores.length; i++) {
    const s = scores[i];
    if (!Number.isFinite(s)) continue;
    if (within && within.groups[i] !== within.index) continue;
    const cur = best.get(place[i]);
    if (!cur || s > cur.score) best.set(place[i], { place: place[i], cell: i, score: s });
  }
  return [...best.values()].sort((a, b) => b.score - a.score).slice(0, n);
}

/** Rank of cell `i` among scored cells of the same group (1 = best), or null if unscored. */
export function rankWithin(scores: Float32Array, groups: Uint16Array, i: number): number | null {
  const s = scores[i];
  if (!Number.isFinite(s)) return null;
  let rank = 1;
  for (let j = 0; j < scores.length; j++) {
    if (groups[j] === groups[i] && scores[j] > s) rank++;
  }
  return rank;
}

/** Mean of each theme over a group's top-decile cells (by current score): the country profile. */
export function groupThemeProfile(
  scores: Float32Array,
  groups: Uint16Array,
  index: number,
  themes: Record<string, Float32Array>,
): Record<string, number> {
  const members: number[] = [];
  for (let i = 0; i < scores.length; i++) {
    if (groups[i] === index && Number.isFinite(scores[i])) members.push(i);
  }
  members.sort((a, b) => scores[b] - scores[a]);
  const top = members.slice(0, Math.max(1, Math.ceil(0.1 * members.length)));
  const out: Record<string, number> = {};
  for (const [id, arr] of Object.entries(themes)) {
    out[id] = top.length ? top.reduce((sum, i) => sum + arr[i], 0) / top.length : NaN;
  }
  return out;
}

/** 1-based global rank of cell `i` among scored cells (1 = best). */
export function cellRank(scores: Float32Array, i: number): number | null {
  const s = scores[i];
  if (!Number.isFinite(s)) return null;
  let r = 1;
  for (let j = 0; j < scores.length; j++) if (scores[j] > s) r++;
  return r;
}
