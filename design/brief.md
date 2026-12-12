# Design brief: AI Data Centre Siting Index (web app)

## What it is
A world map that scores every 45 km hexagon of land for how well it suits an AI data centre. You
move nine weights and see where the answer holds and where it is just your priorities talking.

## Who it's for, and the first ten seconds
- **Energy, infrastructure and policy analysts, journalists, recruiters reading a portfolio piece.**
  In ten seconds they want to see *the answer* (where scores highest) and *that it moves* (the
  weights are live).
- Second look: why a place scores as it does (the detail panel), and whether to trust it
  (method, validation, sources).

## The job of each part (it is one page)
| Part | Job |
|---|---|
| Map | Show the answer at a glance; invite clicking a hexagon |
| Controls (presets, weights, constraints, overlay) | Let you change the question and watch the answer move |
| Rankings (hotspots, countries) | Turn the map into a shortlist you can name |
| Detail panel | Explain one place: score, rank, stability, factor breakdown, raw values |
| About dialog | Method, caveats, attribution |
| Loading screen | First impression while 8 MB of data loads |

## What must stay
- Viridis colour scale on the hexagons (perceptually uniform and colour-blind safe; the analysis
  depends on it reading honestly). Grey for excluded cells.
- Every control, ranking, tooltip, the detail panel and the About dialog, plus all IDs the
  TypeScript uses. Keyboard access, the skip link, the mobile bottom-sheet behaviour.
- Self-contained basemap (no tile server, no API key). No new third-party requests apart from
  one font stylesheet.

## Content inventory (real)
- Numbers: 81,723 land hexagons, H3 resolution 4 (~1,770 km² each); 17 indicators in nine
  themes; five presets; five hard constraints; 116 existing AI compute sites (Epoch AI);
  2,000 random weightings for rank stability.
- Current results (v1.0, to be refreshed by the v1.1 rebuild): top hexagon near Odense,
  Denmark (score 0.812); Denmark in the top 10 countries in 92 % of random weightings;
  AUC 0.90 against 5,965 existing data centres.
- Copy: "Where on Earth should the next AI data centre go?" (headline of the README and lede).
- No logo, no photography. The map is the imagery.
- Gaps: no favicon beyond a green hexagon; no social preview image.

## Character
Measured, cartographic, candid, engineered, cool-headed, legible. It should feel like a careful
siting study you can argue with, not a product pitch.

## Category look (what to stand apart from)
Data-centre market maps (datacentermap.com, Baxtel, Cloudscene) and "AI infrastructure"
dashboards: dark navy, glowing pins, cyan or green accents, Inter, rounded cards, stat tiles.
Hazard and risk tools (ThinkHazard, Aqueduct) go white with teal and look like government forms.

## Audit of the current app (references/slop-check.md)
Works, keep:
- The map dominates; controls sit in one column; viridis is honest; numbers use tabular figures.
- Real numbers everywhere; no invented claims.
- The ranking list is clear and clickable.

Generic, change:
- **Inter for every word.** No typographic voice at all.
- **Dark navy plus green accent**: the category default ("tech goes dark with a green/lime accent").
- **Spaced capital eyebrows** on every section (PRESETS, THEME WEIGHTS, FACTOR BREAKDOWN): template chrome.
- **Three equal stat tiles** in the detail panel (score, rank, stability): a row of equal stats
  instead of one hero metric with support.
- The accent (green) appears on presets, sliders, checkboxes, title and spinner, and yellow on
  every score: accent everywhere means accent nowhere.
- The title is two lines of generic product name; nothing says "this is a study of land".
- Interpunct meta line in the detail header ("Hexagon … · 55.47°, 11.48°") and an arrow in the chart axis label.

## Assumptions (user not asked)
- Scope is the web app only (one page plus dialog), not the README or figures.
- The redesign may change type, colour, spacing and layout of the chrome; the data, the scoring
  and the map's data colours do not change.
