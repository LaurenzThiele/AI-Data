"""``fetch_to_file`` retries dropped connections and 5xx, but not 4xx."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import requests

from dcsite import download


class _Resp:
    def __init__(self, status: int, body: bytes = b"ok") -> None:
        self.status_code = status
        self._body = body

    def __enter__(self) -> _Resp:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")

    def iter_content(self, _n: int) -> list[bytes]:
        return [self._body]


def _patch(monkeypatch: pytest.MonkeyPatch, outcomes: list[Any]) -> list[str]:
    calls: list[str] = []

    def fake_get(url: str, **_kw: object) -> _Resp:
        calls.append(url)
        out = outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return out

    monkeypatch.setattr(download.requests, "get", fake_get)
    monkeypatch.setattr(download.time, "sleep", lambda _s: None)
    return calls


def test_retries_then_succeeds(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _patch(
        monkeypatch,
        [requests.ConnectionError("Remote end closed connection"), _Resp(503), _Resp(200, b"data")],
    )
    dest = tmp_path / "f.bin"
    download.fetch_to_file("https://example.org/f", dest)
    assert dest.read_bytes() == b"data"
    assert len(calls) == 3
    assert not dest.with_suffix(".bin.part").exists()


def test_gives_up_after_attempts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _patch(monkeypatch, [requests.ConnectionError("down")] * 3)
    with pytest.raises(requests.ConnectionError):
        download.fetch_to_file("https://example.org/f", tmp_path / "f", attempts=3)


def test_client_error_not_retried(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _patch(monkeypatch, [_Resp(404)])
    with pytest.raises(requests.HTTPError):
        download.fetch_to_file("https://example.org/missing", tmp_path / "f")
    assert len(calls) == 1
