/** Factor-breakdown chart for the detail panel (Observable Plot). */
import * as Plot from '@observablehq/plot';

export interface Bar {
  label: string;
  value: number;
  weight: number;
}

export function breakdownChart(bars: Bar[], width: number): SVGSVGElement | HTMLElement {
  return Plot.plot({
    width,
    height: 26 * bars.length + 40,
    marginLeft: 140,
    marginRight: 36,
    style: { background: 'transparent', color: '#d9e2ec', fontSize: '12px' },
    x: { domain: [0, 1], label: 'theme score (0–1, higher is better) →', grid: true },
    y: { label: null, domain: bars.map((b) => b.label) },
    marks: [
      Plot.barX(bars, {
        y: 'label',
        x: 'value',
        fill: (d: Bar) => (d.weight > 0 ? '#35b779' : '#52606d'),
        fillOpacity: (d: Bar) => (d.weight > 0 ? 0.95 : 0.5),
        title: (d: Bar) => `${d.label}: ${d.value.toFixed(2)} (weight ${d.weight})`,
      }),
      Plot.text(bars, {
        y: 'label',
        x: 'value',
        text: (d: Bar) => d.value.toFixed(2),
        dx: 16,
        fill: '#d9e2ec',
      }),
      Plot.ruleX([0]),
    ],
  });
}
