/** App entry: load data, wire controls, keep map, rankings and detail panel in sync. */
import { cellToLatLng } from 'h3-js';
import { breakdownChart } from './chart';
import { cssGradient } from './colors';
import { loadAiSites, loadBasemap, loadCells, loadCountryNotes, loadMeta, loadValues } from './data';
import { createMap, type HexMap } from './map';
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
} from './scoring';
import '@fontsource-variable/archivo/wdth.css';
import './styles.css';
import type { AiSite, Cells, CountryNotes, Meta } from './types';

interface State {
  weights: Record<string, number>;
  active: Set<string>;
  preset: string | null;
  selected: number | null;
  scores: Float32Array;
  range: [number, number];
  showSites: boolean;
  /** Country index in focus, or null for the whole world. */
  focus: number | null;
}

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const fmt = (v: number, digits = 2) =>
  Math.abs(v) >= 1000 ? Math.round(v).toLocaleString('en') : v.toFixed(digits);

function escapeHtml(s: string): string {
  return s.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
}

async function main(): Promise<void> {
  const loadingText = $('loading-text');
  // All downloads start at once; cells.parquet does not wait for the metadata.
  const [meta, basemap, sites, notes, cells] = await Promise.all([
    loadMeta(),
    loadBasemap(),
    loadAiSites(),
    loadCountryNotes(),
    loadCells((f) => {
      loadingText.textContent = `Loading 80,000 hexagons… ${Math.round(f * 100)} %`;
      $('loading-bar').style.width = `${Math.round(f * 100)}%`;
    }),
  ]);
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
    focus: null,
  };

  // A click on a hexagon zooms in and centres it next to the details panel.
  // Select first: on phones opening the panel tucks the controls away and resizes the map.
  const pick = (i: number | null): void => {
    select(i);
    if (i !== null) centerCell(i);
  };
  const hexMap = createMap($('map'), basemap, cells.h3, cells.country, pick, hover, sites, siteHover);
  function centerCell(i: number): void {
    const [lat, lon] = cellToLatLng(cells.h3[i]);
    hexMap.centerOn(lon, lat);
  }
  setupSites(sites, state, () => redraw(state.selected));
  $('legend').querySelector<HTMLElement>('.legend-bar')!.style.background = cssGradient();

  buildPresets(meta, state, recompute);
  buildWeights(meta, state, recompute);
  buildConstraints(meta, state, recompute);
  buildTabs([
    ['tab-places', 'rank-places'],
    ['tab-countries', 'rank-countries'],
  ]);
  buildTabs([
    ['tab-presets', 'pane-presets'],
    ['tab-exclude', 'pane-exclude'],
  ]);
  buildAbout(meta);
  const sheet = setupSheet(hexMap);
  buildCountryPicker(meta, cells, setFocus);
  $('close-detail').addEventListener('click', closePanel);
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && !($<HTMLDialogElement>('about').open)) closePanel();
  });

  /** Close the cell detail (back to the country panel if one is in focus), else leave the country. */
  function closePanel(): void {
    if (state.selected !== null) select(null);
    else if (state.focus !== null) setFocus(null);
  }

  function setFocus(index: number | null): void {
    state.focus = index;
    state.selected = null;
    const input = $<HTMLInputElement>('country-pick');
    input.value = index === null ? '' : meta.countries[index];
    $('clear-focus').hidden = index === null;
    $('tab-places').textContent = index === null ? 'Best hexagons' : `Best in ${meta.countries[index]}`;
    $('tab-places').click();
    renderRankings(meta, cells, state, hexMap, select, setFocus);
    redraw(null);
    renderPanel();
    renderReadout(meta, cells, state);
    // After renderPanel: the map may have been resized for the panel.
    if (index === null) hexMap.flyTo(10, 30, 1.4);
    else {
      const b = countryBounds(cells, index);
      if (b) hexMap.fitBounds(...b);
    }
  }

  function renderPanel(): void {
    const panel = $('detail');
    if (state.selected !== null) {
      panel.hidden = false;
      renderDetail(meta, cells, themes, state, () => select(null));
    } else if (state.focus !== null) {
      panel.hidden = false;
      renderCountry(meta, cells, themes, state, sites, notes, (i) => {
        select(i);
        centerCell(i);
      });
    } else {
      panel.hidden = true;
    }
    // Phones: the panel takes the bottom of the screen and the map shrinks above it.
    const was = $('app').classList.contains('panel-open');
    $('app').classList.toggle('panel-open', !panel.hidden);
    sheet.panelOpen(!panel.hidden);
    if (was === panel.hidden) hexMap.resize();
  }

  function recompute(): void {
    const t0 = performance.now();
    const excluded = exclusionMask(cells, meta.constraints, state.active);
    const total = Object.values(state.weights).reduce((a, b) => a + b, 0);
    state.scores =
      total > 0 ? weightedScore(themes, state.weights, excluded) : new Float32Array(cells.n).fill(NaN);
    state.range = scoreRange(state.scores);
    const t1 = performance.now();
    renderRankings(meta, cells, state, hexMap, select, setFocus);
    redraw(state.selected);
    $('leg-lo').textContent = state.range[0].toFixed(2);
    $('leg-hi').textContent = state.range[1].toFixed(2);
    renderPanel();
    renderReadout(meta, cells, state);
    $('perf').textContent = `scored ${cells.n.toLocaleString('en')} cells in ${(t1 - t0).toFixed(0)} ms`;
    syncPresetButtons(meta, state);
    $('tab-exclude').textContent = state.active.size ? `Exclude (${state.active.size})` : 'Exclude';
  }

  function select(i: number | null): void {
    state.selected = i;
    redraw(i);
    renderPanel();
    renderReadout(meta, cells, state);
  }

  function redraw(selected: number | null): void {
    hexMap.update({
      scores: state.scores,
      range: state.range,
      selected,
      showExcluded: true,
      showSites: state.showSites,
      focus: state.focus,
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
    tip.innerHTML = `<strong>${escapeHtml(site.name)}</strong><br>${escapeHtml(site.owner)}, ${escapeHtml(
      site.country,
    )}<br>${escapeHtml(facts.join(', '))}${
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
    tip.innerHTML = `<strong>near ${escapeHtml(meta.places[cells.place[i]])}</strong>, ${escapeHtml(
      meta.countries[cells.country[i]],
    )}<br>${Number.isFinite(s) ? `score ${s.toFixed(3)}` : 'excluded by constraints'}`;
  }

  recompute();
  $('loading').hidden = true;
  // Raw indicator values are only shown in the details panel: fetch them after the map is up.
  loadValues()
    .then((raw) => {
      Object.assign(cells.raw, raw);
      if (state.selected !== null) renderPanel();
    })
    .catch((err: unknown) => console.error('cells_values.parquet', err));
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
  const f = state.focus;
  const inScope = (i: number) => f === null || cells.country[i] === f;
  let scored = 0;
  for (let i = 0; i < cells.n; i++) if (Number.isFinite(state.scores[i]) && inScope(i)) scored++;
  const scope = f === null ? '' : ` in ${meta.countries[f]}`;
  const preset = meta.presets.find((p) => p.id === state.preset);
  const weights = preset ? `${preset.label.replace(' (equal weights)', '').toLowerCase()} weights` : 'your weights';
  let i = state.selected;
  let note: string;
  if (i === null) {
    const within = f === null ? undefined : { groups: cells.country, index: f };
    const best = topPlaces(state.scores, cells.place, 1, within)[0];
    if (!best) {
      $('ro-score').textContent = '–';
      $('ro-place').textContent = f === null ? 'No hexagon is scored' : `No scored hexagon${scope}`;
      $('ro-note').textContent = 'Every theme weight is 0 or every cell is excluded.';
      return;
    }
    i = best.cell;
    note = `best hexagon of ${scored.toLocaleString('en')} scored${scope}, ${weights}`;
  } else if (f !== null && cells.country[i] === f) {
    const rank = rankWithin(state.scores, cells.country, i);
    note = rank ? `rank ${rank.toLocaleString('en')} of ${scored.toLocaleString('en')} scored${scope}, ${weights}` : 'excluded by an active constraint';
  } else {
    const rank = cellRank(state.scores, i);
    let all = 0;
    for (let j = 0; j < cells.n; j++) if (Number.isFinite(state.scores[j])) all++;
    note = rank ? `rank ${rank.toLocaleString('en')} of ${all.toLocaleString('en')} scored, ${weights}` : 'excluded by an active constraint';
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
  const row = $('sites-toggle');
  if (!sites.length) {
    row.hidden = true;
    $('legend-sites').hidden = true;
    return;
  }
  $('sites-count').textContent = sites.length.toLocaleString('en');
  const sync = (): void => {
    row.setAttribute('aria-pressed', String(state.showSites));
    $('legend-sites').hidden = !state.showSites;
  };
  sync();
  row.addEventListener('click', () => {
    state.showSites = !state.showSites;
    sync();
    redraw();
  });
}

/** Wire a group of [tab, panel] pairs: a click shows its panel and hides the others. */
function buildTabs(tabs: readonly (readonly [string, string])[]): void {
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
  setFocus: (index: number | null) => void,
): void {
  const within = state.focus === null ? undefined : { groups: cells.country, index: state.focus };
  const places = topPlaces(state.scores, cells.place, meta.ranking.top_n, within);
  const ol = $('rank-places');
  if (!places.length) {
    const li = document.createElement('li');
    li.className = 'empty';
    li.textContent = 'No scored hexagon here: every cell is excluded by a constraint.';
    ol.replaceChildren(li);
  } else {
    ol.replaceChildren(
      ...places.map((p) => {
        const li = document.createElement('li');
        const b = document.createElement('button');
        b.innerHTML = `<span class="name">near ${escapeHtml(meta.places[p.place])}</span>
          <span class="sub">${escapeHtml(meta.regions[cells.region[p.cell]])}, ${escapeHtml(
            meta.countries[cells.country[p.cell]],
          )}</span><span class="score">${p.score.toFixed(3)}</span>`;
        b.addEventListener('click', () => {
          select(p.cell);
          const [lat, lon] = cellToLatLng(cells.h3[p.cell]);
          hexMap.centerOn(lon, lat);
        });
        li.append(b);
        return li;
      }),
    );
  }
  const countries = rankGroups(
    state.scores,
    cells.country,
    meta.countries.length,
    meta.ranking.min_cells_region,
  ).slice(0, 25);
  $('rank-countries').replaceChildren(
    ...countries.map((g) => {
      const li = document.createElement('li');
      const b = document.createElement('button');
      b.title = `Focus on ${meta.countries[g.index]}`;
      b.innerHTML = `<span class="name">${escapeHtml(meta.countries[g.index])}</span>
        <span class="sub">${g.nScored} scored cells</span><span class="score">${g.score.toFixed(3)}</span>`;
      b.addEventListener('click', () => setFocus(g.index));
      li.append(b);
      return li;
    }),
  );
}

function renderDetail(
  meta: Meta,
  cells: Cells,
  themes: Record<string, Float32Array>,
  state: State,
  back: () => void,
): void {
  const i = state.selected;
  if (i === null) return;
  const s = state.scores[i];
  const rank = cellRank(state.scores, i);
  const scored = state.scores.reduce((n, v) => (Number.isFinite(v) ? n + 1 : n), 0);
  const [lat, lon] = cellToLatLng(cells.h3[i]);
  const failing = failedConstraints(cells, meta.constraints, state.active, i);
  const haveValues = meta.layers.every((l) => cells.raw[l.id]);
  const body = $('detail-body');
  const stab = Math.round((cells.stab[i] / 255) * 100);
  const backTo = state.focus !== null ? meta.countries[state.focus] : null;
  let withinText = '';
  if (state.focus !== null && cells.country[i] === state.focus) {
    const r = rankWithin(state.scores, cells.country, i);
    let n = 0;
    for (let j = 0; j < cells.n; j++) if (cells.country[j] === state.focus && Number.isFinite(state.scores[j])) n++;
    if (r) withinText = `, and ${r.toLocaleString('en')} of ${n.toLocaleString('en')} in ${escapeHtml(meta.countries[state.focus])}`;
  }
  body.innerHTML = `
    ${backTo ? `<button class="link back" id="back-country">Back to ${escapeHtml(backTo)}</button>` : ''}
    <p class="eyebrow">Hexagon ${escapeHtml(cells.h3[i])}, ${lat.toFixed(2)}°, ${lon.toFixed(2)}°</p>
    <h2>near ${escapeHtml(meta.places[cells.place[i]])}</h2>
    <p class="sub">${escapeHtml(meta.regions[cells.region[i]])}, ${escapeHtml(meta.countries[cells.country[i]])}</p>
    <div class="hero-metric"><span class="big">${Number.isFinite(s) ? s.toFixed(3) : '–'}</span><span class="lbl">score, 0 to 1</span></div>
    <p class="support">${
      rank ? `Rank ${rank.toLocaleString('en')} of ${scored.toLocaleString('en')} scored hexagons${withinText}.` : 'Not ranked: excluded.'
    } In the global top 5&nbsp;% under ${stab}&nbsp;% of 2,000 random weightings.</p>
    ${failing.length ? `<p class="warn">Excluded: ${failing.map((c) => escapeHtml(c.label)).join('; ')}</p>` : ''}
    <h3>Theme scores</h3>
    <div id="chart"></div>
    <p class="bars-note">Yellow marks the weakest theme you weight; grey themes have weight 0.</p>
    <h3>Indicator values</h3>
    ${haveValues ? '' : '<p class="bars-note">Loading indicator values…</p>'}
    <table class="raw"${haveValues ? '' : ' hidden'}><thead><tr><th>Indicator</th><th>Value</th><th title="Percentile among land cells; 100 = most favourable">Pct.</th></tr></thead><tbody>
    ${meta.layers
      .map(
        (l) => `<tr><td title="${escapeHtml(l.description)}">${escapeHtml(l.name)}</td>
        <td>${haveValues ? fmt(cells.raw[l.id][i]) : ''} <span class="unit">${escapeHtml(l.units)}</span></td>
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
  document.getElementById('back-country')?.addEventListener('click', back);
}

/** Bounding box [west, south, east, north] of a country's cells; handles the antimeridian. */
function countryBounds(cells: Cells, index: number): [number, number, number, number] | null {
  const lats: number[] = [];
  const lons: number[] = [];
  for (let i = 0; i < cells.n; i++) {
    if (cells.country[i] !== index) continue;
    const [lat, lon] = cellToLatLng(cells.h3[i]);
    lats.push(lat);
    lons.push(lon);
  }
  if (!lats.length) return null;
  let west = Math.min(...lons);
  let east = Math.max(...lons);
  if (east - west > 180) {
    const shifted = lons.map((l) => (l < 0 ? l + 360 : l));
    west = Math.min(...shifted);
    east = Math.max(...shifted);
  }
  return [west, Math.min(...lats), east, Math.max(...lats)];
}

function buildCountryPicker(meta: Meta, cells: Cells, setFocus: (index: number | null) => void): void {
  const present = new Set<number>();
  for (let i = 0; i < cells.n; i++) present.add(cells.country[i]);
  const names = [...present].map((k) => [meta.countries[k], k] as const).sort((a, b) => a[0].localeCompare(b[0]));
  $('country-list').replaceChildren(
    ...names.map(([name]) => {
      const o = document.createElement('option');
      o.value = name;
      return o;
    }),
  );
  const byName = new Map(names.map(([name, k]) => [name.toLowerCase(), k]));
  const input = $<HTMLInputElement>('country-pick');
  const apply = () => {
    const k = byName.get(input.value.trim().toLowerCase());
    if (k !== undefined) setFocus(k);
  };
  input.addEventListener('change', apply);
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') apply();
  });
  $('clear-focus').addEventListener('click', () => setFocus(null));
}

function renderCountry(
  meta: Meta,
  cells: Cells,
  themes: Record<string, Float32Array>,
  state: State,
  sites: AiSite[],
  notes: CountryNotes,
  showCell: (i: number) => void,
): void {
  const f = state.focus;
  if (f === null) return;
  const name = meta.countries[f];
  let nCells = 0;
  for (let i = 0; i < cells.n; i++) if (cells.country[i] === f) nCells++;
  const groups = rankGroups(state.scores, cells.country, meta.countries.length, meta.ranking.min_cells_region);
  const pos = groups.findIndex((g) => g.index === f);
  const group = pos >= 0 ? groups[pos] : null;
  const best = topPlaces(state.scores, cells.place, 1, { groups: cells.country, index: f })[0];
  const bestWorld = best ? cellRank(state.scores, best.cell) : null;
  const preset = meta.presets.find((p) => p.id === state.preset);
  const weights = preset ? `${preset.label.replace(' (equal weights)', '').toLowerCase()} weights` : 'your weights';
  const here = sites.filter((s) => s.c === f).sort((a, b) => (b.powerMw ?? 0) - (a.powerMw ?? 0));
  const dc = meta.country_dc?.[f];
  const iso = meta.country_iso3[f];
  const entry = notes.countries[iso];
  const highRank = pos >= 0 && pos < 20;
  const lowRank = pos < 0 || pos >= groups.length / 2;

  let caveat: string;
  if (highRank && here.length === 0) {
    caveat = `${escapeHtml(name)} ranks high on physical, grid and political conditions, yet Epoch AI lists no precisely located AI compute site here. The index does not measure market size, investment and incentives, land and permitting, or demand from nearby users, and these often decide where AI campuses are built.`;
  } else if (lowRank) {
    caveat = `A modest national score does not rule a country out. Its best areas can rank far above its average, and data-residency rules, national AI programmes or local demand can make building at home the right choice. Use the list of best hexagons to find where conditions are strongest.`;
  } else {
    caveat = 'The index measures physical, grid and political conditions. It does not see market size, investment and incentives, land and permitting, or demand, which often decide where AI campuses are built.';
  }

  const body = $('detail-body');
  body.innerHTML = `
    <p class="eyebrow">Country focus</p>
    <h2>${escapeHtml(name)}</h2>
    <p class="sub">${group ? group.nScored.toLocaleString('en') : 0} of ${nCells.toLocaleString('en')} hexagons scored, ${weights}</p>
    <div class="hero-metric"><span class="big">${group ? group.score.toFixed(3) : '–'}</span><span class="lbl">country score</span></div>
    <p class="support">${
      group
        ? `Rank ${(pos + 1).toLocaleString('en')} of ${groups.length.toLocaleString('en')} countries, scored by the mean of each country's best 10&nbsp;% of hexagons.`
        : `Not ranked: fewer than ${meta.ranking.min_cells_region} scored hexagons.`
    }${
      best
        ? ` Best area: near ${escapeHtml(meta.places[best.place])}, ${escapeHtml(meta.regions[cells.region[best.cell]])} (${best.score.toFixed(3)}${bestWorld ? `, rank ${bestWorld.toLocaleString('en')} worldwide` : ''}).`
        : ''
    }</p>
    ${best ? '<button class="cta" id="show-best">Show the best area</button>' : ''}
    <h3>Theme profile of its best areas</h3>
    <div id="chart"></div>
    <p class="bars-note">Mean theme scores of the country's best 10&nbsp;% of hexagons. Yellow marks the weakest theme you weight.</p>
    <h3>On the ground today</h3>
    <ul class="facts">
      ${dc !== undefined ? `<li><b>${dc.toLocaleString('en')}</b> data centre${dc === 1 ? '' : 's'} in the ATLAS global data-centre map</li>` : ''}
      <li><b>${here.length}</b> AI compute site${here.length === 1 ? '' : 's'} with a precise location in Epoch AI's GPU-cluster data${
        here.length
          ? `: ${here
              .slice(0, 3)
              .map((s) => `${escapeHtml(s.name)}${s.powerMw !== null ? ` (${fmt(s.powerMw, 0)} MW)` : ''}`)
              .join('; ')}${here.length > 3 ? `; and ${here.length - 3} more` : ''}`
          : ''
      }</li>
    </ul>
    <h3>What the index does not see</h3>
    <p class="support">${caveat}</p>
    <h3>Context</h3>
    ${
      entry && entry.notes.length
        ? `<ul class="notes">${entry.notes
            .map(
              (n) =>
                `<li>${escapeHtml(n.text)} <a href="${escapeHtml(n.url)}" target="_blank" rel="noopener">${escapeHtml(n.source)}, ${escapeHtml(n.date)}</a></li>`,
            )
            .join('')}</ul>
          <p class="bars-note">Curated notes with sources${notes.accessed ? `, checked ${escapeHtml(notes.accessed)}` : ''}. They are context, not part of the score.</p>`
        : '<p class="bars-note">No curated notes for this country yet.</p>'
    }`;
  const profile = groupThemeProfile(state.scores, cells.country, f, themes);
  $('chart').append(
    breakdownChart(meta.themes.map((t) => ({ label: t.label, value: profile[t.id], weight: state.weights[t.id] ?? 0 }))),
  );
  if (best) document.getElementById('show-best')?.addEventListener('click', () => showCell(best.cell));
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
    <p class="small muted">Version ${escapeHtml(meta.version)}. Code MIT-licensed.</p>`;
}

interface Sheet {
  /** Tell the sheet whether the details or country panel is open (phones tuck it away). */
  panelOpen(open: boolean): void;
}

/** The control console: collapsible everywhere; on phones also tabbed, one section at a time. */
function setupSheet(hexMap: HexMap): Sheet {
  const btn = $('toggle-panel');
  const body = $('sidebar-body');
  const phone = window.matchMedia('(max-width: 760px)');
  let tucked = false; // collapsed by panelOpen, to be restored when the panel closes
  function setOpen(open: boolean): void {
    if (body.hidden === !open) return;
    body.hidden = !open;
    $('app').classList.toggle('panel-hidden', !open);
    btn.setAttribute('aria-expanded', String(open));
    btn.textContent = open ? 'Hide controls' : 'Show controls';
    hexMap.resize();
  }
  btn.addEventListener('click', () => {
    tucked = false;
    setOpen(body.hidden);
  });
  const tabs = Array.from(document.querySelectorAll<HTMLButtonElement>('.sheet-tabs [data-pane]'));
  for (const tab of tabs) {
    tab.addEventListener('click', () => {
      body.dataset.pane = tab.dataset.pane;
      for (const t of tabs) t.setAttribute('aria-selected', String(t === tab));
      tucked = false;
      setOpen(true);
    });
  }
  return {
    panelOpen(open) {
      if (open && phone.matches && !body.hidden) {
        tucked = true;
        setOpen(false);
      } else if (!open && tucked) {
        tucked = false;
        setOpen(true);
      }
    },
  };
}

main().catch((err: unknown) => {
  console.error(err);
  $('loading-text').textContent = `Failed to load data: ${String(err)}`;
});
