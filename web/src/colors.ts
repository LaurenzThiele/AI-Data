/** Perceptually uniform, colour-blind-safe sequential palette (viridis), as a 256-entry LUT. */

// Viridis anchor colours (matplotlib), interpolated linearly in sRGB at 9 stops.
const STOPS: [number, number, number][] = [
  [68, 1, 84], [72, 40, 120], [62, 74, 137], [49, 104, 142], [38, 130, 142],
  [31, 158, 137], [53, 183, 121], [109, 205, 89], [180, 222, 44], [253, 231, 37],
];

export const VIRIDIS: [number, number, number][] = Array.from({ length: 256 }, (_, i) => {
  const t = (i / 255) * (STOPS.length - 1);
  const k = Math.min(STOPS.length - 2, Math.floor(t));
  const f = t - k;
  const a = STOPS[k];
  const b = STOPS[k + 1];
  return [0, 1, 2].map((c) => Math.round(a[c] + (b[c] - a[c]) * f)) as [number, number, number];
});

export const EXCLUDED_COLOR: [number, number, number, number] = [120, 128, 140, 110];

export function colorFor(t: number): [number, number, number] {
  const i = Math.max(0, Math.min(255, Math.round(t * 255)));
  return VIRIDIS[i];
}

export function cssGradient(): string {
  const stops = STOPS.map((c, i) => `rgb(${c.join(',')}) ${(i / (STOPS.length - 1)) * 100}%`);
  return `linear-gradient(90deg, ${stops.join(', ')})`;
}
