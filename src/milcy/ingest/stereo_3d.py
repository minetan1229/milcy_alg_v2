"""Two-camera 3D DLT reconstruction, calibration bar QC, and 3D initial kinematics.

Implements docs/基本設計/03 Section 4.3 (REQ-EXP-005..006, ADR-4):
- Fail-closed rejection of ``camera_mode != "2cam_led_sync"`` for 3D / CAL-001 loads.
- Strict right-handed ``T_cam_from_ned`` extrinsic validation (``det(R) == +1``,
  ``R^T R == I``) with defensive readonly copies and precomputed projection matrix.
- Normalized-camera DLT triangulation (``K^{-1}`` pre-normalization) into NED
  right-handed coordinates (+x forward/North, +y right/East, +z down; gravity
  ``g = (0, 0, +9.80665)``).
- Subframe LED sync alignment (incorporating ``led_sync_subframe``) with separate
  LED sync residual gate (``|sync_residual_ms| <= 2.0 ms``) and asynchronous
  shutter ``t0`` frame offset check.
- Full-interval ``[t0_frame, t1_frame]`` gap quarantine (``> 0.20 s``), strict
  monotonicity of ``pts_ns``, rational CFR jitter validation, and initial-window
  (``0.20 s``) 3D quadratic OLS with SVD ``rcond`` and acceleration gates.
- ``theta_0`` observation contract:
  - ``"observed_2pt_axis"`` from quality-gated triangulated ``nose`` + ``tail``.
  - ``"assumed_trim_alpha"`` fallback (``theta_0 = gamma_0 + alpha_trim``) with
    explicit metadata flag and expanded uncertainty warning.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

import numpy as np

from milcy.ingest.kinematics_2d import (
    DEFAULT_MAX_ACCEL_X_MPS2,
    DEFAULT_MIN_CONFIDENCE,
    DEFAULT_MIN_RCOND,
    DEFAULT_WINDOW_S,
)

DEFAULT_G_MPS2 = 9.80665
DEFAULT_MAX_SYNC_RESIDUAL_MS = 2.0
DEFAULT_MAX_REPROJ_RMS_PX = 3.0
DEFAULT_MIN_RAY_ANGLE_DEG = 10.0
DEFAULT_MAX_BAR_SCALE_ERR_REL = 0.01
DEFAULT_MAX_GAP_S = 0.20
DEFAULT_MIN_SHUTTER_DEN = 500
_ORTHO_TOL = 1e-4
_DET_TOL = 1e-4
_V_HORIZ_MIN_MPS = 1e-2


class Stereo3DValidationError(ValueError):
    """Fail-closed contract violation for 2-cam 3D reconstruction or CAL-001 load."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(f"[{code}] {message}")


