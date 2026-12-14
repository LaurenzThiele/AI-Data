"""Tests for the JRC flood-map reduction (no network)."""

from __future__ import annotations

import numpy as np

from dcsite.floodmaps import flooded_mask, tile_names


def test_flooded_mask_counts_depth_classes_only() -> None:
    classes = np.array([[0, 1, 2], [3, 4, 255]], dtype="uint8")
    mask = flooded_mask(classes, nodata=255)
    assert mask.tolist() == [[0.0, 1.0, 1.0], [1.0, 1.0, 0.0]]
    assert flooded_mask(classes, nodata=None).sum() == 4.0


def test_tile_names_from_extents() -> None:
    extents = {
        "features": [
            {"properties": {"id": 1, "name": "N70_W180"}},
            {"properties": {"id": 12, "name": "N70_W140"}},
        ]
    }
    assert tile_names(extents) == ["ID1_N70_W180", "ID12_N70_W140"]
