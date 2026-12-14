"""Tests for the cached, checksum-verified downloader (no network: archives are local)."""

from __future__ import annotations

import io
import tarfile
from pathlib import Path

import pytest

from dcsite import download
from dcsite.config import Source


def _source(url: str, member: str | None = None) -> Source:
    return Source(
        name="t",
        provider="p",
        url=url,
        licence="MIT",
        resolution="-",
        year="2020",
        homepage="https://example.org",
        member=member,
    )


@pytest.fixture
def raw_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(download, "RAW_DIR", tmp_path)
    return tmp_path


def test_sha256sum(tmp_path: Path) -> None:
    p = tmp_path / "a.txt"
    p.write_bytes(b"abc")
    assert download.sha256sum(p) == (
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    )


def test_cached_file_is_verified_and_recorded(raw_dir: Path) -> None:
    (raw_dir / "demo").mkdir()
    (raw_dir / "demo" / "data.csv").write_text("x\n1\n")
    src = _source("https://example.org/data.csv")
    checksums: dict[str, str] = {}
    path = download.fetch_source("demo", src, checksums, record=False)
    assert path == raw_dir / "demo" / "data.csv"
    assert checksums["demo"] == download.sha256sum(path)
    with pytest.raises(ValueError, match="checksum mismatch"):
        download.fetch_source("demo", src, {"demo": "0" * 64}, record=False)
    updated = {"demo": "0" * 64}
    download.fetch_source("demo", src, updated, record=True)
    assert updated["demo"] == checksums["demo"]


def test_tar_member_extraction(raw_dir: Path) -> None:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        payload = b'{"ok": true}'
        info = tarfile.TarInfo("package/dist/data/points.json")
        info.size = len(payload)
        tar.addfile(info, io.BytesIO(payload))
    (raw_dir / "pkg").mkdir()
    (raw_dir / "pkg" / "pkg-1.0.0.tgz").write_bytes(buf.getvalue())
    src = _source("https://registry.example/pkg-1.0.0.tgz", member="package/dist/data/points.json")
    out = download.fetch_source("pkg", src, {}, record=False)
    assert out.name == "points.json"
    assert out.read_bytes() == b'{"ok": true}'


def test_package_url_resolves_inside_installed_package() -> None:
    path = download._package_path("package://pvlib/data/LinkeTurbidities.h5")
    assert path.exists()
    with pytest.raises(FileNotFoundError):
        download._package_path("package://pvlib/data/does-not-exist.h5")


def test_zip_member_extraction(raw_dir: Path) -> None:
    import zipfile

    (raw_dir / "z").mkdir()
    with zipfile.ZipFile(raw_dir / "z" / "bundle.zip", "w") as zf:
        zf.writestr("inner/data.tif", b"tiff-bytes")
    src = _source("https://example.org/bundle.zip", member="inner/data.tif")
    out = download.fetch_source("z", src, {}, record=False)
    assert out.name == "data.tif" and out.read_bytes() == b"tiff-bytes"


def test_explicit_file_name_overrides_url() -> None:
    src = _source("https://zenodo.org/api/records/1/files/grid.gpkg/content")
    assert src.filename == "content"
    assert src.model_copy(update={"file": "grid.gpkg"}).filename == "grid.gpkg"
