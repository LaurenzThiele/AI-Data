"""Build and execute ``notebooks/validation.ipynb`` from the pipeline outputs.

Run with ``uv run python notebooks/build_notebooks.py`` (also part of ``make validate``).
Figures are referenced from ``docs/figures`` rather than embedded, keeping the notebook small.
"""

from pathlib import Path

import nbformat
from nbclient import NotebookClient

HERE = Path(__file__).resolve().parent

md = nbformat.v4.new_markdown_cell
code = nbformat.v4.new_code_cell

cells = [
    md(
        "# Validation and sensitivity analysis\n\n"
        "This notebook reads the outputs of `dcsite score` and `dcsite validate` "
        "(`data/processed/h3_r4_scores.parquet`, `docs/validation_results.json`) and "
        "presents the evidence behind `docs/methodology.md`. Re-run with `make validate`."
    ),
    code(
        "import json\n"
        "import pandas as pd\n"
        "from dcsite.paths import DOCS_DIR, PROCESSED_DIR, scores_path\n"
        "pd.set_option('display.precision', 3)\n"
        "results = json.loads((DOCS_DIR / 'validation_results.json').read_text())\n"
        "scored = pd.read_parquet(scores_path(4))\n"
        "print(f'{len(scored):,} land cells, {scored.excluded.mean():.1%} excluded by constraints')"
    ),
    md(
        "## 1. Validation against existing data centres\n\n"
        "Cells containing at least one geocoded facility from the ATLAS dataset (after coordinate "
        "QA) are positives; all other land cells are the comparison set."
    ),
    code("pd.Series(results['validation_points'])"),
    code(
        "disc = pd.DataFrame(results['discrimination']).T[['auc', 'top_decile_enrichment', "
        "'median_positive', 'median_other']]\n"
        "disc.sort_values('auc', ascending=False)"
    ),
    md(
        "![distribution](../docs/figures/analysis/validation_distribution.png)\n\n"
        "![roc](../docs/figures/analysis/validation_roc.png)\n\n"
        "![themes](../docs/figures/analysis/validation_theme_auc.png)\n\n"
        "**Reading the result honestly.** The balanced index separates data-centre cells from "
        "other land well (AUC ≈ 0.9), but a population-only baseline does almost as well: existing "
        "facilities are placed by demand and connectivity, the themes that dominate the AUC. "
        "Cooling, renewables and hazards carry little or negative signal. Today's sites are *not* "
        "chosen for cool, green, low-hazard land, which is exactly the gap a forward-looking "
        "index for power-hungry AI campuses is meant to expose."
    ),
    md(
        "## 2. Weight sensitivity (Monte Carlo)\n\n"
        "2,000 weight vectors drawn from a symmetric Dirichlet(1) over the nine themes. For each "
        "cell we record the share of scenarios that place it in the global top 5 %."
    ),
    code("pd.Series({k: v for k, v in results['sensitivity'].items() if k != 'top_countries'})"),
    code("pd.read_csv(PROCESSED_DIR / 'rankings' / 'country_rank_stability.csv').head(15)"),
    md(
        "![stability](../docs/figures/rank_stability.png)\n\n"
        "![countries](../docs/figures/analysis/country_rank_stability.png)"
    ),
    code(
        "top = scored[~scored.excluded].nlargest(15, 'stab_top5')\n"
        "top[['place', 'region', 'country', 'stab_top5', 's_balanced']]"
    ),
    md("## 3. Correlation between indicators (double counting)"),
    code("pd.DataFrame(results['strong_correlations'])"),
    md(
        "![corr](../docs/figures/analysis/indicator_correlation.png)\n\n"
        "Strongly correlated pairs sit **within** the same theme (temperature ↔ cooling degree "
        "days; distance to city ↔ population potential), and indicators are averaged within a "
        "theme before weighting, so these pairs do not get double weight. The one cross-theme "
        "pair (IXP distance ↔ city distance, ρ ≈ 0.77) means connectivity and workforce partly "
        "reward the same metro proximity, a known limitation discussed in the methodology."
    ),
]

kernelspec = {"name": "python3", "display_name": "Python 3"}
nb = nbformat.v4.new_notebook(cells=cells, metadata={"kernelspec": kernelspec})
client = NotebookClient(
    nb, timeout=600, kernel_name="python3", resources={"metadata": {"path": str(HERE)}}
)
client.execute()
nbformat.write(nb, HERE / "validation.ipynb")
print("wrote", HERE / "validation.ipynb")