def _validate_positive_finite(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise Stereo3DValidationError(
            "INVALID_PARAMETER", f"{name} must be a finite number > 0, got {value!r}"
        )
    val = float(value)
    if not math.isfinite(val) or val <= 0.0:
        raise Stereo3DValidationError(
            "INVALID_PARAMETER", f"{name} must be a finite number > 0, got {value!r}"
        )
    return val


def _validate_unit_interval(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise Stereo3DValidationError(
            "INVALID_PARAMETER",
            f"{name} must be a finite float in [0, 1], got {value!r}",
        )
    val = float(value)
    if not math.isfinite(val) or not (0.0 <= val <= 1.0):
        raise Stereo3DValidationError(
            "INVALID_PARAMETER",
            f"{name} must be a finite float in [0, 1], got {value!r}",
        )
    return val


def _validate_nonempty_str(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise Stereo3DValidationError(
            "INVALID_STRING", f"{name} must be a non-empty string, got {value!r}"
        )
    return value


def _validate_strict_int(
    value: object, name: str, *, min_val: int | None = None
) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise Stereo3DValidationError(
            "INVALID_INT", f"{name} must be an integer, got {value!r}"
        )
    if min_val is not None and value < min_val:
        raise Stereo3DValidationError(
            "INVALID_INT", f"{name} must be >= {min_val}, got {value}"
        )
    return value


def _to_finite_ndarray(
    arr: Any,
    expected_shape: tuple[int, ...],
    name: str,
    *,
    readonly: bool = False,
) -> np.ndarray:
    raw = np.asarray(arr)
    if raw.dtype == np.bool_ or not np.issubdtype(raw.dtype, np.number):
        raise Stereo3DValidationError(
            "INVALID_MATRIX_DTYPE",
            f"{name} must contain numeric (non-bool) values, got dtype={raw.dtype}",
        )
    out = np.array(raw, dtype=np.float64, copy=True)
    if out.shape != expected_shape:
        raise Stereo3DValidationError(
            "INVALID_MATRIX_SHAPE",
            f"{name} must have shape {expected_shape}, got {out.shape}",
        )
    if not np.all(np.isfinite(out)):
        raise Stereo3DValidationError(
            "NON_FINITE_MATRIX", f"{name} contains non-finite values"
        )
    if readonly:
        out.setflags(write=False)
    return out


@dataclass(frozen=True)
class CameraCalibration:
    """Pinhole camera intrinsics ``k_mat`` and right-handed ``T_cam_from_ned``."""

    camera_id: str
    k_mat: np.ndarray
    r_cam_from_ned: np.ndarray
    t_cam_from_ned: np.ndarray
    _projection_matrix: np.ndarray = field(init=False, repr=False, compare=False)
    _k_inv: np.ndarray = field(init=False, repr=False, compare=False)
    _center_ned: np.ndarray = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        _validate_nonempty_str(self.camera_id, "camera_id")
        k_arr = _to_finite_ndarray(self.k_mat, (3, 3), "k_mat", readonly=True)
        r_arr = _to_finite_ndarray(
            self.r_cam_from_ned, (3, 3), "r_cam_from_ned", readonly=True
        )
        t_arr = _to_finite_ndarray(
            self.t_cam_from_ned, (3,), "t_cam_from_ned", readonly=True
        )

        if k_arr[0, 0] <= 0.0 or k_arr[1, 1] <= 0.0:
            raise Stereo3DValidationError(
                "INVALID_INTRINSICS", "k_mat focal lengths fx, fy must be > 0"
            )
        if not math.isclose(float(k_arr[2, 2]), 1.0, abs_tol=1e-9):
            raise Stereo3DValidationError(
                "INVALID_INTRINSICS", "k_mat[2, 2] must equal 1"
            )
        if (
            abs(float(k_arr[1, 0])) > 1e-9
            or abs(float(k_arr[2, 0])) > 1e-9
            or abs(float(k_arr[2, 1])) > 1e-9
        ):
            raise Stereo3DValidationError(
                "INVALID_INTRINSICS", "k_mat must be upper-triangular"
            )

        ortho_err = float(np.max(np.abs(r_arr.T @ r_arr - np.eye(3))))
        if ortho_err > _ORTHO_TOL:
            raise Stereo3DValidationError(
                "NON_ORTHOGONAL_ROTATION",
                f"r_cam_from_ned orthogonality error {ortho_err:.3e} > {_ORTHO_TOL}",
            )
        det_r = float(np.linalg.det(r_arr))
        if abs(det_r - 1.0) > _DET_TOL:
            raise Stereo3DValidationError(
                "NON_RIGHT_HANDED_ROTATION",
                f"det(r_cam_from_ned)={det_r:.6f} must be +1 (right-handed NED)",
            )

        rt = np.column_stack([r_arr, t_arr])
        p_mat = np.array(k_arr @ rt, dtype=np.float64, copy=True)
        p_mat.setflags(write=False)
        k_inv = np.array(np.linalg.inv(k_arr), dtype=np.float64, copy=True)
        k_inv.setflags(write=False)
        c_ned = np.array(-(r_arr.T @ t_arr), dtype=np.float64, copy=True)
        c_ned.setflags(write=False)

        object.__setattr__(self, "k_mat", k_arr)
        object.__setattr__(self, "r_cam_from_ned", r_arr)
        object.__setattr__(self, "t_cam_from_ned", t_arr)
        object.__setattr__(self, "_projection_matrix", p_mat)
        object.__setattr__(self, "_k_inv", k_inv)
        object.__setattr__(self, "_center_ned", c_ned)

    @property
    def projection_matrix(self) -> np.ndarray:
        """Readonly 3x4 projection matrix ``P = K @ [R | t]``."""
        return self._projection_matrix

    @property
    def center_ned(self) -> np.ndarray:
        """Readonly camera optical center in NED: ``C = -R^T t``."""
        return self._center_ned

    def project_ned(
        self, p_ned: Sequence[float] | np.ndarray
    ) -> tuple[float, float, float]:
        """Project a 3D NED point to ``(u_px, v_px, z_cam_m)``."""
        p = _to_finite_ndarray(p_ned, (3,), "p_ned")
        return self._project_ned_fast(p)

    def _project_ned_fast(self, p: np.ndarray) -> tuple[float, float, float]:
        hom = self._projection_matrix[:, :3] @ p + self._projection_matrix[:, 3]
        z_cam = float(hom[2])
        if z_cam <= 0.0:
            raise Stereo3DValidationError(
                "POINT_BEHIND_CAMERA",
                f"non-positive camera depth z_cam={z_cam:.4f} in {self.camera_id}",
            )
        return float(hom[0] / z_cam), float(hom[1] / z_cam), z_cam


@dataclass(frozen=True)
class TriangulatedPoint:
    """Single 3D NED point triangulated from two camera views."""

    point_ned: tuple[float, float, float]
    reproj_err_cam1_px: float
    reproj_err_cam2_px: float
    depth_cam1_m: float
    depth_cam2_m: float
    ray_angle_deg: float

    @property
    def reproj_rms_px(self) -> float:
        return math.sqrt(
            0.5 * (self.reproj_err_cam1_px**2 + self.reproj_err_cam2_px**2)
        )


@dataclass(frozen=True)
class CalibrationBarResult:
    """Verification outcome of a static known-length calibration bar."""

    known_length_m: float
    measured_length_m: float
    scale_error_rel: float
    reproj_rms_px: float
    min_ray_angle_deg: float
    passed: bool
    failure_reasons: tuple[str, ...]


@dataclass(frozen=True)
class Kinematics3DResult:
    """Result of 2-cam 3D reconstruction and initial-window quadratic OLS."""

    flight_trial_id: str
    camera_ids: tuple[str, str]
    n_points_3d: int
    window_s: float
    sync_residual_ms: float | None
    t0_offset_ms: float | None
    rcond: float | None
    reproj_rms_px: float | None
    min_ray_angle_deg: float | None
    p0_ned_m: tuple[float, float, float] | None
    v0_ned_mps: tuple[float, float, float] | None
    a0_ned_mps2: tuple[float, float, float] | None
    v0_mps: float | None
    gamma_0_rad: float | None
    theta_0_rad: float | None
    theta_0_source: str | None
    theta_0_uncertainty_expanded: bool
    a_x_mps2: float | None
    a_non_grav_mps2: float | None
    residual_rms_m: float | None
    quarantine_reasons: tuple[str, ...]
    warnings: tuple[str, ...]

    @property
    def is_quarantined(self) -> bool:
        return len(self.quarantine_reasons) > 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "flight_trial_id": self.flight_trial_id,
            "camera_ids": list(self.camera_ids),
            "n_points_3d": self.n_points_3d,
            "window_s": self.window_s,
            "sync_residual_ms": self.sync_residual_ms,
            "t0_offset_ms": self.t0_offset_ms,
            "rcond": self.rcond,
            "reproj_rms_px": self.reproj_rms_px,
            "min_ray_angle_deg": self.min_ray_angle_deg,
            "p0_ned_m": list(self.p0_ned_m) if self.p0_ned_m is not None else None,
            "v0_ned_mps": list(self.v0_ned_mps)
            if self.v0_ned_mps is not None
            else None,
            "a0_ned_mps2": list(self.a0_ned_mps2)
            if self.a0_ned_mps2 is not None
            else None,
            "v0_mps": self.v0_mps,
            "gamma_0_rad": self.gamma_0_rad,
            "theta_0_rad": self.theta_0_rad,
            "theta_0_source": self.theta_0_source,
            "theta_0_uncertainty_expanded": self.theta_0_uncertainty_expanded,
            "a_x_mps2": self.a_x_mps2,
            "a_non_grav_mps2": self.a_non_grav_mps2,
            "residual_rms_m": self.residual_rms_m,
            "quarantine_reasons": list(self.quarantine_reasons),
            "warnings": list(self.warnings),
        }


def triangulate_point_dlt(
    cam1: CameraCalibration,
    cam2: CameraCalibration,
    uv1: tuple[float, float],
    uv2: tuple[float, float],
) -> TriangulatedPoint:
    """Triangulate a 3D NED point via K^{-1}-normalized linear DLT."""
    for idx, pair in enumerate((uv1, uv2), start=1):
        if (
            isinstance(pair[0], bool)
            or isinstance(pair[1], bool)
            or not isinstance(pair[0], (int, float))
            or not isinstance(pair[1], (int, float))
        ):
            raise Stereo3DValidationError(
                "NON_FINITE_PIXEL", f"uv{idx} must be finite numeric pairs"
            )
    u1, v1 = float(uv1[0]), float(uv1[1])
    u2, v2 = float(uv2[0]), float(uv2[1])
    if not (
        math.isfinite(u1)
        and math.isfinite(v1)
        and math.isfinite(u2)
        and math.isfinite(v2)
    ):
        raise Stereo3DValidationError(
            "NON_FINITE_PIXEL", "pixel coordinates must be finite"
        )

    # Convert to normalized camera coordinates using K^{-1} for conditioning
    xn1, yn1, _ = cam1._k_inv @ np.array([u1, v1, 1.0], dtype=np.float64)
    xn2, yn2, _ = cam2._k_inv @ np.array([u2, v2, 1.0], dtype=np.float64)

    r1, t1 = cam1.r_cam_from_ned, cam1.t_cam_from_ned
    r2, t2 = cam2.r_cam_from_ned, cam2.t_cam_from_ned

    a_mat = np.empty((4, 4), dtype=np.float64)
    a_mat[0, :3] = xn1 * r1[2] - r1[0]
    a_mat[0, 3] = xn1 * t1[2] - t1[0]
    a_mat[1, :3] = yn1 * r1[2] - r1[1]
    a_mat[1, 3] = yn1 * t1[2] - t1[1]
    a_mat[2, :3] = xn2 * r2[2] - r2[0]
    a_mat[2, 3] = xn2 * t2[2] - t2[0]
    a_mat[3, :3] = yn2 * r2[2] - r2[1]
    a_mat[3, 3] = yn2 * t2[2] - t2[1]

    row_norms = np.linalg.norm(a_mat, axis=1, keepdims=True)
    if np.any(row_norms <= 1e-12):
        raise Stereo3DValidationError(
            "DEGENERATE_DLT_MATRIX", "zero-norm row in DLT matrix"
        )
    a_norm = a_mat / row_norms
    _, _, vt = np.linalg.svd(a_norm, full_matrices=False)
    x_hom = vt[-1]
    if abs(float(x_hom[3])) <= 1e-12:
        raise Stereo3DValidationError(
            "POINT_AT_INFINITY", "triangulated homogeneous point is at infinity"
        )
    x_ned = x_hom[:3] / x_hom[3]
    if not np.all(np.isfinite(x_ned)):
        raise Stereo3DValidationError(
            "NON_FINITE_3D_POINT", "triangulated 3D point is non-finite"
        )

    u1_p, v1_p, z1 = cam1._project_ned_fast(x_ned)
    u2_p, v2_p, z2 = cam2._project_ned_fast(x_ned)
    err1 = math.hypot(u1_p - u1, v1_p - v1)
    err2 = math.hypot(u2_p - u2, v2_p - v2)

    c1 = cam1.center_ned
    c2 = cam2.center_ned
    rx1, ry1, rz1 = (
        float(x_ned[0] - c1[0]),
        float(x_ned[1] - c1[1]),
        float(x_ned[2] - c1[2]),
    )
    rx2, ry2, rz2 = (
        float(x_ned[0] - c2[0]),
        float(x_ned[1] - c2[1]),
        float(x_ned[2] - c2[2]),
    )
    n1 = math.sqrt(rx1 * rx1 + ry1 * ry1 + rz1 * rz1)
    n2 = math.sqrt(rx2 * rx2 + ry2 * ry2 + rz2 * rz2)
    if n1 <= 1e-12 or n2 <= 1e-12:
        raise Stereo3DValidationError(
            "DEGENERATE_CAMERA_RAY", "triangulated point coincides with camera center"
        )
    cos_ang = max(-1.0, min(1.0, (rx1 * rx2 + ry1 * ry2 + rz1 * rz2) / (n1 * n2)))
    ray_angle_deg = math.degrees(math.acos(cos_ang))

    return TriangulatedPoint(
        point_ned=(float(x_ned[0]), float(x_ned[1]), float(x_ned[2])),
        reproj_err_cam1_px=err1,
        reproj_err_cam2_px=err2,
        depth_cam1_m=z1,
        depth_cam2_m=z2,
        ray_angle_deg=ray_angle_deg,
    )


def verify_calibration_bar(
    cam1: CameraCalibration,
    cam2: CameraCalibration,
    *,
    uv1_a: tuple[float, float],
    uv1_b: tuple[float, float],
    uv2_a: tuple[float, float],
    uv2_b: tuple[float, float],
    known_length_m: float,
    max_scale_error_rel: float = DEFAULT_MAX_BAR_SCALE_ERR_REL,
    max_reproj_rms_px: float = DEFAULT_MAX_REPROJ_RMS_PX,
    min_ray_angle_deg: float = DEFAULT_MIN_RAY_ANGLE_DEG,
) -> CalibrationBarResult:
    """Verify static calibration-bar scale, reprojection RMS, and ray angle."""
    known_l = _validate_positive_finite(known_length_m, "known_length_m")
    scale_lim = _validate_positive_finite(max_scale_error_rel, "max_scale_error_rel")
    reproj_lim = _validate_positive_finite(max_reproj_rms_px, "max_reproj_rms_px")
    angle_lim = _validate_positive_finite(min_ray_angle_deg, "min_ray_angle_deg")
    if angle_lim > 180.0:
        raise Stereo3DValidationError(
            "INVALID_PARAMETER", f"min_ray_angle_deg must be <= 180, got {angle_lim}"
        )

    pt_a = triangulate_point_dlt(cam1, cam2, uv1_a, uv2_a)
    pt_b = triangulate_point_dlt(cam1, cam2, uv1_b, uv2_b)

    dx = pt_b.point_ned[0] - pt_a.point_ned[0]
    dy = pt_b.point_ned[1] - pt_a.point_ned[1]
    dz = pt_b.point_ned[2] - pt_a.point_ned[2]
    measured_l = math.sqrt(dx * dx + dy * dy + dz * dz)
    scale_err = abs(measured_l - known_l) / known_l
    rms_px = math.sqrt(
        0.25
        * (
            pt_a.reproj_err_cam1_px**2
            + pt_a.reproj_err_cam2_px**2
            + pt_b.reproj_err_cam1_px**2
            + pt_b.reproj_err_cam2_px**2
        )
    )
    min_ang = min(pt_a.ray_angle_deg, pt_b.ray_angle_deg)

    failures: list[str] = []
    if scale_err > scale_lim:
        failures.append("CALIBRATION_BAR_SCALE_ERROR")
    if rms_px > reproj_lim:
        failures.append("CALIBRATION_BAR_REPROJ_RMS_EXCEEDED")
    if min_ang < angle_lim:
        failures.append("CALIBRATION_BAR_PARALLEL_RAY_DEGENERACY")

    return CalibrationBarResult(
        known_length_m=known_l,
        measured_length_m=measured_l,
        scale_error_rel=scale_err,
        reproj_rms_px=rms_px,
        min_ray_angle_deg=min_ang,
        passed=len(failures) == 0,
        failure_reasons=tuple(failures),
    )


def _nominal_frame_period_ns(sidecar: Mapping[str, Any]) -> int:
    num = _validate_strict_int(
        sidecar.get("avg_frame_rate_num"), "avg_frame_rate_num", min_val=1
    )
    den = _validate_strict_int(
        sidecar.get("avg_frame_rate_den"), "avg_frame_rate_den", min_val=1
    )
    if num < 59 * den:
        raise Stereo3DValidationError(
            "INVALID_FRAME_RATE", f"fps {num}/{den} is below minimum 59.0 fps"
        )
    return int(round((den * 1_000_000_000) / num))


def _check_sidecar_cfr_ok(sidecar: Mapping[str, Any], dt_nom_ns: int) -> bool:
    if sidecar.get("is_cfr") is not True:
        return False
    jitter = sidecar.get("pts_delta_jitter_ms")
    if jitter is None:
        return True
    if isinstance(jitter, bool) or not isinstance(jitter, (int, float)):
        return False
    jitter_f = float(jitter)
    if not math.isfinite(jitter_f) or jitter_f < 0.0:
        return False
    dt_nom_ms = dt_nom_ns * 1e-6
    tol_ms = max(0.5, 0.05 * dt_nom_ms)
    return jitter_f <= tol_ms


def _validate_2cam_sidecars_fail_closed(
    sidecar1: Mapping[str, Any],
    sidecar2: Mapping[str, Any],
    *,
    require_production_cal001: bool,
) -> tuple[str, tuple[str, str], int, int, int, int, tuple[int, int], tuple[int, int]]:
    """Enforce fail-closed 2-cam sidecar contract and compute subframe LED anchors."""
    tiers: list[str] = []
    dt_noms: list[int] = []
    led_anchors: list[int] = []
    t_bounds: list[tuple[int, int]] = []

    for idx, sc in enumerate((sidecar1, sidecar2), start=1):
        mode = sc.get("camera_mode")
        if mode != "2cam_led_sync":
            raise Stereo3DValidationError(
                "CAMERA_MODE_NOT_2CAM",
                f"sidecar{idx} camera_mode={mode!r} rejected; "
                "3D/CAL-001 requires '2cam_led_sync'",
            )
        tier = sc.get("dataset_tier")
        if tier not in {"production", "smoke"}:
            raise Stereo3DValidationError(
                "INVALID_DATASET_TIER",
                f"sidecar{idx} dataset_tier={tier!r} invalid",
            )
        cond = sc.get("conditioning_24h")
        if cond not in {"verified", "omitted"}:
            raise Stereo3DValidationError(
                "INVALID_CONDITIONING",
                f"sidecar{idx} conditioning_24h={cond!r} invalid",
            )
        tiers.append(tier)

        dt_nom_ns = _nominal_frame_period_ns(sc)
        dt_noms.append(dt_nom_ns)

        led_pts = _validate_strict_int(sc.get("led_sync_pts_ns"), "led_sync_pts_ns")
        led_sub = sc.get("led_sync_subframe")
        if (
            isinstance(led_sub, bool)
            or not isinstance(led_sub, (int, float))
            or not math.isfinite(float(led_sub))
        ):
            raise Stereo3DValidationError(
                "MISSING_LED_SYNC_SUBFRAME",
                f"sidecar{idx} must provide finite led_sync_subframe",
            )
        # Apply fractional subframe offset (0 <= frac < 1) to anchor LED edge time
        sub_f = float(led_sub)
        frac_sub = sub_f - math.floor(sub_f)
        led_anchors.append(led_pts + int(round(frac_sub * dt_nom_ns)))

        t0_f = _validate_strict_int(sc.get("t0_frame"), "t0_frame", min_val=0)
        t1_f = _validate_strict_int(sc.get("t1_frame"), "t1_frame", min_val=1)
        if t1_f <= t0_f:
            raise Stereo3DValidationError(
                "INVALID_FRAME_BOUNDS",
                f"sidecar{idx} requires t0_frame < t1_frame, got {t0_f} >= {t1_f}",
            )
        t_bounds.append((t0_f, t1_f))

        if not require_production_cal001:
            continue
        if tier != "production":
            raise Stereo3DValidationError(
                "CAL001_REQUIRES_PRODUCTION",
                f"sidecar{idx} dataset_tier={tier!r} rejected for CAL-001",
            )
        if cond != "verified":
            raise Stereo3DValidationError(
                "CAL001_REQUIRES_24H_CONDITIONING",
                f"sidecar{idx} conditioning_24h={cond!r} rejected",
            )

    if tiers[0] != tiers[1]:
        raise Stereo3DValidationError(
            "DATASET_TIER_MISMATCH",
            f"dataset_tier mismatch between cameras: {tiers[0]!r} != {tiers[1]!r}",
        )

    trial1 = _validate_nonempty_str(sidecar1.get("flight_trial_id"), "flight_trial_id")
    trial2 = _validate_nonempty_str(sidecar2.get("flight_trial_id"), "flight_trial_id")
    if trial1 != trial2:
        raise Stereo3DValidationError(
            "TRIAL_ID_MISMATCH",
            f"flight_trial_id mismatch between cameras: {trial1!r} != {trial2!r}",
        )

    cam1_id = _validate_nonempty_str(sidecar1.get("camera_id"), "camera_id")
    cam2_id = _validate_nonempty_str(sidecar2.get("camera_id"), "camera_id")
    if cam1_id == cam2_id:
        raise Stereo3DValidationError(
            "DUPLICATE_CAMERA_ID",
            f"two distinct cameras required, both reported camera_id={cam1_id!r}",
        )

    return (
        trial1,
        (cam1_id, cam2_id),
        led_anchors[0],
        led_anchors[1],
        dt_noms[0],
        dt_noms[1],
        t_bounds[0],
        t_bounds[1],
    )


@dataclass(frozen=True)
class _CameraTrackBundle:
    t0_pts_ns: int | None
    t1_pts_ns: int | None
    cg: tuple[tuple[int, float, float], ...]
    nose: tuple[tuple[int, float, float], ...]
    tail: tuple[tuple[int, float, float], ...]
    non_monotonic_pts: bool
    duplicate_timestamp: bool


def _extract_camera_tracks(
    rows: Sequence[Mapping[str, Any]],
    *,
    t0_frame: int,
    t1_frame: int,
    led_anchor_ns: int,
    min_confidence: float,
) -> _CameraTrackBundle:
    """Single-pass extraction of t0/t1 PTS and valid cg/nose/tail landmark series."""
    t0_pts_ns: int | None = None
    t1_pts_ns: int | None = None
    non_monotonic = False
    duplicate_ts = False

    last_pts_by_lm: dict[str, int] = {}
    seen_pts_by_lm: dict[str, set[int]] = {"cg": set(), "nose": set(), "tail": set()}
    series_by_lm: dict[str, list[tuple[int, float, float]]] = {
        "cg": [],
        "nose": [],
        "tail": [],
    }
    frame_pts_seen: dict[int, int] = {}

    for row in rows:
        f_idx = _validate_strict_int(row.get("frame_idx"), "frame_idx", min_val=0)
        pts_ns = _validate_strict_int(row.get("pts_ns"), "pts_ns")
        if f_idx in frame_pts_seen and frame_pts_seen[f_idx] != pts_ns:
            duplicate_ts = True
        frame_pts_seen[f_idx] = pts_ns

        if f_idx == t0_frame:
            t0_pts_ns = pts_ns
        if f_idx == t1_frame:
            t1_pts_ns = pts_ns

        lm = row.get("landmark_id")
        if lm not in series_by_lm:
            continue

        prev_pts = last_pts_by_lm.get(lm)
        if prev_pts is not None and pts_ns <= prev_pts:
            non_monotonic = True
        last_pts_by_lm[lm] = pts_ns

        if pts_ns in seen_pts_by_lm[lm]:
            duplicate_ts = True
            continue
        seen_pts_by_lm[lm].add(pts_ns)

        if f_idx < t0_frame or f_idx > t1_frame:
            continue

        occ = row.get("occluded")
        if isinstance(occ, bool) or occ != 0:
            continue
        conf = row.get("confidence")
        if isinstance(conf, bool) or not isinstance(conf, (int, float)):
            continue
        conf_f = float(conf)
        if not math.isfinite(conf_f) or not (0.0 <= conf_f <= 1.0):
            continue
        if conf_f < min_confidence:
            continue

        u_px = row.get("u_px")
        v_px = row.get("v_px")
        if (
            u_px is None
            or v_px is None
            or isinstance(u_px, bool)
            or isinstance(v_px, bool)
            or not isinstance(u_px, (int, float))
            or not isinstance(v_px, (int, float))
        ):
            continue
        u_f, v_f = float(u_px), float(v_px)
        if not (math.isfinite(u_f) and math.isfinite(v_f)):
            continue
        series_by_lm[lm].append((pts_ns - led_anchor_ns, u_f, v_f))

    return _CameraTrackBundle(
        t0_pts_ns=t0_pts_ns,
        t1_pts_ns=t1_pts_ns,
        cg=tuple(sorted(series_by_lm["cg"], key=lambda x: x[0])),
        nose=tuple(sorted(series_by_lm["nose"], key=lambda x: x[0])),
        tail=tuple(sorted(series_by_lm["tail"], key=lambda x: x[0])),
        non_monotonic_pts=non_monotonic,
        duplicate_timestamp=duplicate_ts,
    )


def _interpolate_uv_at(
    series: Sequence[tuple[int, float, float]],
    target_t_ns: int,
    max_bracket_ns: int,
) -> tuple[float, float, int] | None:
    """Linearly interpolate ``(u, v, span_ns)`` at ``target_t_ns``."""
    if not series:
        return None
    if target_t_ns < series[0][0] or target_t_ns > series[-1][0]:
        return None
    lo, hi = 0, len(series) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        t_mid = series[mid][0]
        if t_mid == target_t_ns:
            return series[mid][1], series[mid][2], 0
        if t_mid < target_t_ns:
            lo = mid + 1
        else:
            hi = mid - 1
    t_left, u_left, v_left = series[hi]
    t_right, u_right, v_right = series[lo]
    span = t_right - t_left
    if span <= 0 or span > max_bracket_ns:
        return None
    alpha = (target_t_ns - t_left) / span
    return (
        u_left + alpha * (u_right - u_left),
        v_left + alpha * (v_right - v_left),
        span,
    )


def _empty_result(
    *,
    trial_id: str,
    cam_ids: tuple[str, str],
    n_points_3d: int,
    win_s: float,
    sync_residual_ms: float | None,
    t0_offset_ms: float | None,
    quarantine: Sequence[str],
    warnings: Sequence[str],
    rcond: float | None = None,
    reproj_rms_px: float | None = None,
    min_ray_angle_deg: float | None = None,
) -> Kinematics3DResult:
    return Kinematics3DResult(
        flight_trial_id=trial_id,
        camera_ids=cam_ids,
        n_points_3d=n_points_3d,
        window_s=win_s,
        sync_residual_ms=sync_residual_ms,
        t0_offset_ms=t0_offset_ms,
        rcond=rcond,
        reproj_rms_px=reproj_rms_px,
        min_ray_angle_deg=min_ray_angle_deg,
        p0_ned_m=None,
        v0_ned_mps=None,
        a0_ned_mps2=None,
        v0_mps=None,
        gamma_0_rad=None,
        theta_0_rad=None,
        theta_0_source=None,
        theta_0_uncertainty_expanded=False,
        a_x_mps2=None,
        a_non_grav_mps2=None,
        residual_rms_m=None,
        quarantine_reasons=tuple(dict.fromkeys(quarantine)),
        warnings=tuple(dict.fromkeys(warnings)),
    )


def _estimate_theta0_rad(
    *,
    b1: _CameraTrackBundle,
    b2: _CameraTrackBundle,
    cam1: CameraCalibration,
    cam2: CameraCalibration,
    t0_common_ns: int,
    window_ns: int,
    max_bracket_ns: int,
    dt_nom_ns: int,
    reproj_lim: float,
    angle_lim: float,
    gamma_0_rad: float,
    trim_alpha: float,
    warnings: list[str],
) -> tuple[float, str, bool]:
    """Estimate initial pitch angle ``theta_0`` via 2-pt rigid axis or fallback."""
    nose_by_t = {t: (u, v) for t, u, v in b1.nose}
    tail_by_t = {t: (u, v) for t, u, v in b1.tail}

    for t_led_ns in sorted(set(nose_by_t) & set(tail_by_t)):
        dt_ns = t_led_ns - t0_common_ns
        if dt_ns < 0 or dt_ns > window_ns:
            continue
        n_interp = _interpolate_uv_at(b2.nose, t_led_ns, max_bracket_ns)
        t_interp = _interpolate_uv_at(b2.tail, t_led_ns, max_bracket_ns)
        if n_interp is None or t_interp is None:
            continue
        try:
            p_nose = triangulate_point_dlt(
                cam1, cam2, nose_by_t[t_led_ns], (n_interp[0], n_interp[1])
            )
            p_tail = triangulate_point_dlt(
                cam1, cam2, tail_by_t[t_led_ns], (t_interp[0], t_interp[1])
            )
        except Stereo3DValidationError:
            continue
        if (
            p_nose.reproj_rms_px > reproj_lim
            or p_tail.reproj_rms_px > reproj_lim
            or p_nose.ray_angle_deg < angle_lim
            or p_tail.ray_angle_deg < angle_lim
        ):
            continue
        dx = p_nose.point_ned[0] - p_tail.point_ned[0]
        dy = p_nose.point_ned[1] - p_tail.point_ned[1]
        dz = p_nose.point_ned[2] - p_tail.point_ned[2]
        if math.sqrt(dx * dx + dy * dy + dz * dz) > 1e-3:
            if dt_ns > 2 * dt_nom_ns:
                warnings.append("THETA0_DELAYED_FROM_T0")
            return math.atan2(-dz, math.hypot(dx, dy)), "observed_2pt_axis", False

    warnings.append("THETA0_FALLBACK_ASSUMED_TRIM_ALPHA")
    return gamma_0_rad + trim_alpha, "assumed_trim_alpha", True


def reconstruct_3d_initial_kinematics(
    sidecar1: Mapping[str, Any],
    rows1: Sequence[Mapping[str, Any]],
    cam1: CameraCalibration,
    sidecar2: Mapping[str, Any],
    rows2: Sequence[Mapping[str, Any]],
    cam2: CameraCalibration,
    *,
    sync_residual_ms: float = 0.0,
    window_s: float = DEFAULT_WINDOW_S,
    min_confidence: float = DEFAULT_MIN_CONFIDENCE,
    min_rcond: float = DEFAULT_MIN_RCOND,
    max_sync_residual_ms: float = DEFAULT_MAX_SYNC_RESIDUAL_MS,
    max_accel_mps2: float = DEFAULT_MAX_ACCEL_X_MPS2,
    max_reproj_rms_px: float = DEFAULT_MAX_REPROJ_RMS_PX,
    min_ray_angle_deg: float = DEFAULT_MIN_RAY_ANGLE_DEG,
    max_gap_s: float = DEFAULT_MAX_GAP_S,
    require_production_cal001: bool = False,
    assumed_trim_alpha_rad: float = 0.0,
    g_mps2: float = DEFAULT_G_MPS2,
) -> Kinematics3DResult:
    """Reconstruct 3D NED initial kinematics and ``theta_0`` from 2-cam tracks."""
    (
        trial_id,
        cam_ids,
        led1_ns,
        led2_ns,
        dt_nom1_ns,
        dt_nom2_ns,
        (t0_f1, t1_f1),
        (t0_f2, t1_f2),
    ) = _validate_2cam_sidecars_fail_closed(
        sidecar1, sidecar2, require_production_cal001=require_production_cal001
    )
    if cam1.camera_id != cam_ids[0] or cam2.camera_id != cam_ids[1]:
        raise Stereo3DValidationError(
            "CALIBRATION_CAMERA_MISMATCH",
            f"calibration ids ({cam1.camera_id}, {cam2.camera_id}) != "
            f"sidecar ids {cam_ids}",
        )

    if (
        isinstance(sync_residual_ms, bool)
        or not isinstance(sync_residual_ms, (int, float))
        or not math.isfinite(float(sync_residual_ms))
    ):
        raise Stereo3DValidationError(
            "INVALID_PARAMETER", "sync_residual_ms must be a finite number"
        )
    sync_res_ms = abs(float(sync_residual_ms))

    win_s = _validate_positive_finite(window_s, "window_s")
    min_conf = _validate_unit_interval(min_confidence, "min_confidence")
    rcond_lim = _validate_positive_finite(min_rcond, "min_rcond")
    sync_lim_ms = _validate_positive_finite(
        max_sync_residual_ms, "max_sync_residual_ms"
    )
    accel_lim = _validate_positive_finite(max_accel_mps2, "max_accel_mps2")
    reproj_lim = _validate_positive_finite(max_reproj_rms_px, "max_reproj_rms_px")
    angle_lim = _validate_positive_finite(min_ray_angle_deg, "min_ray_angle_deg")
    if angle_lim > 180.0:
        raise Stereo3DValidationError(
            "INVALID_PARAMETER", f"min_ray_angle_deg must be <= 180, got {angle_lim}"
        )
    gap_lim_s = _validate_positive_finite(max_gap_s, "max_gap_s")
    g_val = _validate_positive_finite(g_mps2, "g_mps2")
    if (
        isinstance(assumed_trim_alpha_rad, bool)
        or not isinstance(assumed_trim_alpha_rad, (int, float))
        or not math.isfinite(float(assumed_trim_alpha_rad))
    ):
        raise Stereo3DValidationError(
            "INVALID_PARAMETER", "assumed_trim_alpha_rad must be a finite number"
        )
    trim_alpha = float(assumed_trim_alpha_rad)

    quarantine: list[str] = []
    warnings: list[str] = []

    if not _check_sidecar_cfr_ok(sidecar1, dt_nom1_ns) or not _check_sidecar_cfr_ok(
        sidecar2, dt_nom2_ns
    ):
        quarantine.append("NON_CFR_VIDEO")

    if sync_res_ms > sync_lim_ms:
        quarantine.append("SYNC_RESIDUAL_EXCEEDS_2MS")

    for sc in (sidecar1, sidecar2):
        shutter = sc.get("shutter_speed_den")
        if (
            isinstance(shutter, int)
            and not isinstance(shutter, bool)
            and shutter < DEFAULT_MIN_SHUTTER_DEN
        ):
            warnings.append("SHUTTER_SPEED_BELOW_500")

    b1 = _extract_camera_tracks(
        rows1,
        t0_frame=t0_f1,
        t1_frame=t1_f1,
        led_anchor_ns=led1_ns,
        min_confidence=min_conf,
    )
    b2 = _extract_camera_tracks(
        rows2,
        t0_frame=t0_f2,
        t1_frame=t1_f2,
        led_anchor_ns=led2_ns,
        min_confidence=min_conf,
    )

    if b1.non_monotonic_pts or b2.non_monotonic_pts:
        quarantine.append("NON_MONOTONIC_PTS")
    if b1.duplicate_timestamp or b2.duplicate_timestamp:
        quarantine.append("DUPLICATE_TIMESTAMP")

    if b1.t0_pts_ns is None or b2.t0_pts_ns is None:
        quarantine.append("MISSING_T0_FRAME")
        return _empty_result(
            trial_id=trial_id,
            cam_ids=cam_ids,
            n_points_3d=0,
            win_s=win_s,
            sync_residual_ms=sync_res_ms,
            t0_offset_ms=None,
            quarantine=quarantine,
            warnings=warnings,
        )

    t0_led1_ns = b1.t0_pts_ns - led1_ns
    t0_led2_ns = b2.t0_pts_ns - led2_ns
    t0_offset_ms = abs(t0_led1_ns - t0_led2_ns) * 1e-6

    dt_nom_ns = max(dt_nom1_ns, dt_nom2_ns)
    if t0_offset_ms > 1.5 * (dt_nom_ns * 1e-6):
        warnings.append("T0_FRAME_OFFSET_GT_1_5_FRAME")

    max_bracket_ns = 2 * dt_nom_ns
    window_ns = int(Decimal(str(win_s)) * Decimal("1000000000"))
    gap_ns = int(Decimal(str(gap_lim_s)) * Decimal("1000000000"))
    t0_common_ns = max(t0_led1_ns, t0_led2_ns)

    t1_common_ns: int | None = None
    if b1.t1_pts_ns is not None and b2.t1_pts_ns is not None:
        t1_common_ns = min(b1.t1_pts_ns - led1_ns, b2.t1_pts_ns - led2_ns)

    all_tri: list[tuple[int, TriangulatedPoint]] = []
    window_tri: list[tuple[int, TriangulatedPoint]] = []
    for t_led_ns, u1, v1 in b1.cg:
        dt_ns = t_led_ns - t0_common_ns
        if dt_ns < 0:
            continue
        interp = _interpolate_uv_at(b2.cg, t_led_ns, max_bracket_ns)
        if interp is None:
            continue
        u2, v2, span_ns = interp
        if span_ns > int(1.05 * dt_nom_ns):
            warnings.append("INTERPOLATION_SPAN_GT_1_FRAME")
        try:
            tri = triangulate_point_dlt(cam1, cam2, (u1, v1), (u2, v2))
        except Stereo3DValidationError:
            continue
        all_tri.append((dt_ns, tri))
        if dt_ns <= window_ns:
            window_tri.append((dt_ns, tri))

    # Full measurement-interval gap check (> max_gap_s)
    if all_tri:
        if all_tri[0][0] > gap_ns:
            quarantine.append("TRACK_GAP_EXCEEDS_0_20S")
        for i in range(1, len(all_tri)):
            if all_tri[i][0] - all_tri[i - 1][0] > gap_ns:
                quarantine.append("TRACK_GAP_EXCEEDS_0_20S")
                break
        if t1_common_ns is not None:
            total_span_ns = t1_common_ns - t0_common_ns
            if total_span_ns - all_tri[-1][0] > gap_ns:
                quarantine.append("TRACK_GAP_EXCEEDS_0_20S")

    n_pts = len(window_tri)
    if n_pts < 3:
        quarantine.append("INSUFFICIENT_OLS_POINTS")
        return _empty_result(
            trial_id=trial_id,
            cam_ids=cam_ids,
            n_points_3d=n_pts,
            win_s=win_s,
            sync_residual_ms=sync_res_ms,
            t0_offset_ms=t0_offset_ms,
            quarantine=quarantine,
            warnings=warnings,
        )

    if n_pts == 3:
        warnings.append("LOW_OLS_POINT_COUNT_3")

    reproj_rms = math.sqrt(sum(s[1].reproj_rms_px**2 for s in window_tri) / n_pts)
    min_ray_deg = min(s[1].ray_angle_deg for s in window_tri)
    if reproj_rms > reproj_lim:
        quarantine.append("REPROJECTION_RMS_EXCEEDED")
    if min_ray_deg < angle_lim:
        quarantine.append("PARALLEL_RAY_DEGENERACY")

    tau_s = np.array([dt * 1e-9 for dt, _ in window_tri], dtype=np.float64)
    s_norm = tau_s / win_s
    design = np.column_stack([np.ones_like(s_norm), s_norm, 0.5 * s_norm * s_norm])
    u_mat, singular_vals, vt_mat = np.linalg.svd(design, full_matrices=False)
    rcond_val = (
        0.0
        if (singular_vals.size < 3 or singular_vals[0] <= 0.0)
        else float(singular_vals[-1] / singular_vals[0])
    )
    if not math.isfinite(rcond_val) or rcond_val < rcond_lim:
        quarantine.append("DEGENERATE_OLS_RCOND")
        return _empty_result(
            trial_id=trial_id,
            cam_ids=cam_ids,
            n_points_3d=n_pts,
            win_s=win_s,
            sync_residual_ms=sync_res_ms,
            t0_offset_ms=t0_offset_ms,
            quarantine=quarantine,
            warnings=warnings,
            rcond=rcond_val if math.isfinite(rcond_val) else None,
            reproj_rms_px=reproj_rms,
            min_ray_angle_deg=min_ray_deg,
        )

    xyz = np.array([tri.point_ned for _, tri in window_tri], dtype=np.float64)
    coeffs = (vt_mat.T * (1.0 / singular_vals)) @ (u_mat.T @ xyz)
    residuals = xyz - (design @ coeffs)
    residual_rms_m = float(np.sqrt(np.mean(np.sum(residuals * residuals, axis=1))))

    p0 = coeffs[0]
    v0 = coeffs[1] / win_s
    a0 = coeffs[2] / (win_s * win_s)

    v0_mps = float(np.linalg.norm(v0))
    v_horiz = math.hypot(float(v0[0]), float(v0[1]))
    gamma_0_rad = math.atan2(-float(v0[2]), v_horiz)

    a_x_mps2: float | None
    if v_horiz >= _V_HORIZ_MIN_MPS:
        a_x_mps2 = float((a0[0] * v0[0] + a0[1] * v0[1]) / v_horiz)
        if abs(a_x_mps2) > accel_lim:
            quarantine.append("ACCEL_X_EXCEEDS_50_MPS2")
    else:
        a_x_mps2 = None
        warnings.append("NEAR_ZERO_HORIZONTAL_SPEED")
        if math.hypot(float(a0[0]), float(a0[1])) > accel_lim:
            quarantine.append("ACCEL_X_EXCEEDS_50_MPS2")

    g_vec = np.array([0.0, 0.0, g_val], dtype=np.float64)
    a_non_grav_mps2 = float(np.linalg.norm(a0 - g_vec))
    if a_non_grav_mps2 > accel_lim:
        quarantine.append("ACCEL_NON_GRAV_EXCEEDS_50_MPS2")

    theta_0_rad, theta_0_source, theta_0_expanded = _estimate_theta0_rad(
        b1=b1,
        b2=b2,
        cam1=cam1,
        cam2=cam2,
        t0_common_ns=t0_common_ns,
        window_ns=window_ns,
        max_bracket_ns=max_bracket_ns,
        dt_nom_ns=dt_nom_ns,
        reproj_lim=reproj_lim,
        angle_lim=angle_lim,
        gamma_0_rad=gamma_0_rad,
        trim_alpha=trim_alpha,
        warnings=warnings,
    )

    return Kinematics3DResult(
        flight_trial_id=trial_id,
        camera_ids=cam_ids,
        n_points_3d=n_pts,
        window_s=win_s,
        sync_residual_ms=sync_res_ms,
        t0_offset_ms=t0_offset_ms,
        rcond=rcond_val,
        reproj_rms_px=reproj_rms,
        min_ray_angle_deg=min_ray_deg,
        p0_ned_m=(float(p0[0]), float(p0[1]), float(p0[2])),
        v0_ned_mps=(float(v0[0]), float(v0[1]), float(v0[2])),
        a0_ned_mps2=(float(a0[0]), float(a0[1]), float(a0[2])),
        v0_mps=v0_mps,
        gamma_0_rad=gamma_0_rad,
        theta_0_rad=theta_0_rad,
        theta_0_source=theta_0_source,
        theta_0_uncertainty_expanded=theta_0_expanded,
        a_x_mps2=a_x_mps2,
        a_non_grav_mps2=a_non_grav_mps2,
        residual_rms_m=residual_rms_m,
        quarantine_reasons=tuple(dict.fromkeys(quarantine)),
        warnings=tuple(dict.fromkeys(warnings)),
    )
