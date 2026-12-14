"""Country lookups and curated notes for the web export."""

from __future__ import annotations

from pathlib import Path

import h3
import numpy as np
import pytest

from dcsite.export.web import country_index_for_points, load_country_notes


def test_country_index_for_points_direct_neighbour_and_missing() -> None:
    res = 4
    home = h3.latlng_to_cell(55.4, 10.4, res)
    neighbour = next(c for c in h3.grid_disk(home, 1) if c != home)
    nlat, nlon = h3.cell_to_latlng(neighbour)
    lookup = {home: 7}
    idx = country_index_for_points(
        np.array([55.4, nlat, 0.0, np.nan]), np.array([10.4, nlon, -150.0, 0.0]), lookup, res
    )
    assert idx.tolist() == [7, 7, -1, -1]


def _write(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "notes.yaml"
    path.write_text(body, encoding="utf-8")
    return path


def test_load_country_notes_missing_file_is_empty(tmp_path: Path) -> None:
    assert load_country_notes(tmp_path / "absent.yaml") == {"accessed": None, "countries": {}}


def test_load_country_notes_valid(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        """accessed: "2026-12-14"
countries:
  URY:
    name: Uruguay
    notes:
      - {text: "A fact.", source: Publisher, url: "https://example.org/a", date: "2024-05"}
""",
    )
    notes = load_country_notes(path)
    assert notes["accessed"] == "2026-12-14"
    assert "URY" in notes["countries"]  # type: ignore[operator]


@pytest.mark.parametrize(
    "note",
    [
        '{text: "A fact.", source: Publisher, url: "https://example.org/a"}',
        '{text: "A fact.", source: Publisher, url: "http://example.org/a", date: "2024"}',
        '{text: "A · fact.", source: Publisher, url: "https://example.org/a", date: "2024"}',
    ],
)
def test_load_country_notes_rejects_bad_notes(tmp_path: Path, note: str) -> None:
    path = _write(tmp_path, f"countries:\n  URY:\n    notes:\n      - {note}\n")
    with pytest.raises(ValueError):
        load_country_notes(path)
