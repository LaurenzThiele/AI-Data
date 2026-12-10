"""Generate ``docs/data-sources.md`` from the layer registry (single source of truth)."""

from __future__ import annotations

import json

from dcsite.config import load_registry
from dcsite.paths import DOCS_DIR, PROCESSED_DIR


def render_data_sources(res: int = 4) -> str:
    """Render the data-sources markdown (sources table, indicator table, QA coverage)."""
    reg = load_registry()
    used_by: dict[str, list[str]] = {sid: [] for sid in reg.sources}
    for layer in reg.layers:
        for sid in layer.sources:
            used_by[sid].append(layer.id)
    lines = [
        "# Data sources",
        "",
        "_Generated from `config/layers.yaml` by `dcsite docs`; do not edit by hand._",
        "",
        "Every source is downloaded by `dcsite download` and verified against the SHA-256 in "
        "`config/checksums.yaml`. **Substitutes** replace datasets from the original design "
        "that were gated or unreachable from the build environment (see `docs/DECISIONS.md`).",
        "",
        "## Sources",
        "",
        "| Dataset | Provider | Resolution | Year | Licence | Used by | Substitute for |",
        "|---|---|---|---|---|---|---|",
    ]
    for sid, s in reg.sources.items():
        users = ", ".join(f"`{u}`" for u in used_by[sid]) or "grid / validation"
        lines.append(
            f"| [{s.name}]({s.homepage}) | {s.provider} | {s.resolution} | {s.year} | "
            f"{s.licence} | {users} | {s.substitute_for or '—'} |"
        )
    lines += [
        "",
        "## Indicators",
        "",
        "| Id | Indicator | Theme | Units | Direction | Method | How it is built |",
        "|---|---|---|---|---|---|---|",
    ]
    for layer in reg.layers:
        arrow = (
            "↑ higher is better" if layer.direction == "higher_is_better" else "↓ lower is better"
        )
        desc = " ".join(layer.description.split())
        lines.append(
            f"| `{layer.id}` | {layer.name} | {layer.theme} | {layer.units} | {arrow} | "
            f"{layer.method} | {desc} |"
        )
    qa_path = PROCESSED_DIR / f"h3_r{res}_qa.json"
    if qa_path.exists():
        qa = json.loads(qa_path.read_text())
        lines += [
            "",
            f"## Coverage and gap-filling (H3 res {res})",
            "",
            "| Indicator | Missing before filling | H3-neighbour filled | Sovereign-state "
            "fallback | Continent-median imputed | Missing after |",
            "|---|---|---|---|---|---|",
        ]
        for lid, q in qa.items():
            lines.append(
                f"| `{lid}` | {q.get('missing_raw', 0)} | {q.get('neighbour_filled', 0)} | "
                f"{q.get('sovereign_fallback', 0)} | {q.get('continent_imputed', 0)} | "
                f"{q.get('missing_final', 0)} |"
            )
    lines += ["", "## Source URLs", ""]
    lines += [f"- `{sid}`: <{s.url}>" for sid, s in reg.sources.items()]
    return "\n".join(lines) + "\n"


def write_data_sources(res: int = 4) -> None:
    """Write ``docs/data-sources.md``."""
    (DOCS_DIR / "data-sources.md").write_text(render_data_sources(res), encoding="utf-8")
