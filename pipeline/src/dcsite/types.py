"""Shared type aliases."""

from __future__ import annotations

from typing import Any

from numpy.typing import NDArray

#: A NumPy array of any float dtype (NumPy's precise dtype generics add noise, not safety, here).
Array = NDArray[Any]
