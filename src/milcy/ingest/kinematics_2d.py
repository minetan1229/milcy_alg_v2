"""2D initial-window quadratic OLS kinematics for mivio Tier 4 tracks (REQ-EXP-006).

Implements the T-10 / T-14 single-camera 2D kinematics check:
- Filters primary ``cg`` landmark rows inside ``[t0_pts_ns, t0_pts_ns + window_s]``
  with ``occluded == 0`` and ``confidence >= min_confidence``.
- Shifts timestamps with exact integer subtraction ``dt_ns = pts_ns - t0_pts_ns``
  before scaling to dimensionless ``s = tau / window_s`` in ``[0, 1]`` for
  numerically well-conditioned Vandermonde SVD.
- Requires at least 3 distinct timestamps (4+ recommended; 3 emits a warning) and
  singular-value ratio ``sigma_min / sigma_max >= min_rcond``.
- Converts image-plane accelerations when a calibrated scale ``px_per_m`` is
  supplied (``a_x_mps2`` along ``+u`` right, ``a_y_mps2`` along image-plane
  ``+v`` down), flagging ``|a_x_mps2| > 50.0 m/s^2`` for automatic quarantine.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import numpy as np

DEFAULT_WINDOW_S = 0.20
DEFAULT_MIN_CONFIDENCE = 0.5
DEFAULT_MIN_RCOND = 1e-6
DEFAULT_MAX_ACCEL_X_MPS2 = 50.0


def validate_positive_finite(value: object, name: str) -> float:
    """Validate that ``value`` is a non-bool finite number strictly > 0."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number > 0, got {value!r}")
    val = float(value)
    if not math.isfinite(val) or val <= 0.0:
        raise ValueError(f"{name} must be a finite number > 0, got {value!r}")
    return val


