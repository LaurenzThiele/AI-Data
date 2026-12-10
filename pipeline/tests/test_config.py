import pytest
from pydantic import ValidationError

from dcsite.config import Layer, Registry, load_registry, load_scoring


def test_registry_loads_and_every_layer_has_sources():
    reg = load_registry()
    assert len(reg.layers) >= 12
    for layer in reg.layers:
        assert layer.sources
        assert all(s in reg.sources for s in layer.sources)


def test_scoring_presets_cover_all_themes():
    cfg = load_scoring()
    for preset in cfg.presets.values():
        assert set(preset.weights) == set(cfg.themes)


def test_layer_requires_method_target():
    with pytest.raises(ValidationError):
        Layer(
            id="x",
            name="x",
            theme="t",
            units="u",
            direction="higher_is_better",
            method="raster_zonal",
            sources=["a"],
            description="d",
        )


def test_registry_rejects_unknown_source():
    with pytest.raises(ValidationError):
        Registry.model_validate(
            {
                "sources": {},
                "layers": [
                    {
                        "id": "x",
                        "name": "x",
                        "theme": "t",
                        "units": "u",
                        "direction": "higher_is_better",
                        "method": "country_join",
                        "table": "tab",
                        "sources": ["missing"],
                        "description": "d",
                    }
                ],
            }
        )
