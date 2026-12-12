"""Epoch AI GPU-cluster reader: precision flag and per-site de-duplication."""

from pathlib import Path

import pandas as pd
import pytest

from dcsite.layers import sources


def test_read_epoch_clusters(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    csv = tmp_path / "gpu_clusters.csv"
    pd.DataFrame(
        {
            "Name": ["Site A phase 1", "Site A phase 2", "Anon", "No coords"],
            "Owner": ["X", "X", "Y", "Z"],
            "Country": ["United States", "United States", "China", "France"],
            "Location": ["1 Main St", "1 Main St", "China", "Paris"],
            "Sector": ["Private"] * 4,
            "Certainty": ["Confirmed"] * 4,
            "First Operational Date": ["2024-01-01", "2025-01-01", None, None],
            "Power Capacity (MW)": [10.0, 30.0, 5.0, 1.0],
            "H100 equivalents": [1000.0, 3000.0, 500.0, 100.0],
            "latitude": [35.0, 35.0, 35.5, None],
            "longitude": [-90.0, -90.0, 101.9, None],
        }
    ).to_csv(csv, index=False)
    monkeypatch.setattr(sources, "source_path", lambda _id: csv)
    sites = sources.read_epoch_clusters().set_index("name")
    assert list(sites.index) == ["Site A phase 2", "Anon"]
    assert sites.loc["Site A phase 2", "n_entries"] == 2
    assert bool(sites.loc["Site A phase 2", "precise"])
    assert not bool(sites.loc["Anon", "precise"])
