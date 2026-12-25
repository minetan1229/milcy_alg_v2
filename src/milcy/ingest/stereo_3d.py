"""Two-camera 3D DLT reconstruction, calibration bar QC, and 3D initial kinematics.

Implements docs/基本設計/03 Section 4.3 (REQ-EXP-005..006, ADR-4):
- Fail-closed rejection of ``camera_mode != "2cam_led_sync"`` for 3D / CAL-001 loads.
- Strict right-handed ``T_cam_from_ned`` extrinsic validation (``det(R) == +1``,
  ``R^T R == I``) and static calibration-bar checks (3D scale error, reprojection
  RMS, and minimum ray intersection angle to prevent parallel-ray degeneracy).
- Subframe LED sync alignment and ``|sync_residual_ms| <= 2.0 ms`` gate.
- Linear DLT triangulation into NED right-handed coordinates (+x forward/North,
  +y right/East, +z down; gravity ``g = (0, 0, +9.80665)``).
- Initial-window (``0.20 s``) 3D quadratic OLS with SVD ``rcond`` check,
  producing ``(p0_ned, v0_ned, a0_ned, v0_mps, gamma_0_rad, a_x_mps2,
  a_non_grav_mps2)`` and automatic quarantine if ``|a_x_mps2| > 50`` or
  ``||a - g|| > 50 m/s^2``.
- ``theta_0`` observation contract:
  - ``"observed_2pt_axis"`` from triangulated rigid ``nose`` + ``tail`` landmarks.
  - ``"assumed_trim_alpha"`` fallback (``theta_0 = gamma_0 + alpha_trim``) with
    explicit metadata flag and expanded uncertainty warning.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import numpy as np

from milcy.ingest.kinematics_2d import (
    DEFAULT_MAX_ACCEL_X_MPS2,
    DEFAULT_MIN_CONFIDENCE,
    DEFAULT_MIN_RCOND,
    DEFAULT_WINDOW_S,
    validate_positive_finite,
    validate_unit_interval,
)

DEFAULT_G_MPS2 = 9.80665
DEFAULT_MAX_SYNC_RESIDUAL_MS = 2.0
DEFAULT_MAX_REPROJ_RMS_PX = 3.0
DEFAULT_MIN_RAY_ANGLE_DEG = 10.0
DEFAULT_MAX_BAR_SCALE_ERR_REL = 0.01
DEFAULT_MAX_GAP_S = 0.20
_ORTHO_TOL = 1e-4
_DET_TOL = 1e-4


class Stereo3DValidationError(ValueError):
    """Fail-closed contract violation for 2-cam 3D reconstruction or CAL-001 load."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(f"[{code}] {message}")


