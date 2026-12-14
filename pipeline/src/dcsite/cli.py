"""Command-line interface: ``dcsite <step>`` runs one pipeline stage."""

from __future__ import annotations

import logging
from typing import Annotated

import typer

app = typer.Typer(add_completion=False, help="Global AI data-centre siting index pipeline.")
Res = Annotated[int, typer.Option("--res", help="H3 resolution (4 or 5).")]


@app.callback()
def _main(verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


@app.command()
def download(
    record: Annotated[bool, typer.Option(help="Re-record checksums after review.")] = False,
) -> None:
    """Download and checksum-verify every registered source."""
    from dcsite.download import download_all

    download_all(record=record)


ERA5_PENDING_EXIT = 3


@app.command("era5-step")
def era5_step() -> None:
    """One non-blocking ERA5 step: fold finished CDS jobs, submit the next, exit.

    Exit code 0 when the climatology file exists, 3 while CDS jobs are still pending. Meant to
    run on a schedule (see .github/workflows/era5-cache.yml) because the CDS queue can hold
    each request for hours.
    """
    from dcsite.download import source_path
    from dcsite.era5 import Era5PendingError, build_climatology

    out = source_path("era5_monthly")
    if out.exists():
        typer.echo(f"ERA5 DONE: {out} already exists")
        return
    try:
        build_climatology(out, wait=False)
    except Era5PendingError as err:
        typer.echo(f"ERA5 PENDING: {err}")
        raise typer.Exit(ERA5_PENDING_EXIT) from err
    typer.echo(f"ERA5 DONE: wrote {out}")


@app.command()
def grid(res: Res = 4) -> None:
    """Build the land H3 grid (GeoParquet)."""
    from dcsite.grid.build import build_grid

    build_grid(res)


@app.command()
def rasters(
    force: Annotated[bool, typer.Option(help="Recompute existing rasters.")] = False,
) -> None:
    """Derive the physical rasters used by raster_zonal layers."""
    from dcsite.layers.rasters import build_rasters

    build_rasters(force=force)


@app.command()
def layers(
    res: Res = 4,
    only: Annotated[list[str] | None, typer.Option(help="Compute only these layer ids.")] = None,
) -> None:
    """Aggregate every registered indicator to the H3 grid."""
    from dcsite.aggregate.build import build_indicators

    build_indicators(res, only=only)


@app.command()
def figures(res: Res = 4) -> None:
    """Render QA quick-look maps and the indicator summary table."""
    from dcsite.figures import indicator_figures

    indicator_figures(res)


@app.command()
def score(res: Res = 4) -> None:
    """Normalise, apply constraints, score every preset and write rankings."""
    from dcsite.score.run import run_scoring

    run_scoring(res)


@app.command()
def validate(res: Res = 4) -> None:
    """Validate against existing data centres; run weight sensitivity and correlations."""
    from dcsite.validate.run import run_validation

    run_validation(res)


@app.command()
def export(res: Res = 4) -> None:
    """Export compact web assets to web/public/data."""
    from dcsite.export.web import export_web

    export_web(res)


@app.command()
def docs() -> None:
    """Regenerate docs/data-sources.md from the registry."""
    from dcsite.docs import write_data_sources

    write_data_sources()


if __name__ == "__main__":
    app()
