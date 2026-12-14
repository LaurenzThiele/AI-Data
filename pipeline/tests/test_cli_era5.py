"""``dcsite era5-step``: exit 0 when the climatology exists, 3 while CDS jobs are pending."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from dcsite import download, era5
from dcsite.cli import ERA5_PENDING_EXIT, app


def test_era5_step_done_when_file_exists(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    out = tmp_path / "clim.nc"
    out.write_bytes(b"x")
    monkeypatch.setattr(download, "source_path", lambda _sid: out)
    result = CliRunner().invoke(app, ["era5-step"])
    assert result.exit_code == 0
    assert "ERA5 DONE" in result.output


def test_era5_step_pending_exit_code(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    out = tmp_path / "clim.nc"
    monkeypatch.setattr(download, "source_path", lambda _sid: out)

    def pending(path: Path, wait: bool = True) -> Path:
        assert wait is False
        raise era5.Era5PendingError("job-1 is queued")

    monkeypatch.setattr(era5, "build_climatology", pending)
    result = CliRunner().invoke(app, ["era5-step"])
    assert result.exit_code == ERA5_PENDING_EXIT
    assert "ERA5 PENDING" in result.output
