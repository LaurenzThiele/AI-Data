"""Registry of source builders: datasets assembled by code rather than one HTTP download.

A source in ``config/layers.yaml`` with ``builder: <name>`` is produced by calling
``BUILDERS[name](path)``, which must write the file at ``path``.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from dcsite.era5 import build_climatology
from dcsite.floodmaps import build_flood_share

BUILDERS: dict[str, Callable[[Path], Path]] = {
    "era5_climatology": build_climatology,
    "jrc_flood_share": build_flood_share,
}
