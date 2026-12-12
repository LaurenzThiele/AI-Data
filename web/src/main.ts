/** App entry: load data, wire controls, keep map, rankings and detail panel in sync. */
import { cellToLatLng } from 'h3-js';
import { breakdownChart } from './chart';
import { cssGradient } from './colors';
import { loadAiSites, loadBasemap, loadCells, loadMeta } from './data';
import { createMap, type HexMap } from './map';
import {
  cellRank,
  exclusionMask,
  rankGroups,
  scoreRange,
  themeScores,
  topPlaces,
  weightedScore,
} from './scoring';
import '@fontsource-variable/archivo/wdth.css';
import './styles.css';
import type { AiSite, Cells, Meta } from './types';

interface State {
  weights: Record<string, number>;
  active: Set<string>;
  preset: string | null;
  selected: number | null;
  scores: Float32Array;
  range: [number, number];
  showSites: boolean;
}

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const fmt = (v: number, digits = 2) =>
  Math.abs(v) >= 1000 ? Math.round(v).toLocaleString('en') : v.toFixed(digits);

function escapeHtml(s: string): string {
  return s.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
}

async function main(): Promise<void> {
  const loadingText = $('loading-text');
  const [meta, basemap, sites] = await Promise.all([loadMeta(), loadBasemap(), loadAiSites()]);
  const cells = await loadCells(meta, (f) => {
    loadingText.textContent = `Loading 80,000 hexagons… ${Math.round(f * 100)} %`;
    $('loading-bar').style.width = `${Math.round(f * 100)}%`;
  });
  const themes = themeScores(cells, meta.themes);
  const balanced = meta.presets.find((p) => p.id === 'balanced') ?? meta.presets[0];
  const state: State = {
    weights: { ...balanced.weights },
    active: new Set(meta.constraints.filter((c) => c.default).map((c) => c.id)),
    preset: balanced.id,
    selected: null,
    scores: new Float32Array(cells.n),
    range: [0, 1],
    showSites: sites.length > 0,
  };

  const hexMap = createMap($('map'), basemap, cells.h3, select, hover, sites, siteHover);
  setupSites(sites, state, () => redraw(state.selected));
  $('legend').querySelector<HTMLElement>('.legend-bar')!.style.background = cssGradient();

  buildPresets(meta, state, recompute);
  buildWeights(meta, state, recompute);
  buildConstraints(meta, state, recompute);
  buildTabs();
  buildAbout(meta);
  setupSheet(hexMap);
  $('close-detail').addEventListener('click', () => select(null));
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && state.selected !== null) select(null);
  });

  function recompute(): void {
    const t0 = performance.now();
    const excluded = exclusionMask(cells, meta.constraints, state.active);
    const total = Object.values(state.weights).reduce((a, b) => a + b, 0);
    state.scores =
      total > 0 ? weightedScore(themes, state.weights, excluded) : new Float32Array(cells.n).fill(NaN);
    state.range = scoreRange(state.scores);
    const t1 = performance.now();
    renderRankings(meta, cells, state, hexMap, select);
    redraw(state.selected);
    $('leg-lo').textContent = state.range[0].toFixed(2);
    $('leg-hi').textContent = state.range[1].toFixed(2);
    if (state.selected !== null) renderDetail(meta, cells, themes, state);
    renderReadout(meta, cells, state);
    $('perf').textContent = `scored ${cells.n.toLocaleString('en')} cells in ${(t1 - t0).toFixed(0)} ms`;
    syncPresetButtons(meta, state);
  }

  function select(i: number | null): void {
    state.selected = i;
    const panel = $('detail');
    panel.hidden = i === null;
    redraw(i);
    if (i !== null) renderDetail(meta, cells, themes, state);
    renderReadout(meta, cells, state);
  }

  function redraw(selected: number | null): void {
    hexMap.update({
      scores: state.scores,
      range: state.range,
      selected,
      showExcluded: true,
      showSites: state.showSites,
    });
  }

  function siteHover(site: AiSite | null, x: number, y: number): void {
    const tip = $('tooltip');
    if (site === null) {
      tip.hidden = true;
      return;
    }
    const facts = [
      site.powerMw !== null ? `${fmt(site.powerMw, 1)} MW` : null,
      site.h100e !== null ? `${Math.round(site.h100e).toLocaleString('en')} H100e` : null,
      site.since ? `operational ${site.since}` : null,
    ].filter(Boolean);
    tip.hidden = false;
    tip.style.left = `${x + 14}px`;
    tip.style.top = `${y + 14}px`;
    tip.innerHTML = `<strong>${escapeHtml(site.name)}</strong><br>${escapeHtml(site.owner)} · ${escapeHtml(
      site.country,
    )}<br>${escapeHtml(facts.join(' · '))}${
      site.n > 1 ? `<br><span class="muted">${site.n - 1} more Epoch entr${site.n > 2 ? 'ies' : 'y'} at this location</span>` : ''
    }${site.certainty && site.certainty !== 'Confirmed' ? `<br><span class="muted">certainty: ${escapeHtml(site.certainty)}</span>` : ''}`;
  }

  function hover(i: number | null, x: number, y: number): void {
    const tip = $('tooltip');
    if (i === null) {
      tip.hidden = true;
      return;
    }
    const s = state.scores[i];
    tip.hidden = false;
    tip.style.left = `${x + 14}px`;
    tip.style.top = `${y + 14}px`;
    tip.innerHTML = `<strong>${escapeHtml(meta.places[cells.place[i]])}</strong> · ${escapeHtml(
      meta.countries[cells.country[i]],
    )}<br>${Number.isFinite(s) ? `score ${s.toFixed(3)}` : 'excluded by constraints'}`;
  }

  recompute();
  $('loading').hidden = true;
}

