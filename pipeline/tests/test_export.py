"""Tests for the compact web export."""

from __future__ import annotations

import h3
import numpy as np
import pandas as pd

from dcsite.config import load_registry, load_scoring
from dcsite.export.web import build_web_tables


def _scored(n: int = 30) -> pd.DataFrame:
    rng = np.random.default_rng(0)
    cells = list(h3.grid_disk(h3.latlng_to_cell(50.0, 10.0, 4), 3))[:n]
    df = pd.DataFrame(
        {
            "h3": cells,
            "country": rng.choice(["Germany", "Austria"], n),
            "region": rng.choice(["Bayern", "Tirol", "Hessen"], n),
            "place": rng.choice(["Munich", "Innsbruck"], n),
            "ice_fraction": rng.random(n),
            "stab_top5": rng.random(n),
        }
    )
    df["iso3"] = df["country"].map({"Germany": "DEU", "Austria": "AUT"})
    for layer in load_registry().layers:
        df[layer.id] = rng.normal(size=n)
        df[f"n_{layer.id}"] = rng.random(n)
    df.loc[0, f"n_{load_registry().layers[0].id}"] = np.nan
    return df


def test_web_table_schema_and_quantisation() -> None:
    scored = _scored()
    table, _ = build_web_tables(scored)
    layers = load_registry().layers
    assert len(table) == len(scored)
    for layer in layers:
        assert table[f"n_{layer.id}"].dtype == np.uint8
        assert table[f"v_{layer.id}"].dtype == np.float32
        expected = np.rint(np.nan_to_num(scored[f"n_{layer.id}"].to_numpy(), nan=0.5) * 255)
        assert np.array_equal(table[f"n_{layer.id}"].to_numpy(), expected.astype(np.uint8))
    assert table["stab"].dtype == np.uint8
    assert table["stab"].max() <= 255


def test_lookup_indices_round_trip() -> None:
    scored = _scored()
    table, meta = build_web_tables(scored)
    countries = meta["countries"]
    regions = meta["regions"]
    places = meta["places"]
    assert isinstance(countries, list) and isinstance(regions, list) and isinstance(places, list)
    assert [countries[i] for i in table["c"]] == scored["country"].tolist()
    assert [regions[i] for i in table["r"]] == scored["region"].tolist()
    assert [places[i] for i in table["p"]] == scored["place"].tolist()
    iso = dict(zip(countries, meta["country_iso3"], strict=True))  # type: ignore[call-overload]
    assert iso["Germany"] == "DEU"


def test_meta_matches_config() -> None:
    _, meta = build_web_tables(_scored())
    cfg = load_scoring()
    assert meta["resolution"] == 4
    assert [t["id"] for t in meta["themes"]] == list(cfg.themes)  # type: ignore[attr-defined]
    assert [p["id"] for p in meta["presets"]] == list(cfg.presets)  # type: ignore[attr-defined]
    assert len(meta["constraints"]) == len(cfg.constraints)  # type: ignore[arg-type]
    assert meta["attribution"]