def _to_finite_ndarray(
    arr: Any, expected_shape: tuple[int, ...], name: str
) -> np.ndarray:
    try:
        out = np.asarray(arr, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise Stereo3DValidationError(
            "INVALID_MATRIX", f"{name} cannot be converted to float64 array"
        ) from exc
    if out.shape != expected_shape:
        raise Stereo3DValidationError(
            "INVALID_MATRIX_SHAPE",
            f"{name} must have shape {expected_shape}, got {out.shape}",
        )
    if not np.all(np.isfinite(out)):
        raise Stereo3DValidationError(
            "NON_FINITE_MATRIX", f"{name} contains non-finite values"
        )
    return out


@dataclass(frozen=True)
class CameraCalibration:
    """Pinhole camera intrinsics ``K`` and right-handed ``T_cam_from_ned``."""

    camera_id: str
    K: np.ndarray
    R_cam_from_ned: np.ndarray
    t_cam_from_ned: np.ndarray

    def __post_init__(self) -> None:
        if not isinstance(self.camera_id, str) or not self.camera_id.strip():
            raise Stereo3DValidationError(
                "INVALID_CAMERA_ID", "camera_id must be a non-empty string"
            )
        k_mat = _to_finite_ndarray(self.K, (3, 3), "K")
        r_mat = _to_finite_ndarray(self.R_cam_from_ned, (3, 3), "R_cam_from_ned")
        t_vec = _to_finite_ndarray(self.t_cam_from_ned, (3,), "t_cam_from_ned")

        if k_mat[0, 0] <= 0.0 or k_mat[1, 1] <= 0.0:
            raise Stereo3DValidationError(
                "INVALID_INTRINSICS", "K focal lengths fx, fy must be > 0"
            )
        if not math.isclose(float(k_mat[2, 2]), 1.0, abs_tol=1e-9):
            raise Stereo3DValidationError("INVALID_INTRINSICS", "K[2, 2] must equal 1")
        if (
            abs(float(k_mat[1, 0])) > 1e-9
            or abs(float(k_mat[2, 0])) > 1e-9
            or abs(float(k_mat[2, 1])) > 1e-9
        ):
            raise Stereo3DValidationError(
                "INVALID_INTRINSICS", "K must be upper-triangular"
            )

        ortho_err = float(np.max(np.abs(r_mat.T @ r_mat - np.eye(3))))
        if ortho_err > _ORTHO_TOL:
            raise Stereo3DValidationError(
                "NON_ORTHOGONAL_ROTATION",
                f"R_cam_from_ned orthogonality error {ortho_err:.3e} > {_ORTHO_TOL}",
            )
        det_r = float(np.linalg.det(r_mat))
        if abs(det_r - 1.0) > _DET_TOL:
            raise Stereo3DValidationError(
                "NON_RIGHT_HANDED_ROTATION",
                f"det(R_cam_from_ned)={det_r:.6f} must be +1 (right-handed NED)",
            )

        object.__setattr__(self, "K", k_mat)
        object.__setattr__(self, "R_cam_from_ned", r_mat)
        object.__setattr__(self, "t_cam_from_ned", t_vec)

    @property
    def projection_matrix(self) -> np.ndarray:
        """3x4 projection matrix ``P = K @ [R | t]`` mapping NED to image pixels."""
        rt = np.column_stack([self.R_cam_from_ned, self.t_cam_from_ned])
        return self.K @ rt

    @property
    def center_ned(self) -> np.ndarray:
        """Camera optical center in NED coordinates: ``C = -R^T t``."""
        return -(self.R_cam_from_ned.T @ self.t_cam_from_ned)

    def project_ned(self, p_ned: np.ndarray) -> tuple[float, float, float]:
        """Project a 3D NED point to ``(u_px, v_px, z_cam_m)``."""
        p = _to_finite_ndarray(p_ned, (3,), "p_ned")
        p_cam = self.R_cam_from_ned @ p + self.t_cam_from_ned
        z_cam = float(p_cam[2])
        if z_cam <= 0.0:
            raise Stereo3DValidationError(
                "POINT_BEHIND_CAMERA",
                f"non-positive camera depth z_cam={z_cam:.4f} "
                f"in {self.camera_id}",
            )
        hom = self.K @ p_cam
        return float(hom[0] / hom[2]), float(hom[1] / hom[2]), z_cam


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
    sync_residual_ms: float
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
    """Triangulate a 3D NED point from two pixel observations via linear DLT."""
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

    p1 = cam1.projection_matrix
    p2 = cam2.projection_matrix

    a_mat = np.vstack(
        [
            u1 * p1[2] - p1[0],
            v1 * p1[2] - p1[1],
            u2 * p2[2] - p2[0],
            v2 * p2[2] - p2[1],
        ]
    )
    # Row-normalize for numerical conditioning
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

    u1_p, v1_p, z1 = cam1.project_ned(x_ned)
    u2_p, v2_p, z2 = cam2.project_ned(x_ned)
    err1 = math.hypot(u1_p - u1, v1_p - v1)
    err2 = math.hypot(u2_p - u2, v2_p - v2)

    ray1 = x_ned - cam1.center_ned
    ray2 = x_ned - cam2.center_ned
    n1 = float(np.linalg.norm(ray1))
    n2 = float(np.linalg.norm(ray2))
    if n1 <= 1e-12 or n2 <= 1e-12:
        raise Stereo3DValidationError(
            "DEGENERATE_CAMERA_RAY", "triangulated point coincides with camera center"
        )
    cos_ang = max(-1.0, min(1.0, float(np.dot(ray1, ray2) / (n1 * n2))))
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
    known_l = validate_positive_finite(known_length_m, "known_length_m")
    scale_lim = validate_positive_finite(max_scale_error_rel, "max_scale_error_rel")
    reproj_lim = validate_positive_finite(max_reproj_rms_px, "max_reproj_rms_px")
    angle_lim = validate_positive_finite(min_ray_angle_deg, "min_ray_angle_deg")

    pt_a = triangulate_point_dlt(cam1, cam2, uv1_a, uv2_a)
    pt_b = triangulate_point_dlt(cam1, cam2, uv1_b, uv2_b)

    vec = np.array(pt_b.point_ned, dtype=np.float64) - np.array(
        pt_a.point_ned, dtype=np.float64
    )
    measured_l = float(np.linalg.norm(vec))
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


def _validate_2cam_sidecars_fail_closed(
    sidecar1: dict[str, Any],
    sidecar2: dict[str, Any],
    *,
    require_production_cal001: bool,
) -> tuple[str, tuple[str, str], int, int]:
    """Enforce fail-closed 2-cam mode and return trial_id, cam_ids, led_pts_ns pair."""
    for idx, sc in enumerate((sidecar1, sidecar2), start=1):
        mode = sc.get("camera_mode")
        if mode != "2cam_led_sync":
            raise Stereo3DValidationError(
                "CAMERA_MODE_NOT_2CAM",
                f"sidecar{idx} camera_mode={mode!r} rejected; "
                "3D/CAL-001 requires '2cam_led_sync'",
            )
        if require_production_cal001:
            if sc.get("dataset_tier") != "production":
                raise Stereo3DValidationError(
                    "CAL001_REQUIRES_PRODUCTION",
                    f"sidecar{idx} dataset_tier={sc.get('dataset_tier')!r} "
                    "rejected for CAL-001",
                )
            if sc.get("conditioning_24h") != "verified":
                raise Stereo3DValidationError(
                    "CAL001_REQUIRES_24H_CONDITIONING",
                    f"sidecar{idx} conditioning_24h="
                    f"{sc.get('conditioning_24h')!r} rejected",
                )

    trial1 = str(sidecar1["flight_trial_id"])
    trial2 = str(sidecar2["flight_trial_id"])
    if trial1 != trial2:
        raise Stereo3DValidationError(
            "TRIAL_ID_MISMATCH",
            f"flight_trial_id mismatch between cameras: {trial1!r} != {trial2!r}",
        )

    cam1_id = str(sidecar1["camera_id"])
    cam2_id = str(sidecar2["camera_id"])
    if cam1_id == cam2_id:
        raise Stereo3DValidationError(
            "DUPLICATE_CAMERA_ID",
            f"two distinct cameras required, both reported camera_id={cam1_id!r}",
        )

    led1 = sidecar1.get("led_sync_pts_ns")
    led2 = sidecar2.get("led_sync_pts_ns")
    if (
        isinstance(led1, bool)
        or not isinstance(led1, int)
        or isinstance(led2, bool)
        or not isinstance(led2, int)
    ):
        raise Stereo3DValidationError(
            "MISSING_LED_SYNC_PTS",
            "both cameras must provide integer led_sync_pts_ns",
        )
    return trial1, (cam1_id, cam2_id), led1, led2


def _extract_valid_landmark_series(
    rows: Sequence[dict[str, Any]],
    *,
    landmark_id: str,
    t0_frame: int,
    t1_frame: int,
    led_sync_pts_ns: int,
    min_confidence: float,
) -> list[tuple[int, float, float]]:
    """Return sorted ``(t_led_ns, u_px, v_px)`` for valid rows of ``landmark_id``."""
    by_t: dict[int, tuple[float, float]] = {}
    for row in rows:
        if row["landmark_id"] != landmark_id:
            continue
        f_idx = int(row["frame_idx"])
        if f_idx < t0_frame or f_idx > t1_frame:
            continue
        if int(row["occluded"]) != 0:
            continue
        if float(row["confidence"]) < min_confidence:
            continue
        u_px = row["u_px"]
        v_px = row["v_px"]
        if u_px is None or v_px is None:
            continue
        u_f, v_f = float(u_px), float(v_px)
        if not (math.isfinite(u_f) and math.isfinite(v_f)):
            continue
        t_led_ns = int(row["pts_ns"]) - led_sync_pts_ns
        by_t[t_led_ns] = (u_f, v_f)
    return [(t, uv[0], uv[1]) for t, uv in sorted(by_t.items())]


def _interpolate_uv_at(
    series: Sequence[tuple[int, float, float]],
    target_t_ns: int,
    max_bracket_ns: int,
) -> tuple[float, float] | None:
    """Linearly interpolate ``(u, v)`` at ``target_t_ns`` from sorted series."""
    if not series:
        return None
    # Exact match or bracketing pair via binary search
    lo, hi = 0, len(series) - 1
    if target_t_ns < series[0][0] or target_t_ns > series[-1][0]:
        return None
    while lo <= hi:
        mid = (lo + hi) // 2
        t_mid = series[mid][0]
        if t_mid == target_t_ns:
            return series[mid][1], series[mid][2]
        if t_mid < target_t_ns:
            lo = mid + 1
        else:
            hi = mid - 1
    # hi < target < lo
    t_left, u_left, v_left = series[hi]
    t_right, u_right, v_right = series[lo]
    span = t_right - t_left
    if span <= 0 or span > max_bracket_ns:
        return None
    alpha = (target_t_ns - t_left) / span
    return (
        u_left + alpha * (u_right - u_left),
        v_left + alpha * (v_right - v_left),
    )


def _find_frame_pts_ns(rows: Sequence[dict[str, Any]], frame_idx: int) -> int | None:
    for row in rows:
        if int(row["frame_idx"]) == frame_idx:
            return int(row["pts_ns"])
    return None


def _nominal_frame_period_ns(sidecar: dict[str, Any]) -> int:
    num = int(sidecar["avg_frame_rate_num"])
    den = int(sidecar["avg_frame_rate_den"])
    if num <= 0 or den <= 0:
        raise Stereo3DValidationError(
            "INVALID_FRAME_RATE", f"invalid rational fps {num}/{den}"
        )
    return int(round((den * 1_000_000_000) / num))


def reconstruct_3d_initial_kinematics(
    sidecar1: dict[str, Any],
    rows1: Sequence[dict[str, Any]],
    cam1: CameraCalibration,
    sidecar2: dict[str, Any],
    rows2: Sequence[dict[str, Any]],
    cam2: CameraCalibration,
    *,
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
    trial_id, cam_ids, led1_ns, led2_ns = _validate_2cam_sidecars_fail_closed(
        sidecar1, sidecar2, require_production_cal001=require_production_cal001
    )
    if cam1.camera_id != cam_ids[0] or cam2.camera_id != cam_ids[1]:
        raise Stereo3DValidationError(
            "CALIBRATION_CAMERA_MISMATCH",
            f"calibration ids ({cam1.camera_id}, {cam2.camera_id}) != "
            f"sidecar ids {cam_ids}",
        )

    win_s = validate_positive_finite(window_s, "window_s")
    min_conf = validate_unit_interval(min_confidence, "min_confidence")
    rcond_lim = validate_positive_finite(min_rcond, "min_rcond")
    sync_lim_ms = validate_positive_finite(max_sync_residual_ms, "max_sync_residual_ms")
    accel_lim = validate_positive_finite(max_accel_mps2, "max_accel_mps2")
    reproj_lim = validate_positive_finite(max_reproj_rms_px, "max_reproj_rms_px")
    angle_lim = validate_positive_finite(min_ray_angle_deg, "min_ray_angle_deg")
    gap_lim_s = validate_positive_finite(max_gap_s, "max_gap_s")
    g_val = validate_positive_finite(g_mps2, "g_mps2")
    if isinstance(assumed_trim_alpha_rad, bool) or not isinstance(
        assumed_trim_alpha_rad, (int, float)
    ):
        raise ValueError("assumed_trim_alpha_rad must be a finite number")
    trim_alpha = float(assumed_trim_alpha_rad)
    if not math.isfinite(trim_alpha):
        raise ValueError("assumed_trim_alpha_rad must be finite")

    quarantine: list[str] = []
    warnings: list[str] = []

    if not sidecar1.get("is_cfr", False) or not sidecar2.get("is_cfr", False):
        quarantine.append("NON_CFR_VIDEO")

    t0_f1, t1_f1 = int(sidecar1["t0_frame"]), int(sidecar1["t1_frame"])
    t0_f2, t1_f2 = int(sidecar2["t0_frame"]), int(sidecar2["t1_frame"])
    t0_pts1 = _find_frame_pts_ns(rows1, t0_f1)
    t0_pts2 = _find_frame_pts_ns(rows2, t0_f2)

    if t0_pts1 is None or t0_pts2 is None:
        return Kinematics3DResult(
            flight_trial_id=trial_id,
            camera_ids=cam_ids,
            n_points_3d=0,
            window_s=win_s,
            sync_residual_ms=float("nan"),
            rcond=None,
            reproj_rms_px=None,
            min_ray_angle_deg=None,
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
            quarantine_reasons=tuple(quarantine + ["MISSING_T0_FRAME"]),
            warnings=tuple(warnings),
        )

    t0_led1_ns = t0_pts1 - led1_ns
    t0_led2_ns = t0_pts2 - led2_ns
    sync_residual_ms = abs(t0_led1_ns - t0_led2_ns) * 1e-6
    if sync_residual_ms > sync_lim_ms:
        quarantine.append("SYNC_RESIDUAL_EXCEEDS_2MS")

    dt_nom_ns = max(
        _nominal_frame_period_ns(sidecar1), _nominal_frame_period_ns(sidecar2)
    )
    max_bracket_ns = 2 * dt_nom_ns
    window_ns = int(Decimal(str(win_s)) * Decimal("1000000000"))
    gap_ns = int(Decimal(str(gap_lim_s)) * Decimal("1000000000"))
    t0_common_ns = max(t0_led1_ns, t0_led2_ns)

    cg1 = _extract_valid_landmark_series(
        rows1,
        landmark_id="cg",
        t0_frame=t0_f1,
        t1_frame=t1_f1,
        led_sync_pts_ns=led1_ns,
        min_confidence=min_conf,
    )
    cg2 = _extract_valid_landmark_series(
        rows2,
        landmark_id="cg",
        t0_frame=t0_f2,
        t1_frame=t1_f2,
        led_sync_pts_ns=led2_ns,
        min_confidence=min_conf,
    )

    tri_samples: list[tuple[int, TriangulatedPoint]] = []
    for t_led_ns, u1, v1 in cg1:
        dt_ns = t_led_ns - t0_common_ns
        if dt_ns < 0 or dt_ns > window_ns:
            continue
        uv2 = _interpolate_uv_at(cg2, t_led_ns, max_bracket_ns)
        if uv2 is None:
            continue
        try:
            tri = triangulate_point_dlt(cam1, cam2, (u1, v1), uv2)
        except Stereo3DValidationError:
            continue
        tri_samples.append((dt_ns, tri))

    n_pts = len(tri_samples)
    if n_pts >= 2:
        for i in range(1, n_pts):
            if tri_samples[i][0] - tri_samples[i - 1][0] > gap_ns:
                quarantine.append("TRACK_GAP_EXCEEDS_0_20S")
                break

    if n_pts < 3:
        quarantine.append("INSUFFICIENT_OLS_POINTS")
        return Kinematics3DResult(
            flight_trial_id=trial_id,
            camera_ids=cam_ids,
            n_points_3d=n_pts,
            window_s=win_s,
            sync_residual_ms=sync_residual_ms,
            rcond=None,
            reproj_rms_px=None,
            min_ray_angle_deg=None,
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
            warnings=tuple(warnings),
        )

    if n_pts == 3:
        warnings.append("LOW_OLS_POINT_COUNT_3")

    reproj_rms = math.sqrt(
        sum(s[1].reproj_rms_px ** 2 for s in tri_samples) / n_pts
    )
    min_ray_deg = min(s[1].ray_angle_deg for s in tri_samples)
    if reproj_rms > reproj_lim:
        quarantine.append("REPROJECTION_RMS_EXCEEDED")
    if min_ray_deg < angle_lim:
        quarantine.append("PARALLEL_RAY_DEGENERACY")

    tau_s = np.array([dt * 1e-9 for dt, _ in tri_samples], dtype=np.float64)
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
        return Kinematics3DResult(
            flight_trial_id=trial_id,
            camera_ids=cam_ids,
            n_points_3d=n_pts,
            window_s=win_s,
            sync_residual_ms=sync_residual_ms,
            rcond=rcond_val if math.isfinite(rcond_val) else None,
            reproj_rms_px=reproj_rms,
            min_ray_angle_deg=min_ray_deg,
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
            warnings=tuple(warnings),
        )

    xyz = np.array([tri.point_ned for _, tri in tri_samples], dtype=np.float64)
    coeffs = (vt_mat.T * (1.0 / singular_vals)) @ (u_mat.T @ xyz)
    pred = design @ coeffs
    residuals = xyz - pred
    residual_rms_m = float(np.sqrt(np.mean(np.sum(residuals * residuals, axis=1))))

    p0 = coeffs[0]
    v0 = coeffs[1] / win_s
    a0 = coeffs[2] / (win_s * win_s)

    v0_mps = float(np.linalg.norm(v0))
    v_horiz = math.hypot(float(v0[0]), float(v0[1]))
    # NED: +z is down, so climb angle gamma_0 > 0 when vz < 0.
    gamma_0_rad = math.atan2(-float(v0[2]), v_horiz)

    # Horizontal acceleration along initial horizontal velocity (or norm if 0)
    if v_horiz > 1e-9:
        a_x_mps2 = float((a0[0] * v0[0] + a0[1] * v0[1]) / v_horiz)
    else:
        a_x_mps2 = math.hypot(float(a0[0]), float(a0[1]))

    g_vec = np.array([0.0, 0.0, g_val], dtype=np.float64)
    a_non_grav_mps2 = float(np.linalg.norm(a0 - g_vec))
    if abs(a_x_mps2) > accel_lim or a_non_grav_mps2 > accel_lim:
        quarantine.append("ACCEL_EXCEEDS_50_MPS2")

    # theta_0 observation contract: try rigid 2-point nose-tail axis in initial window
    nose1 = _extract_valid_landmark_series(
        rows1,
        landmark_id="nose",
        t0_frame=t0_f1,
        t1_frame=t1_f1,
        led_sync_pts_ns=led1_ns,
        min_confidence=min_conf,
    )
    nose2 = _extract_valid_landmark_series(
        rows2,
        landmark_id="nose",
        t0_frame=t0_f2,
        t1_frame=t1_f2,
        led_sync_pts_ns=led2_ns,
        min_confidence=min_conf,
    )
    tail1 = _extract_valid_landmark_series(
        rows1,
        landmark_id="tail",
        t0_frame=t0_f1,
        t1_frame=t1_f1,
        led_sync_pts_ns=led1_ns,
        min_confidence=min_conf,
    )
    tail2 = _extract_valid_landmark_series(
        rows2,
        landmark_id="tail",
        t0_frame=t0_f2,
        t1_frame=t1_f2,
        led_sync_pts_ns=led2_ns,
        min_confidence=min_conf,
    )

    nose_by_t = {t: (u, v) for t, u, v in nose1}
    tail_by_t = {t: (u, v) for t, u, v in tail1}
    theta_samples: list[float] = []
    for t_led_ns in sorted(set(nose_by_t) & set(tail_by_t)):
        dt_ns = t_led_ns - t0_common_ns
        if dt_ns < 0 or dt_ns > window_ns:
            continue
        n_uv2 = _interpolate_uv_at(nose2, t_led_ns, max_bracket_ns)
        t_uv2 = _interpolate_uv_at(tail2, t_led_ns, max_bracket_ns)
        if n_uv2 is None or t_uv2 is None:
            continue
        try:
            p_nose = triangulate_point_dlt(cam1, cam2, nose_by_t[t_led_ns], n_uv2)
            p_tail = triangulate_point_dlt(cam1, cam2, tail_by_t[t_led_ns], t_uv2)
        except Stereo3DValidationError:
            continue
        axis = np.array(p_nose.point_ned, dtype=np.float64) - np.array(
            p_tail.point_ned, dtype=np.float64
        )
        if float(np.linalg.norm(axis)) > 1e-3:
            theta_samples.append(
                math.atan2(-float(axis[2]), math.hypot(float(axis[0]), float(axis[1])))
            )

    if theta_samples:
        # Use initial (earliest) observed 2-point body-axis pitch angle
        theta_0_rad = float(theta_samples[0])
        theta_0_source = "observed_2pt_axis"
        theta_0_expanded = False
    else:
        theta_0_rad = gamma_0_rad + trim_alpha
        theta_0_source = "assumed_trim_alpha"
        theta_0_expanded = True
        warnings.append("THETA0_FALLBACK_ASSUMED_TRIM_ALPHA")

    return Kinematics3DResult(
        flight_trial_id=trial_id,
        camera_ids=cam_ids,
        n_points_3d=n_pts,
        window_s=win_s,
        sync_residual_ms=sync_residual_ms,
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
        warnings=tuple(warnings),
    )
