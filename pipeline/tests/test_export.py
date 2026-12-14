"""Tests for the compact web export."""

from __future__ import annotations

import h3
import numpy as np
import pandas as pd
import pytest

from dcsite.config import load_registry, load_scoring
from dcsite.export.web import build_web_tables, round_significant, split_web_tables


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


def test_split_web_tables_bitmask_and_columns() -> None:
    table = pd.DataFrame(
        {
            "h3": ["a", "b", "c", "d"],
            "n_x": np.array([1, 2, 3, 4], dtype="uint8"),
            "v_x": np.array([1.0, 5.0, np.nan, 20.0], dtype="float32"),
            "v_y": np.array([0.5, 0.01, 0.2, 0.0], dtype="float32"),
        }
    )
    constraints: list[dict[str, object]] = [
        {"id": "hi", "indicator": "x", "op": ">", "value": 4.0},
        {"id": "lo", "indicator": "y", "op": "<", "value": 0.03},
    ]
    core, values = split_web_tables(table, constraints)
    assert list(core.columns) == ["h3", "n_x", "x"]
    assert list(values.columns) == ["v_x", "v_y"]
    # bit 0: x > 4 (NaN never fails); bit 1: y < 0.03
    assert core["x"].tolist() == [0, 1 | 2, 0, 1 | 2]
    assert core["x"].dtype == np.uint8


def test_split_web_tables_rejects_more_than_eight_constraints() -> None:
    table = pd.DataFrame({"v_x": np.zeros(2, dtype="float32")})
    many: list[dict[str, object]] = [
        {"id": str(k), "indicator": "x", "op": ">", "value": 0.0} for k in range(9)
    ]
    with pytest.raises(ValueError, match="at most 8"):
        split_web_tables(table, many)


def test_round_significant() -> None:
    a = np.array([625.07, 0.031249, -12345.6, 0.0, np.nan], dtype="float64")
    r = round_significant(a)
    assert r.dtype == np.float32
    np.testing.assert_allclose(r[:3], [625.1, 0.03125, -12350.0], rtol=1e-6)
    assert r[3] == 0.0 and np.isnan(r[4])
