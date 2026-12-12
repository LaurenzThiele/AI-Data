"""Typed loaders for the YAML layer registry and scoring configuration."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, model_validator

from dcsite.paths import CONFIG_DIR

Direction = Literal["higher_is_better", "lower_is_better"]
Method = Literal["raster_zonal", "point_distance", "line_distance", "point_gravity", "country_join"]


class Source(BaseModel):
    """An input dataset: where it lives, what it is and under which licence."""

    name: str
    provider: str
    url: str
    licence: str
    resolution: str
    year: str
    homepage: str
    member: str | None = None
    sha256: str | None = None
    substitute_for: str | None = None
    #: Name of a function in :data:`dcsite.builders.BUILDERS` that assembles the file
    #: (multi-request API downloads, tiled datasets) instead of a single HTTP GET.
    builder: str | None = None
    #: Local file name override (default: last URL path segment).
    file: str | None = None

    @property
    def filename(self) -> str:
        """Local file name in ``data/raw`` (``file`` or the last URL path segment)."""
        return self.file or self.url.split("?")[0].rstrip("/").split("/")[-1]


class Layer(BaseModel):
    """An indicator computed per H3 cell."""

    id: str
    name: str
    theme: str
    units: str
    direction: Direction
    method: Method
    sources: list[str]
    description: str
    raster: str | None = None
    points: str | None = None
    lines: str | None = None
    table: str | None = None

    @model_validator(mode="after")
    def _check_method_target(self) -> Layer:
        target = {
            "raster_zonal": self.raster,
            "point_distance": self.points,
            "point_gravity": self.points,
            "line_distance": self.lines,
            "country_join": self.table,
        }[self.method]
        if target is None:
            raise ValueError(f"layer {self.id!r}: method {self.method} needs a target key")
        return self

    @property
    def target(self) -> str:
        """Name of the raster / point set / line set / table this layer reads."""
        value = self.raster or self.points or self.lines or self.table
        assert value is not None
        return value


class Registry(BaseModel):
    """The full layer registry."""

    sources: dict[str, Source]
    layers: list[Layer]

    @model_validator(mode="after")
    def _check_refs(self) -> Registry:
        ids = [layer.id for layer in self.layers]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate layer ids")
        for layer in self.layers:
            missing = set(layer.sources) - set(self.sources)
            if missing:
                raise ValueError(f"layer {layer.id!r} references unknown sources {missing}")
        return self

    def layer(self, layer_id: str) -> Layer:
        """Return a layer by id."""
        for layer in self.layers:
            if layer.id == layer_id:
                return layer
        raise KeyError(layer_id)


class Theme(BaseModel):
    """A group of indicators sharing one weight."""

    label: str
    indicators: list[str]


class Constraint(BaseModel):
    """A hard exclusion rule: a cell is excluded when ``indicator <op> value``."""

    id: str
    label: str
    indicator: str
    op: Literal[">", "<", ">=", "<="]
    value: float
    default: bool = True


class Preset(BaseModel):
    """A named weight vector over themes."""

    label: str
    weights: dict[str, float]


class Ranking(BaseModel):
    """Ranking options."""

    top_n: int = 50
    min_cells_region: int = 3
    region_stat: Literal["top_decile_mean", "mean", "max"] = "top_decile_mean"


class Sensitivity(BaseModel):
    """Monte Carlo weight-sensitivity options."""

    n_scenarios: int = 2000
    dirichlet_alpha: float = 1.0
    top_fraction: float = 0.05
    seed: int = 42


class ScoringConfig(BaseModel):
    """The full scoring configuration."""

    normalization: Literal["percentile", "minmax"] = "percentile"
    themes: dict[str, Theme]
    constraints: list[Constraint]
    presets: dict[str, Preset]
    ranking: Ranking = Field(default_factory=Ranking)
    sensitivity: Sensitivity = Field(default_factory=Sensitivity)

    @model_validator(mode="after")
    def _check_presets(self) -> ScoringConfig:
        for name, preset in self.presets.items():
            if set(preset.weights) != set(self.themes):
                raise ValueError(f"preset {name!r} must give a weight for every theme")
            if any(w < 0 for w in preset.weights.values()):
                raise ValueError(f"preset {name!r} has negative weights")
        return self


def _read_yaml(path: Path) -> dict[str, object]:
    with path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a mapping")
    return data


@lru_cache(maxsize=4)
def load_registry(path: Path = CONFIG_DIR / "layers.yaml") -> Registry:
    """Load and validate the layer registry."""
    return Registry.model_validate(_read_yaml(path))


@lru_cache(maxsize=4)
def load_scoring(path: Path = CONFIG_DIR / "scoring.yaml") -> ScoringConfig:
    """Load and validate the scoring configuration."""
    cfg = ScoringConfig.model_validate(_read_yaml(path))
    registry = load_registry()
    known = {layer.id for layer in registry.layers}
    for theme in cfg.themes.values():
        unknown = set(theme.indicators) - known
        if unknown:
            raise ValueError(f"theme {theme.label!r} references unknown indicators {unknown}")
    return cfg