function buildPresets(meta: Meta, state: State, recompute: () => void): void {
  const box = $('presets');
  for (const p of meta.presets) {
    const b = document.createElement('button');
    b.className = 'chip';
    b.dataset.preset = p.id;
    b.textContent = p.label.replace(' (equal weights)', '');
    b.setAttribute('aria-pressed', 'false');
    b.addEventListener('click', () => {
      const from = { ...state.weights };
      state.weights = { ...p.weights };
      state.preset = p.id;
      recompute();
      slideFaders(from, p.weights);
    });
    box.append(b);
  }
}

/** The one choreographed moment: faders glide to a preset's weights (skipped under reduced motion). */
function slideFaders(from: Record<string, number>, to: Record<string, number>): void {
  const inputs = Object.keys(to)
    .map((t) => [t, document.querySelector<HTMLInputElement>(`input[data-theme="${t}"]`)] as const)
    .filter((x): x is readonly [string, HTMLInputElement] => x[1] !== null);
  const set = (f: number) => {
    for (const [t, input] of inputs) {
      const a = from[t] ?? to[t];
      const v = f >= 1 ? to[t] : a + (to[t] - a) * f;
      input.value = String(v);
      const out = input.parentElement?.querySelector('output');
      if (out) out.textContent = String(f >= 1 ? to[t] : Math.round(v * 2) / 2);
    }
  };
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return set(1);
  const t0 = performance.now();
  const ms = 420;
  const ease = (x: number) => 1 - Math.pow(1 - x, 3);
  const step = (now: number) => {
    const f = Math.min(1, (now - t0) / ms);
    set(f < 1 ? ease(f) : 1);
    if (f < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

function renderReadout(meta: Meta, cells: Cells, state: State): void {
  const scored = state.scores.reduce((n, v) => (Number.isFinite(v) ? n + 1 : n), 0);
  const preset = meta.presets.find((p) => p.id === state.preset);
  const weights = preset ? `${preset.label.replace(' (equal weights)', '').toLowerCase()} weights` : 'your weights';
  let i = state.selected;
  let note: string;
  if (i === null) {
    const best = topPlaces(state.scores, cells.place, 1)[0];
    if (!best) {
      $('ro-score').textContent = '–';
      $('ro-place').textContent = 'No hexagon is scored';
      $('ro-note').textContent = 'Every theme weight is 0 or every cell is excluded.';
      return;
    }
    i = best.cell;
    note = `best hexagon of ${scored.toLocaleString('en')} scored, ${weights}`;
  } else {
    const rank = cellRank(state.scores, i);
    note = rank ? `rank ${rank.toLocaleString('en')} of ${scored.toLocaleString('en')} scored, ${weights}` : 'excluded by an active constraint';
  }
  const s = state.scores[i];
  $('ro-score').textContent = Number.isFinite(s) ? s.toFixed(3) : '–';
  $('ro-place').textContent = `near ${meta.places[cells.place[i]]}, ${meta.countries[cells.country[i]]}`;
  $('ro-note').textContent = note;
}

function syncPresetButtons(meta: Meta, state: State): void {
  const match = meta.presets.find((p) =>
    Object.entries(p.weights).every(([t, w]) => Math.abs((state.weights[t] ?? 0) - w) < 1e-9),
  );
  state.preset = match?.id ?? null;
  document.querySelectorAll<HTMLButtonElement>('#presets .chip').forEach((b) => {
    b.setAttribute('aria-pressed', String(b.dataset.preset === state.preset));
  });
}

function buildWeights(meta: Meta, state: State, recompute: () => void): void {
  const box = $('weights');
  let pending = 0;
  for (const theme of meta.themes) {
    const row = document.createElement('div');
    row.className = 'slider';
    const id = `w-${theme.id}`;
    const names = theme.indicators
      .map((i) => meta.layers.find((l) => l.id === i)?.name ?? i)
      .join('; ');
    row.innerHTML = `<label for="${id}" title="${escapeHtml(names)}">${escapeHtml(theme.label)}</label>
      <input id="${id}" type="range" min="0" max="5" step="0.5" value="${state.weights[theme.id] ?? 1}"
        data-theme="${theme.id}" aria-describedby="${id}-v" />
      <output id="${id}-v">${state.weights[theme.id] ?? 1}</output>`;
    const input = row.querySelector('input')!;
    const out = row.querySelector('output')!;
    const sync = () => {
      out.textContent = input.value;
    };
    input.addEventListener('sync', sync);
    input.addEventListener('input', () => {
      state.weights[theme.id] = Number(input.value);
      sync();
      cancelAnimationFrame(pending);
      pending = requestAnimationFrame(recompute);
    });
    box.append(row);
  }
}

function buildConstraints(meta: Meta, state: State, recompute: () => void): void {
  const box = $('constraints');
  for (const c of meta.constraints) {
    const id = `c-${c.id}`;
    const row = document.createElement('label');
    row.className = 'toggle';
    row.htmlFor = id;
    row.innerHTML = `<input type="checkbox" id="${id}" ${state.active.has(c.id) ? 'checked' : ''} />
      <span>${escapeHtml(c.label)}</span>`;
    row.querySelector('input')!.addEventListener('change', (e) => {
      if ((e.target as HTMLInputElement).checked) state.active.add(c.id);
      else state.active.delete(c.id);
      recompute();
    });
    box.append(row);
  }
}

function setupSites(sites: AiSite[], state: State, redraw: () => void): void {
  const input = $<HTMLInputElement>('show-sites');
  const row = $('sites-toggle');
  if (!sites.length) {
    row.hidden = true;
    $('legend-sites').hidden = true;
    return;
  }
  $('sites-count').textContent = sites.length.toLocaleString('en');
  input.checked = state.showSites;
  input.addEventListener('change', () => {
    state.showSites = input.checked;
    $('legend-sites').hidden = !input.checked;
    redraw();
  });
}

function buildTabs(): void {
  const tabs = [
    ['tab-places', 'rank-places'],
    ['tab-countries', 'rank-countries'],
  ] as const;
  for (const [tabId, panelId] of tabs) {
    $(tabId).addEventListener('click', () => {
      for (const [t, p] of tabs) {
        $(t).setAttribute('aria-selected', String(t === tabId));
        $(p).hidden = p !== panelId;
      }
    });
  }
}

function renderRankings(
  meta: Meta,
  cells: Cells,
  state: State,
  hexMap: HexMap,
  select: (i: number | null) => void,
): void {
  const places = topPlaces(state.scores, cells.place, meta.ranking.top_n);
  const ol = $('rank-places');
  ol.replaceChildren(
    ...places.map((p) => {
      const li = document.createElement('li');
      const b = document.createElement('button');
      b.innerHTML = `<span class="name">near ${escapeHtml(meta.places[p.place])}</span>
        <span class="sub">${escapeHtml(meta.regions[cells.region[p.cell]])}, ${escapeHtml(
          meta.countries[cells.country[p.cell]],
        )}</span><span class="score">${p.score.toFixed(3)}</span>`;
      b.addEventListener('click', () => {
        const [lat, lon] = cellToLatLng(cells.h3[p.cell]);
        hexMap.flyTo(lon, lat, 5);
        select(p.cell);
      });
      li.append(b);
      return li;
    }),
  );
  const countries = rankGroups(
    state.scores,
    cells.country,
    meta.countries.length,
    meta.ranking.min_cells_region,
  ).slice(0, 25);
  $('rank-countries').replaceChildren(
    ...countries.map((g) => {
      const li = document.createElement('li');
      li.innerHTML = `<div class="row"><span class="name">${escapeHtml(meta.countries[g.index])}</span>
        <span class="sub">${g.nScored} scored cells</span><span class="score">${g.score.toFixed(3)}</span></div>`;
      return li;
    }),
  );
}

function renderDetail(
  meta: Meta,
  cells: Cells,
  themes: Record<string, Float32Array>,
  state: State,
): void {
  const i = state.selected;
  if (i === null) return;
  const s = state.scores[i];
  const rank = cellRank(state.scores, i);
  const scored = state.scores.reduce((n, v) => (Number.isFinite(v) ? n + 1 : n), 0);
  const [lat, lon] = cellToLatLng(cells.h3[i]);
  const failing = meta.constraints.filter((c) => {
    if (!state.active.has(c.id)) return false;
    const v = cells.raw[c.indicator]?.[i];
    return v !== undefined && ({ '>': v > c.value, '<': v < c.value, '>=': v >= c.value, '<=': v <= c.value })[c.op];
  });
  const body = $('detail-body');
  const stab = Math.round((cells.stab[i] / 255) * 100);
  body.innerHTML = `
    <p class="eyebrow">Hexagon ${escapeHtml(cells.h3[i])}, ${lat.toFixed(2)}°, ${lon.toFixed(2)}°</p>
    <h2>near ${escapeHtml(meta.places[cells.place[i]])}</h2>
    <p class="sub">${escapeHtml(meta.regions[cells.region[i]])}, ${escapeHtml(meta.countries[cells.country[i]])}</p>
    <div class="hero-metric"><span class="big">${Number.isFinite(s) ? s.toFixed(3) : '–'}</span><span class="lbl">score, 0 to 1</span></div>
    <p class="support">${
      rank ? `Rank ${rank.toLocaleString('en')} of ${scored.toLocaleString('en')} scored hexagons.` : 'Not ranked: excluded.'
    } In the global top 5&nbsp;% under ${stab}&nbsp;% of 2,000 random weightings.</p>
    ${failing.length ? `<p class="warn">Excluded: ${failing.map((c) => escapeHtml(c.label)).join('; ')}</p>` : ''}
    <h3>Theme scores</h3>
    <div id="chart"></div>
    <p class="bars-note">Yellow marks the weakest theme you weight; grey themes have weight 0.</p>
    <h3>Indicator values</h3>
    <table class="raw"><thead><tr><th>Indicator</th><th>Value</th><th title="Percentile among land cells; 100 = most favourable">Pct.</th></tr></thead><tbody>
    ${meta.layers
      .map(
        (l) => `<tr><td title="${escapeHtml(l.description)}">${escapeHtml(l.name)}</td>
        <td>${fmt(cells.raw[l.id][i])} <span class="unit">${escapeHtml(l.units)}</span></td>
        <td>${Math.round((cells.norm[l.id][i] / 255) * 100)}</td></tr>`,
      )
      .join('')}
    </tbody></table>`;
  const bars = meta.themes.map((t) => ({
    label: t.label,
    value: themes[t.id][i],
    weight: state.weights[t.id] ?? 0,
  }));
  $('chart').append(breakdownChart(bars));
}

function buildAbout(meta: Meta): void {
  const dialog = $<HTMLDialogElement>('about');
  $('open-about').addEventListener('click', () => dialog.showModal());
  $('about-body').innerHTML = `
    <p>This explorer scores <strong>${meta.n_cells.toLocaleString('en')}</strong> land hexagons
    (H3 resolution ${meta.resolution}, ~1,770 km² each) on ${meta.layers.length} open indicators grouped into
    ${meta.themes.length} themes. Each indicator is converted to a percentile (1 = most favourable),
    averaged within its theme, and the themes are combined with your weights. Hard constraints remove
    cells that are unbuildable or extremely risky.</p>
    <h3>Indicators</h3>
    <ul>${meta.layers
      .map((l) => `<li><strong>${escapeHtml(l.name)}</strong> (${escapeHtml(l.units)}): ${escapeHtml(l.description)}</li>`)
      .join('')}</ul>
    <h3>Read with care</h3>
    <p>Some inputs are still proxies (connectivity, the coastal flood term, solar north of 65°N) because the reference datasets were
    not reachable from the build environment; weights are subjective, which is why rank stability is
    shown. See the methodology and limitations in the project repository (<code>docs/methodology.md</code>).</p>
    <h3>Data attribution</h3>
    <ul class="small">${meta.attribution.map((a) => `<li>${escapeHtml(a)}</li>`).join('')}</ul>
    <p class="small muted">Version ${escapeHtml(meta.version)} · code MIT-licensed.</p>`;
}

function setupSheet(hexMap: HexMap): void {
  const btn = $('toggle-panel');
  btn.addEventListener('click', () => {
    const body = $('sidebar-body');
    const open = body.hidden;
    body.hidden = !open;
    btn.setAttribute('aria-expanded', String(open));
    btn.textContent = open ? 'Hide controls' : 'Show controls';
    hexMap.resize();
  });
}

main().catch((err: unknown) => {
  console.error(err);
  $('loading-text').textContent = `Failed to load data: ${String(err)}`;
});
