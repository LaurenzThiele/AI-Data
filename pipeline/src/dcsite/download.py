"""Cached, checksum-verified downloads of every registered source."""

from __future__ import annotations

import hashlib
import importlib.util
import logging
import shutil
import tarfile
import time
import zipfile
from pathlib import Path

import requests
import yaml

from dcsite.config import Source, load_registry
from dcsite.paths import CONFIG_DIR, RAW_DIR

log = logging.getLogger(__name__)
CHECKSUM_FILE = CONFIG_DIR / "checksums.yaml"
_CHUNK = 1 << 20


def sha256sum(path: Path) -> str:
    """Return the hex SHA-256 digest of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(_CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def load_checksums() -> dict[str, str]:
    """Read recorded checksums (source id → sha256)."""
    if not CHECKSUM_FILE.exists():
        return {}
    data = yaml.safe_load(CHECKSUM_FILE.read_text(encoding="utf-8")) or {}
    return {str(k): str(v) for k, v in data.items()}


def save_checksums(checksums: dict[str, str]) -> None:
    """Write checksums back to ``config/checksums.yaml`` (sorted, stable)."""
    header = "# SHA-256 of every downloaded source (written by `dcsite download --record`).\n"
    body = yaml.safe_dump(dict(sorted(checksums.items())), sort_keys=True)
    CHECKSUM_FILE.write_text(header + body, encoding="utf-8")


def _package_path(url: str) -> Path:
    """Resolve ``package://<pkg>/<relative path>`` to a file inside an installed package."""
    pkg, _, rel = url.removeprefix("package://").partition("/")
    spec = importlib.util.find_spec(pkg)
    if spec is None or spec.origin is None:
        raise FileNotFoundError(f"package {pkg!r} is not installed")
    path = Path(spec.origin).parent / rel
    if not path.exists():
        raise FileNotFoundError(path)
    return path


RETRYABLE = (
    requests.ConnectionError,
    requests.Timeout,
    requests.exceptions.ChunkedEncodingError,
)


def fetch_to_file(
    url: str, dest: Path, timeout: int = 300, attempts: int = 5, backoff_s: float = 5.0
) -> None:
    """Stream ``url`` to ``dest`` via a ``.part`` file, retrying dropped connections and 5xx.

    Waits ``backoff_s``, 2×, 4×, … between attempts. Client errors (4xx) are not retried.
    """
    tmp = dest.with_suffix(dest.suffix + ".part")
    for attempt in range(1, attempts + 1):
        try:
            with requests.get(url, stream=True, timeout=timeout) as resp:
                if resp.status_code >= 500:
                    raise requests.ConnectionError(f"HTTP {resp.status_code} from {url}")
                resp.raise_for_status()
                with tmp.open("wb") as fh:
                    for block in resp.iter_content(_CHUNK):
                        fh.write(block)
            tmp.replace(dest)
            return
        except RETRYABLE as err:
            tmp.unlink(missing_ok=True)
            if attempt == attempts:
                raise
            wait = backoff_s * 2 ** (attempt - 1)
            log.warning(
                "download %s failed (%s); retry %d/%d in %.0f s",
                url,
                err,
                attempt,
                attempts - 1,
                wait,
            )
            time.sleep(wait)


def _fetch(url: str, dest: Path, timeout: int = 300) -> None:
    fetch_to_file(url, dest, timeout=timeout)


def source_path(source_id: str) -> Path:
    """Local path of a source's usable file (extracted member for archives)."""
    src = load_registry().sources[source_id]
    if src.url.startswith("package://"):
        return _package_path(src.url)
    path = RAW_DIR / source_id / src.filename
    if src.member:
        return RAW_DIR / source_id / Path(src.member).name
    return path


def fetch_source(source_id: str, src: Source, checksums: dict[str, str], record: bool) -> Path:
    """Download one source if missing, verify its checksum and extract archive members."""
    if src.url.startswith("package://"):
        path = _package_path(src.url)
    elif src.builder:
        from dcsite.builders import BUILDERS

        path = RAW_DIR / source_id / src.filename
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            log.info("building %s with %s", source_id, src.builder)
            BUILDERS[src.builder](path)
    else:
        folder = RAW_DIR / source_id
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / src.filename
        if not path.exists():
            log.info("downloading %s", src.url)
            _fetch(src.url, path)
    digest = sha256sum(path)
    expected = checksums.get(source_id)
    if expected and expected != digest and not record and src.builder:
        # A built file is not byte-stable (ERA5 revises recent months, upstream tiles are
        # re-issued, netCDF metadata differs); the recipe is fixed in code, so warn instead.
        log.warning("%s rebuilt from the CDS API with a new checksum %s", source_id, digest)
        checksums[source_id] = digest
    elif expected and expected != digest and not record:
        raise ValueError(
            f"checksum mismatch for {source_id}: expected {expected}, got {digest}. "
            "The upstream file changed; re-run with --record after reviewing it."
        )
    if record or not expected:
        checksums[source_id] = digest
    if src.member:
        out = path.parent / Path(src.member).name
        if not out.exists():
            if zipfile.is_zipfile(path):
                with zipfile.ZipFile(path) as zf, zf.open(src.member) as fh, out.open("wb") as dst:
                    shutil.copyfileobj(fh, dst, _CHUNK)
            else:
                with tarfile.open(path) as tar:
                    member = tar.getmember(src.member)
                    tfh = tar.extractfile(member)
                    if tfh is None:
                        raise ValueError(f"{src.member} is not a regular file")
                    out.write_bytes(tfh.read())
        return out
    return path


def download_all(only: list[str] | None = None, record: bool = False) -> dict[str, Path]:
    """Download (or verify) every registered source; returns source id → local path."""
    registry = load_registry()
    checksums = load_checksums()
    paths: dict[str, Path] = {}
    for source_id, src in registry.sources.items():
        if only and source_id not in only:
            continue
        paths[source_id] = fetch_source(source_id, src, checksums, record)
        log.info("ok %-22s %s", source_id, paths[source_id])
    save_checksums(checksums)
    return paths
