# Where on Earth should the next AI data centre go?

**A global, transparent, multi-criteria site-suitability index on an H3 hexagon grid, with an
interactive web app for exploring the trade-offs.**

> Status: work in progress (built phase by phase; see `PROGRESS.md`).

## Planned features

- Reproducible Python pipeline (`make all`) turning open global datasets into ~82k land H3 cells
- Layer registry in YAML: every dataset's source, licence, resolution and direction
- Scoring model: hard constraints plus weighted themes, with presets (green energy, low latency,
  low risk, cool climate)
- Validation against ~6,000 existing data centres and Monte Carlo weight sensitivity
- Static web app (Vite + MapLibre + deck.gl) where weights recompute the map instantly

## Quick start

```bash
uv sync            # Python 3.12 environment
make lint test     # quality gates
make all           # download → grid → layers → score → validate → export → web build
```

## Licence

Code: MIT (see `LICENSE`). Data: see `docs/data-sources.md` and `NOTICE.md` for attribution.
