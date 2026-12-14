# Direction D: Control room, in daylight

**Chosen:** D, a mix of B and C. It uses B's operator-console layout (full-width map, one big readout, a
bottom console of faders) in C's dossier styling (white and concrete, wide black type, hazard
yellow only where you should look).
**Rejected:** A (Survey sheet), which looked like a government form; B alone (grey is dull and
dark like the category); C alone (three columns leave the map too little room).

## Colour roles (light only)
| Role | Token | Value | Note |
|---|---|---|---|
| Background, detail, dialog | `--room` | #FFFFFF | |
| Console surface | `--stone` | #E6E3DD | concrete |
| Hover on console | `--stone-2` | #D9D5CD | |
| Text, selected controls, bars | `--ink` | #121417 | 18.6:1 on white |
| Muted text | `--muted` | #5B5F64 | 6.5:1 on white, 5.1:1 on concrete |
| Borders | `--hair` | #CFCBC3 | |
| Signal | `--sig` | #FFC20E | only behind ink text: top-ranked row, selected hexagon, weakest theme |
| Sea | `--sea` | #EEF0F0 | basemap ocean |
| Danger | `--danger` | #A3261B | "Excluded" warning in the detail panel |

Map data stays viridis; excluded cells are concrete grey (#C8C4BD). AI compute sites are ink dots
with a white ring. The selected hexagon is filled yellow with a 3 px ink outline, because the top of
viridis is also yellow.

Dark mode is not offered: the map's colours are tuned for one background, and the old dark theme
was the category default this redesign moves away from.

## Type
One family, Archivo (variable, self-hosted, SIL OFL), with its width axis doing the hierarchy.
- Expanded 125 %, weight 800, tight tracking: the readout (96 px), detail score (72 px), headings
  (20 and 30 px) and rank numbers (26 px).
- Normal width for everything else: 14 px body, 13 px small, 12 px captions (the minimum).
- Scale roughly 1.25 from 12 to 30 px, then a deliberate jump to 72 and 96 px for the one number that matters.
- All figures tabular.

## Spacing, radius, elevation
- 4 px base: 4, 8, 12, 16, 24, 32. 8 inside a group, 24 between groups, a column rule between sections.
- Radius 4 px on buttons, 6 px on the legend, 8 px on the detail panel and dialog.
- Flat everywhere; shadows only on what floats over the map (detail panel, tooltip).

## Motion
One choreographed moment: choosing a preset makes the faders glide to their new positions
(420 ms, ease-out cubic) while the map recolours at once. Everything else is instant.
`prefers-reduced-motion` turns it off.

## Components
- **Readout**: score, place, one line of context. It shows the top hexagon, or the selected one.
- **Presets**: full-width list buttons; the active one is ink with white text.
- **Faders**: native range inputs turned vertical (keyboard and screen-reader behaviour kept);
  horizontal rows on phones.
- **Ranking**: big leading-zero rank numbers; row 01 on yellow.
- **Detail panel**: one hero metric (score) with a support sentence, not three equal tiles; theme
  bars in ink, the weakest weighted theme on yellow, unweighted themes muted.

## Voice
- Plain sentences with real numbers; no slogans.
- Sentence case everywhere; no all-caps labels.
- Name the place first ("near Odense, Denmark"), then the number.
- Say what a number means in the same line ("score, 0 to 1", "rank 1 of 72,458 scored").
