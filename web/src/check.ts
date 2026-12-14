/** Minimal loader page: verifies the exported assets parse and match docs/web-data-format.md. */
import { loadCells, loadMeta, loadValues } from "./data";
import { cellRank, exclusionMask, themeScores, weightedScore } from "./scoring";

const out = document.getElementById("out") as HTMLElement;

function row(label: string, value: string, ok = true): string {
  return `<tr><th>${label}</th><td class="${ok ? "ok" : "bad"}">${value}</td></tr>`;
}

async function main(): Promise<void> {
  const t0 = performance.now();
  const [meta, cells] = await Promise.all([loadMeta(), loadCells()]);
  Object.assign(cells.raw, await loadValues());
  const tLoad = performance.now() - t0;
  const rows: string[] = [];
  rows.push(
    row("version / resolution", `${meta.version} / res ${meta.resolution}`),
  );
  rows.push(
    row(
      "cells",
      `${cells.n.toLocaleString()} (meta says ${meta.n_cells.toLocaleString()})`,
      cells.n === meta.n_cells,
    ),
  );
  rows.push(
    row(
      "layers",
      meta.layers.map((l) => l.id).join(", "),
      meta.layers.length > 0,
    ),
  );
  const badIdx = Array.from(cells.country).filter(
    (c) => c >= meta.countries.length,
  ).length;
  rows.push(
    row(
      "country indices in range",
      badIdx === 0 ? "yes" : `${badIdx} out of range`,
      badIdx === 0,
    ),
  );
  // The precomputed exclusion bits must agree with the raw values they were derived from.
  let bitMismatch = 0;
  meta.constraints.forEach((c, k) => {
    const v = cells.raw[c.indicator];
    if (!v) return;
    const cmp = { ">": (a: number) => a > c.value, "<": (a: number) => a < c.value, ">=": (a: number) => a >= c.value, "<=": (a: number) => a <= c.value }[c.op];
    // Values are rounded to 4 significant digits; the bits come from the exact values, so a
    // cell within rounding distance of the threshold may legitimately disagree.
    const band = Math.abs(c.value) * 5e-4;
    for (let i = 0; i < cells.n; i++) {
      if (Math.abs(v[i] - c.value) <= band) continue;
      if (cmp(v[i]) !== Boolean((cells.excl[i] >> k) & 1)) bitMismatch++;
    }
  });
  rows.push(
    row(
      "exclusion bits match values",
      bitMismatch === 0 ? "yes" : `${bitMismatch} mismatches`,
      bitMismatch === 0,
    ),
  );
  const balanced = meta.presets[0];
  const t1 = performance.now();
  const themes = themeScores(cells, meta.themes);
  const excluded = exclusionMask(
    cells,
    meta.constraints,
    new Set(meta.constraints.filter((c) => c.default).map((c) => c.id)),
  );
  const score = weightedScore(themes, balanced.weights, excluded);
  const tScore = performance.now() - t1;
  let best = -1;
  for (let i = 0; i < cells.n; i++)
    if (!Number.isNaN(score[i]) && (best < 0 || score[i] > score[best]))
      best = i;
  const rank = cellRank(score, best);
  rows.push(
    row(
      "excluded by default constraints",
      `${Array.from(excluded).filter(Boolean).length.toLocaleString()} cells`,
    ),
  );
  rows.push(
    row(
      `top cell (${balanced.label})`,
      `${cells.h3[best]}, near ${meta.places[cells.place[best]]}, ${meta.countries[cells.country[best]]}, score ${score[best].toFixed(3)}, rank ${rank}`,
      rank === 1,
    ),
  );
  rows.push(
    row(
      "load / score time",
      `${tLoad.toFixed(0)} ms / ${tScore.toFixed(1)} ms`,
      tScore < 100,
    ),
  );
  out.innerHTML = `<table>${rows.join("")}</table>`;
}

main().catch((e: unknown) => {
  out.innerHTML = `<p class="bad">Failed: ${String(e)}</p>`;
});