def validate_unit_interval(value: object, name: str) -> float:
    """Validate that ``value`` is a non-bool finite number in ``[0.0, 1.0]``."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite float in [0, 1], got {value!r}")
    val = float(value)
    if not math.isfinite(val) or not (0.0 <= val <= 1.0):
        raise ValueError(f"{name} must be a finite float in [0, 1], got {value!r}")
    return val


@dataclass(frozen=True)
class Kinematics2DResult:
    """Result of 2D initial-window quadratic OLS on the ``cg`` track."""

    n_points: int
    window_s: float
    rcond: float | None
    u0_px: float | None
    v0_px: float | None
    vu_px_s: float | None
    vv_px_s: float | None
    au_px_s2: float | None
    av_px_s2: float | None
    residual_rms_px: float | None
    px_per_m: float | None
    a_x_mps2: float | None
    a_y_mps2: float | None
    speed0_mps: float | None
    quarantine_reasons: tuple[str, ...]
    warnings: tuple[str, ...]

    @property
    def is_quarantined(self) -> bool:
        return len(self.quarantine_reasons) > 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "n_points": self.n_points,
            "window_s": self.window_s,
            "rcond": self.rcond,
            "u0_px": self.u0_px,
            "v0_px": self.v0_px,
            "vu_px_s": self.vu_px_s,
            "vv_px_s": self.vv_px_s,
            "au_px_s2": self.au_px_s2,
            "av_px_s2": self.av_px_s2,
            "residual_rms_px": self.residual_rms_px,
            "px_per_m": self.px_per_m,
            "a_x_mps2": self.a_x_mps2,
            "a_y_mps2": self.a_y_mps2,
            "speed0_mps": self.speed0_mps,
            "quarantine_reasons": list(self.quarantine_reasons),
            "warnings": list(self.warnings),
        }


def compute_2d_initial_kinematics(
    rows: Sequence[dict[str, Any]],
    *,
    t0_frame: int,
    t1_frame: int,
    window_s: float = DEFAULT_WINDOW_S,
    min_confidence: float = DEFAULT_MIN_CONFIDENCE,
    min_rcond: float = DEFAULT_MIN_RCOND,
    px_per_m: float | None = None,
    max_accel_x_mps2: float = DEFAULT_MAX_ACCEL_X_MPS2,
) -> Kinematics2DResult:
    """Fit 2D quadratic OLS over ``[t0, t0 + window_s]`` for ``cg`` landmark rows."""
    if isinstance(t0_frame, bool) or not isinstance(t0_frame, int) or t0_frame < 0:
        raise ValueError(f"t0_frame must be int >= 0, got {t0_frame!r}")
    if (
        isinstance(t1_frame, bool)
        or not isinstance(t1_frame, int)
        or t1_frame <= t0_frame
    ):
        raise ValueError(f"t1_frame must be int > t0_frame, got {t1_frame!r}")

    win_s = validate_positive_finite(window_s, "window_s")
    min_conf = validate_unit_interval(min_confidence, "min_confidence")
    rcond_lim = validate_positive_finite(min_rcond, "min_rcond")
    accel_lim = validate_positive_finite(max_accel_x_mps2, "max_accel_x_mps2")
    scale: float | None = (
        None if px_per_m is None else validate_positive_finite(px_per_m, "px_per_m")
    )

    t0_pts_ns: int | None = None
    for row in rows:
        if row["frame_idx"] == t0_frame:
            t0_pts_ns = int(row["pts_ns"])
            break
    if t0_pts_ns is None:
        return Kinematics2DResult(
            n_points=0,
            window_s=win_s,
            rcond=None,
            u0_px=None,
            v0_px=None,
            vu_px_s=None,
            vv_px_s=None,
            au_px_s2=None,
            av_px_s2=None,
            residual_rms_px=None,
            px_per_m=scale,
            a_x_mps2=None,
            a_y_mps2=None,
            speed0_mps=None,
            quarantine_reasons=("MISSING_T0_FRAME",),
            warnings=(),
        )

    window_ns = int(Decimal(str(win_s)) * Decimal("1000000000"))

    samples_by_pts: dict[int, tuple[float, float]] = {}
    for row in rows:
        if row["landmark_id"] != "cg":
            continue
        frame_idx = int(row["frame_idx"])
        if frame_idx < t0_frame or frame_idx > t1_frame:
            continue
        if int(row["occluded"]) != 0:
            continue
        if float(row["confidence"]) < min_conf:
            continue
        u_px = row["u_px"]
        v_px = row["v_px"]
        if u_px is None or v_px is None:
            continue
        u_f = float(u_px)
        v_f = float(v_px)
        if not (math.isfinite(u_f) and math.isfinite(v_f)):
            continue
        dt_ns = int(row["pts_ns"]) - t0_pts_ns
        if 0 <= dt_ns <= window_ns:
            samples_by_pts[dt_ns] = (u_f, v_f)

    sorted_dt_ns = sorted(samples_by_pts.keys())
    n_pts = len(sorted_dt_ns)
    if n_pts < 3:
        return Kinematics2DResult(
            n_points=n_pts,
            window_s=win_s,
            rcond=None,
            u0_px=None,
            v0_px=None,
            vu_px_s=None,
            vv_px_s=None,
            au_px_s2=None,
            av_px_s2=None,
            residual_rms_px=None,
            px_per_m=scale,
            a_x_mps2=None,
            a_y_mps2=None,
            speed0_mps=None,
            quarantine_reasons=("INSUFFICIENT_OLS_POINTS",),
            warnings=(),
        )

    warnings: list[str] = []
    if n_pts == 3:
        warnings.append("LOW_OLS_POINT_COUNT_3")

    tau_s = np.array([dt * 1e-9 for dt in sorted_dt_ns], dtype=np.float64)
    s = tau_s / win_s
    design = np.column_stack([np.ones_like(s), s, 0.5 * s * s])

    u_mat, singular_vals, vt_mat = np.linalg.svd(design, full_matrices=False)
    if singular_vals.size < 3 or singular_vals[0] <= 0.0:
        rcond_val = 0.0
    else:
        rcond_val = float(singular_vals[-1] / singular_vals[0])

    if not math.isfinite(rcond_val) or rcond_val < rcond_lim:
        return Kinematics2DResult(
            n_points=n_pts,
            window_s=win_s,
            rcond=rcond_val if math.isfinite(rcond_val) else None,
            u0_px=None,
            v0_px=None,
            vu_px_s=None,
            vv_px_s=None,
            au_px_s2=None,
            av_px_s2=None,
            residual_rms_px=None,
            px_per_m=scale,
            a_x_mps2=None,
            a_y_mps2=None,
            speed0_mps=None,
            quarantine_reasons=("DEGENERATE_OLS_RCOND",),
            warnings=tuple(warnings),
        )

    uv = np.array([samples_by_pts[dt] for dt in sorted_dt_ns], dtype=np.float64)
    coeffs = (vt_mat.T * (1.0 / singular_vals)) @ (u_mat.T @ uv)
    pred = design @ coeffs
    residuals = uv - pred
    rms_px = float(np.sqrt(np.mean(np.sum(residuals * residuals, axis=1))))

    u0_px = float(coeffs[0, 0])
    v0_px = float(coeffs[0, 1])
    vu_px_s = float(coeffs[1, 0] / win_s)
    vv_px_s = float(coeffs[1, 1] / win_s)
    au_px_s2 = float(coeffs[2, 0] / (win_s * win_s))
    av_px_s2 = float(coeffs[2, 1] / (win_s * win_s))

    a_x_mps2: float | None = None
    a_y_mps2: float | None = None
    speed0_mps: float | None = None
    quarantine_reasons: list[str] = []

    if scale is not None:
        a_x_mps2 = au_px_s2 / scale
        a_y_mps2 = av_px_s2 / scale
        speed0_mps = math.hypot(vu_px_s, vv_px_s) / scale
        if not math.isfinite(a_x_mps2) or abs(a_x_mps2) > accel_lim:
            quarantine_reasons.append("ACCEL_X_EXCEEDS_50_MPS2")

    return Kinematics2DResult(
        n_points=n_pts,
        window_s=win_s,
        rcond=rcond_val,
        u0_px=u0_px,
        v0_px=v0_px,
        vu_px_s=vu_px_s,
        vv_px_s=vv_px_s,
        au_px_s2=au_px_s2,
        av_px_s2=av_px_s2,
        residual_rms_px=rms_px,
        px_per_m=scale,
        a_x_mps2=a_x_mps2,
        a_y_mps2=a_y_mps2,
        speed0_mps=speed0_mps,
        quarantine_reasons=tuple(quarantine_reasons),
        warnings=tuple(warnings),
    )
