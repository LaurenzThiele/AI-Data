/** Theme-score bars for the detail panel: plain HTML, one row per theme. */

export interface Bar {
  label: string;
  value: number;
  weight: number;
}

/** Bars scaled 0–1. The weakest theme that carries weight is marked; unweighted themes are muted. */
export function breakdownChart(bars: Bar[]): HTMLElement {
  const weighted = bars.filter((b) => b.weight > 0 && Number.isFinite(b.value));
  const weakest = weighted.length ? weighted.reduce((a, b) => (b.value < a.value ? b : a)) : null;
  const box = document.createElement('div');
  box.className = 'bars';
  for (const b of bars) {
    const row = document.createElement('div');
    row.className = `bar${b.weight > 0 ? '' : ' off'}${b === weakest ? ' weak' : ''}`;
    const v = Number.isFinite(b.value) ? b.value : 0;
    row.append(b.label);
    const bar = document.createElement('i');
    bar.style.width = `${Math.round(v * 100)}%`;
    const num = document.createElement('b');
    num.textContent = Number.isFinite(b.value) ? b.value.toFixed(2) : '–';
    row.append(bar, num);
    if (b === weakest) row.title = 'Weakest weighted theme';
    if (b.weight === 0) row.title = 'Weight 0: not counted';
    box.append(row);
  }
  return box;
}
