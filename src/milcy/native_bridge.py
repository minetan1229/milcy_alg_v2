"""L2 Python bridge for Stage N0 native C++/CUDA smoke boundary (ADR-3 / T-12).

Loads the compiled ``_milcy_native`` nanobind extension when available; otherwise
provides a deterministic CPU NumPy reference enforcing the exact same strict
1D C-contiguous ``float32``/``float64`` contract (no implicit dtype or layout copy)
so Main PC (``MILCY_ENABLE_CUDA=OFF``) and Gate A CI run full contract tests.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from numpy.typing import NDArray

try:
    import _milcy_native as _native  # type: ignore[import-not-found]
except ModuleNotFoundError as exc:
    if exc.name == "_milcy_native":
        _native = None
    else:
        raise


def native_extension_loaded() -> bool:
    """Return True if the compiled ``_milcy_native`` extension is imported."""
    return _native is not None


def _validate_real_scalar(name: str, val: float) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float, np.floating)):
        raise TypeError(f"{name} must be a real scalar, got {type(val).__name__}")
    return float(val)


def _validate_1d_c_contig(
    x: NDArray[Any],
    *,
    expected_dtype: np.dtype[Any],
) -> None:
    if type(x) is not np.ndarray:
        raise TypeError(f"expected exact numpy.ndarray, got {type(x).__name__}")
    if x.ndim != 1:
        raise TypeError(f"expected 1D array, got ndim={x.ndim}")
    if x.dtype != expected_dtype:
        raise TypeError(
            f"strict dtype mismatch (noconvert): expected {expected_dtype}, "
            f"got {x.dtype}"
        )
    if not x.flags["C_CONTIGUOUS"]:
        raise TypeError("array must be C-contiguous (noconvert)")


def smoke_probe_cpu_f64(
    x: NDArray[np.float64],
    a: float,
    b: float,
) -> NDArray[np.float64]:
    """Run Stage N0 smoke probe in float64 (native if built, else NumPy ref)."""
    _validate_1d_c_contig(x, expected_dtype=np.dtype(np.float64))
    a_val = _validate_real_scalar("a", a)
    b_val = _validate_real_scalar("b", b)
    if _native is not None:
        return np.asarray(_native.smoke_probe_cpu_f64(x, a_val, b_val))
    lin = np.float64(a_val) * x + np.float64(b_val)
    norm = np.sqrt(np.float64(1.0) + lin * lin)
    out = (lin / norm) + np.float64(0.25) * (np.sin(lin) * np.cos(lin))
    return np.asarray(out, dtype=np.float64)


def smoke_probe_cpu_f32(
    x: NDArray[np.float32],
    a: float,
    b: float,
) -> NDArray[np.float32]:
    """Run Stage N0 smoke probe in float32 (native if built, else NumPy ref)."""
    _validate_1d_c_contig(x, expected_dtype=np.dtype(np.float32))
    a_val = _validate_real_scalar("a", a)
    b_val = _validate_real_scalar("b", b)
    if _native is not None:
        return np.asarray(_native.smoke_probe_cpu_f32(x, a_val, b_val))
    a32 = np.float32(a_val)
    b32 = np.float32(b_val)
    lin = np.asarray(a32 * x + b32, dtype=np.float32)
    denom = np.asarray(np.float32(1.0) + lin * lin, dtype=np.float32)
    norm = np.sqrt(denom, dtype=np.float32)
    sin_v = np.sin(lin, dtype=np.float32)
    cos_v = np.cos(lin, dtype=np.float32)
    out = np.asarray(
        (lin / norm) + np.float32(0.25) * (sin_v * cos_v), dtype=np.float32
    )
    return out
