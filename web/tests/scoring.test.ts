import { describe, expect, it } from 'vitest';
import {
  cellRank,
  exclusionMask,
  failedConstraints,
  groupThemeProfile,
  rankGroups,
  rankWithin,
  scoreRange,
  themeScores,
  topPlaces,
  weightedScore,
} from '../src/scoring';
import type { Cells } from '../src/types';

function cells(): Cells {
  return {
    n: 4,
    h3: ['a', 'b', 'c', 'd'],
    country: new Uint16Array([0, 0, 1, 1]),
    region: new Uint16Array([0, 1, 2, 3]),
    place: new Uint16Array([0, 0, 1, 2]),
    norm: {
      x: new Uint8Array([255, 0, 128, 255]),
      y: new Uint8Array([255, 255, 0, 0]),
      z: new Uint8Array([0, 0, 255, 255]),
    },
    raw: { x: new Float32Array([1, 5, 10, 20]) },
    stab: new Uint8Array(4),
    // bit 0: x > 8; bit 1: x < 2
    excl: new Uint8Array([2, 0, 1, 1]),
  };
}

const themes = [
  { id: 'A', label: 'A', indicators: ['x', 'y'] },
  { id: 'B', label: 'B', indicators: ['z'] },
];

describe('themeScores', () => {
  it('averages normalised indicators within a theme', () => {
    const t = themeScores(cells(), themes);
    expect(t.A[0]).toBeCloseTo(1);
    expect(t.A[1]).toBeCloseTo(0.5);
    expect(t.B[2]).toBeCloseTo(1);
  });
});

describe('exclusionMask', () => {
  it('applies only active constraints', () => {
    const cs = [
      { id: 'hi', label: '', indicator: 'x', op: '>' as const, value: 8, default: true },
      { id: 'lo', label: '', indicator: 'x', op: '<' as const, value: 2, default: true },
    ];
    expect([...exclusionMask(cells(), cs, new Set(['hi']))]).toEqual([0, 0, 1, 1]);
    expect([...exclusionMask(cells(), cs, new Set(['hi', 'lo']))]).toEqual([1, 0, 1, 1]);
    expect([...exclusionMask(cells(), cs, new Set())]).toEqual([0, 0, 0, 0]);
  });

  it('lists the active constraints a cell fails', () => {
    const cs = [
      { id: 'hi', label: '', indicator: 'x', op: '>' as const, value: 8, default: true },
      { id: 'lo', label: '', indicator: 'x', op: '<' as const, value: 2, default: true },
    ];
    expect(failedConstraints(cells(), cs, new Set(['hi', 'lo']), 0).map((c) => c.id)).toEqual(['lo']);
    expect(failedConstraints(cells(), cs, new Set(['hi']), 0)).toEqual([]);
    expect(failedConstraints(cells(), cs, new Set(['hi']), 3).map((c) => c.id)).toEqual(['hi']);
  });
});

describe('weightedScore', () => {
  it('normalises weights and marks excluded cells NaN', () => {
    const t = themeScores(cells(), themes);
    const s = weightedScore(t, { A: 3, B: 1 }, new Uint8Array([0, 0, 0, 1]));
    expect(s[0]).toBeCloseTo(0.75);
    expect(Number.isNaN(s[3])).toBe(true);
  });
  it('rejects all-zero weights', () => {
    const t = themeScores(cells(), themes);
    expect(() => weightedScore(t, { A: 0, B: 0 }, new Uint8Array(4))).toThrow();
  });
});

describe('rankings', () => {
  it('ranks groups by best-decile mean with a minimum size', () => {
    const scores = new Float32Array([0.9, 0.1, 0.5, NaN]);
    const r = rankGroups(scores, new Uint16Array([0, 0, 1, 1]), 2, 1);
    expect(r.map((g) => g.index)).toEqual([0, 1]);
    expect(r[0].score).toBeCloseTo(0.9);
    expect(rankGroups(scores, new Uint16Array([0, 0, 1, 1]), 2, 2).length).toBe(1);
  });
  it('keeps the best cell per place', () => {
    const p = topPlaces(new Float32Array([0.2, 0.8, 0.5, NaN]), new Uint16Array([0, 0, 1, 2]), 5);
    expect(p).toEqual([
      { place: 0, cell: 1, score: expect.closeTo(0.8) },
      { place: 1, cell: 2, score: expect.closeTo(0.5) },
    ]);
  });
  it('computes cell rank and a robust range', () => {
    const s = new Float32Array([0.2, 0.8, 0.5, NaN]);
    expect(cellRank(s, 1)).toBe(1);
    expect(cellRank(s, 0)).toBe(3);
    expect(cellRank(s, 3)).toBeNull();
    const [a, b] = scoreRange(s, 0, 1);
    expect(a).toBeCloseTo(0.2);
    expect(b).toBeCloseTo(0.8);
  });
});

describe('country focus helpers', () => {
  const scores = new Float32Array([0.9, 0.5, 0.7, NaN, 0.6]);
  const groups = new Uint16Array([0, 0, 1, 1, 1]);
  const place = new Uint16Array([0, 1, 2, 3, 4]);

  it('topPlaces can be limited to one group', () => {
    const within = topPlaces(scores, place, 5, { groups, index: 1 });
    expect(within.map((p) => p.cell)).toEqual([2, 4]);
    expect(topPlaces(scores, place, 1)[0].cell).toBe(0);
  });

  it('rankWithin ranks a cell inside its own group', () => {
    expect(rankWithin(scores, groups, 2)).toBe(1);
    expect(rankWithin(scores, groups, 4)).toBe(2);
    expect(rankWithin(scores, groups, 3)).toBeNull();
  });

  it('groupThemeProfile averages the group top decile', () => {
    const themes = { a: new Float32Array([0.1, 0.2, 0.3, 0.4, 0.5]) };
    // group 1 has two scored cells; the top 10 % rounds up to its best cell (index 2)
    expect(groupThemeProfile(scores, groups, 1, themes).a).toBeCloseTo(0.3);
    expect(Number.isNaN(groupThemeProfile(scores, groups, 7, themes).a)).toBe(true);
  });
});
