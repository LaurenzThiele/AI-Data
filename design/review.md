# Review of the built design (direction D)

Screenshots: `before-desktop.png` (old dark theme); `after-desktop.png`, `after-detail.png`,
`after-phone.png` (1440 px and 390 px; headless Chromium with software WebGL). The data is still
v1.0 until the v1.1 rebuild.

## Round 1 findings and fixes
1. **Faders out of order.** The labels sat between the value and the track, with tracks cut off at
   the bottom. Fixed with explicit row order and fixed row heights, so every track lines up
   whatever the label length.
2. **White specks between hexagons** at world zoom: the light land fill showed through the tiny
   gaps. The land fill is now a mid grey that disappears between hexagons.
3. **Selected hexagon lost in viridis yellow.** Outline raised to 3 px ink.
4. **AI-site dots too heavy** over the US. Fill opacity reduced; white ring kept.
5. **"top 5 %" broke across lines.** Non-breaking spaces before % signs.
6. **Tap targets on phones.** Presets, tabs and ranking rows are now at least 44 px tall.

## Checks
- **Logo swap.** With another index's name on it, the concrete console, yellow-on-ink signal and
  expanded numerals would still be this project's. The old dark navy and green would not.
- **Defaults (slop-check).** Inter, spaced-caps labels, three equal stat tiles and green-on-navy are
  gone. One family is used on purpose. No arrows, interpuncts or em dashes in the interface copy.
- **Hierarchy.** The readout is the largest element; the map is the largest area. Yellow appears in
  three places, all meaning "look here": the selected hexagon, row 01, the weakest theme.
- **Rhythm.** Readout over map, then the console's three different structures (list, faders, ranked list).
- **Basics.** No console errors at 1440 or 390 px; no horizontal overflow at 390 px. Text contrast
  is 5:1 or better. Focus outlines are visible, the faders are native range inputs, and reduced
  motion turns the fader animation off.

## Left as is
- The ranking column shows about three and a half rows before scrolling at 900 px height. That is
  intended: the readout already shows the winner.
- No dark mode (see direction.md).
- README screenshots still show the old design; refresh them after the v1.1 data rebuild.
