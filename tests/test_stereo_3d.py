"""Unit tests for 2-cam 3D DLT reconstruction, calibration bar QC, and 3D OLS."""

from __future__ import annotations

import math

import numpy as np
import pytest

from milcy.contracts.mivio import validate_mivio_sidecar
from milcy.ingest.stereo_3d import (
    CameraCalibration,
    Stereo3DValidationError,
    reconstruct_3d_initial_kinematics,
    triangulate_point_dlt,
    verify_calibration_bar,
)


def _look_at_cam_from_ned(
    cam_pos_ned: tuple[float, float, float],
    target_ned: tuple[float, float, float],
    camera_id: str,
) -> CameraCalibration:
    """Build a right-handed pinhole camera in NED looking at ``target_ned``."""
    c_ned = np.array(cam_pos_ned, dtype=np.float64)
    tgt = np.array(target_ned, dtype=np.float64)
    z_axis = tgt - c_ned
    z_axis = z_axis / np.linalg.norm(z_axis)
    world_down = np.array([0.0, 0.0, 1.0], dtype=np.float64)
    x_axis = np.cross(world_down, z_axis)
    x_axis = x_axis / np.linalg.norm(x_axis)
    y_axis = np.cross(z_axis, x_axis)
    r_mat = np.vstack([x_axis, y_axis, z_axis])
    assert math.isclose(float(np.linalg.det(r_mat)), 1.0, abs_tol=1e-9)
    t_vec = -(r_mat @ c_ned)
    k_mat = np.array(
        [
            [1200.0, 0.0, 960.0],
            [0.0, 1200.0, 540.0],
            [0.0, 0.0, 1.0],
        ],
        dtype=np.float64,
    )
    return CameraCalibration(
        camera_id=camera_id,
        k_mat=k_mat,
        r_cam_from_ned=r_mat,
        t_cam_from_ned=t_vec,
    )


def _make_sidecar(
    *,
    camera_id: str,
    camera_mode: str = "2cam_led_sync",
    dataset_tier: str = "production",
    conditioning_24h: str = "verified",
    is_cfr: bool = True,
    pts_delta_jitter_ms: float = 0.05,
    led_sync_subframe: float | None = 10.0,
    led_sync_pts_ns: int | None = 1_000_000_000,
    t0_frame: int = 0,
    t1_frame: int = 20,
) -> dict[str, object]:
    return {
        "schema_version": "1.0",
        "flight_trial_id": "0000000000000",
        "camera_id": camera_id,
        "dataset_tier": dataset_tier,
        "conditioning_24h": conditioning_24h,
        "camera_mode": camera_mode,
        "pixel_origin": "top_left_center_0.0",
        "avg_frame_rate_num": 60,
        "avg_frame_rate_den": 1,
        "shutter_speed_den": 500,
        "is_cfr": is_cfr,
        "pts_delta_jitter_ms": pts_delta_jitter_ms,
        "dropped_frames": 0,
        "led_sync_subframe": (
            led_sync_subframe if camera_mode == "2cam_led_sync" else None
        ),
        "led_sync_pts_ns": led_sync_pts_ns if camera_mode == "2cam_led_sync" else None,
        "pts_to_monotonic_anchor": {
            "pts_ns": 1_000_000_000,
            "monotonic_ns": 2_000_000_000,
            "captured_at_utc": "2026-12-25T10:00:00Z",
        },
        "t0_frame": t0_frame,
        "t1_frame": t1_frame,
        "flight_time_s": (t1_frame - t0_frame) * (1.0 / 60.0),
        "video_sha256": "a" * 64,
    }


def _synth_cam_rows(
    cam: CameraCalibration,
    *,
    p0: np.ndarray,
    v0: np.ndarray,
    a0: np.ndarray,
    n_frames: int,
    dt_ns: int,
    led_ns: int,
    t0_offset_ns: int = 0,
    include_nose_tail: bool = True,
    body_axis_ned: np.ndarray | None = None,
    skip_frames: set[int] | None = None,
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    if body_axis_ned is None:
        pitch = math.radians(8.0)
        body_axis_ned = np.array([math.cos(pitch), 0.0, -math.sin(pitch)]) * 0.25
    skipped = skip_frames or set()

    for idx in range(n_frames):
        tau = (idx * dt_ns + t0_offset_ns) * 1e-9
        pts = led_ns + 500_000_000 + idx * dt_ns + t0_offset_ns
        if idx in skipped:
            rows.append(
                {
                    "frame_idx": idx,
                    "pts_ns": pts,
                    "landmark_id": "cg",
                    "u_px": None,
                    "v_px": None,
                    "confidence": 0.0,
                    "occluded": 1,
                }
            )
            continue
        pos = p0 + v0 * tau + 0.5 * a0 * tau * tau
        u, v, _ = cam.project_ned(pos)
        rows.append(
            {
                "frame_idx": idx,
                "pts_ns": pts,
                "landmark_id": "cg",
                "u_px": u,
                "v_px": v,
                "confidence": 0.99,
                "occluded": 0,
            }
        )
        if include_nose_tail:
            un, vn, _ = cam.project_ned(pos + 0.5 * body_axis_ned)
            ut, vt, _ = cam.project_ned(pos - 0.5 * body_axis_ned)
            rows.append(
                {
                    "frame_idx": idx,
                    "pts_ns": pts,
                    "landmark_id": "nose",
                    "u_px": un,
                    "v_px": vn,
                    "confidence": 0.98,
                    "occluded": 0,
                }
            )
            rows.append(
                {
                    "frame_idx": idx,
                    "pts_ns": pts,
                    "landmark_id": "tail",
                    "u_px": ut,
                    "v_px": vt,
                    "confidence": 0.98,
                    "occluded": 0,
                }
            )
    return rows


def test_camera_calibration_immutability_and_left_handed_rejection() -> None:
    k_mat = np.eye(3)
    k_mat[0, 0] = k_mat[1, 1] = 1000.0
    r_left = np.diag([1.0, 1.0, -1.0])
    with pytest.raises(Stereo3DValidationError) as exc_info:
        CameraCalibration("cam1", k_mat, r_left, np.zeros(3))
    assert exc_info.value.code == "NON_RIGHT_HANDED_ROTATION"

    # Defensive copy + readonly flags prevent post-construction tampering
    r_ok = np.eye(3)
    t_ok = np.array([0.0, 0.0, 2.0])
    cam = CameraCalibration("cam1", k_mat, r_ok, t_ok)
    r_ok[0, 0] = -999.0
    assert cam.r_cam_from_ned[0, 0] == 1.0
    with pytest.raises(ValueError):
        cam.r_cam_from_ned[0, 0] = -1.0
    with pytest.raises(ValueError):
        cam.projection_matrix[0, 0] = -1.0


def test_calibration_bar_passes_and_detects_parallel_rays() -> None:
    cam1 = _look_at_cam_from_ned((0.0, 3.0, -1.5), (1.0, 0.0, -1.5), "cam1")
    cam2 = _look_at_cam_from_ned((2.5, 3.0, -1.5), (1.0, 0.0, -1.5), "cam2")
    p_a = np.array([0.5, 0.0, -1.5])
    p_b = np.array([1.5, 0.0, -1.5])
    u1a, v1a, _ = cam1.project_ned(p_a)
    u1b, v1b, _ = cam1.project_ned(p_b)
    u2a, v2a, _ = cam2.project_ned(p_a)
    u2b, v2b, _ = cam2.project_ned(p_b)

    res = verify_calibration_bar(
        cam1,
        cam2,
        uv1_a=(u1a, v1a),
        uv1_b=(u1b, v1b),
        uv2_a=(u2a, v2a),
        uv2_b=(u2b, v2b),
        known_length_m=1.0,
    )
    assert res.passed is True
    assert res.scale_error_rel < 1e-6
    assert res.reproj_rms_px < 1e-6
    assert res.min_ray_angle_deg > 25.0

    cam2_near = _look_at_cam_from_ned((0.05, 3.0, -1.5), (1.0, 0.0, -1.5), "cam2")
    u2an, v2an, _ = cam2_near.project_ned(p_a)
    u2bn, v2bn, _ = cam2_near.project_ned(p_b)
    res_bad = verify_calibration_bar(
        cam1,
        cam2_near,
        uv1_a=(u1a, v1a),
        uv1_b=(u1b, v1b),
        uv2_a=(u2an, v2an),
        uv2_b=(u2bn, v2bn),
        known_length_m=1.0,
        min_ray_angle_deg=15.0,
    )
    assert res_bad.passed is False
    assert "CALIBRATION_BAR_PARALLEL_RAY_DEGENERACY" in res_bad.failure_reasons


def test_reconstruct_3d_exact_recovery_with_euler_zyx_2pt_theta0() -> None:
    cam1 = _look_at_cam_from_ned((-1.0, 3.5, -1.5), (1.0, 0.0, -1.5), "cam1")
    cam2 = _look_at_cam_from_ned((3.0, 3.5, -1.5), (1.0, 0.0, -1.5), "cam2")
    p0 = np.array([0.0, 0.0, -1.5])
    v0 = np.array([6.0, 0.0, -0.6])
    a0 = np.array([-1.2, 0.0, 9.5])

    # Yaw=35 deg, Pitch=10 deg, Roll=40 deg -> FRD +x_b in NED is roll-invariant
    psi = math.radians(35.0)
    theta_true = math.radians(10.0)
    axis_ned = (
        np.array(
            [
                math.cos(theta_true) * math.cos(psi),
                math.cos(theta_true) * math.sin(psi),
                -math.sin(theta_true),
            ]
        )
        * 0.25
    )

    dt_ns = 16_666_667
    rows1 = _synth_cam_rows(
        cam1,
        p0=p0,
        v0=v0,
        a0=a0,
        n_frames=15,
        dt_ns=dt_ns,
        led_ns=1_000_000_000,
        body_axis_ned=axis_ned,
    )
    rows2 = _synth_cam_rows(
        cam2,
        p0=p0,
        v0=v0,
        a0=a0,
        n_frames=15,
        dt_ns=dt_ns,
        led_ns=5_000_000_000,
        body_axis_ned=axis_ned,
    )
    sc1 = _make_sidecar(camera_id="cam1", led_sync_pts_ns=1_000_000_000, t1_frame=14)
    sc2 = _make_sidecar(camera_id="cam2", led_sync_pts_ns=5_000_000_000, t1_frame=14)
    # Verify our 20-key fixture passes the canonical mivio contract validator
    validate_mivio_sidecar(sc1, rel_path="raw/cam1.json", require_cal001=True)
    validate_mivio_sidecar(sc2, rel_path="raw/cam2.json", require_cal001=True)

    res = reconstruct_3d_initial_kinematics(
        sc1, rows1, cam1, sc2, rows2, cam2, require_production_cal001=True
    )
    assert not res.is_quarantined
    assert res.n_points_3d == 12
    assert res.p0_ned_m is not None
    assert res.v0_ned_mps is not None
    assert res.a0_ned_mps2 is not None
    assert np.allclose(res.p0_ned_m, p0, atol=1e-6)
    assert np.allclose(res.v0_ned_mps, v0, atol=1e-5)
    assert np.allclose(res.a0_ned_mps2, a0, atol=1e-4)
    assert math.isclose(res.gamma_0_rad or 0.0, math.atan2(0.6, 6.0), abs_tol=1e-6)
    assert res.theta_0_source == "observed_2pt_axis"
    assert res.theta_0_uncertainty_expanded is False
    assert math.isclose(res.theta_0_rad or 0.0, theta_true, abs_tol=1e-5)


def test_async_60fps_shutter_phase_offset_not_falsely_quarantined() -> None:
    """Genlock-free 60fps cameras with 4ms offset pass when LED sync <=2ms."""
    cam1 = _look_at_cam_from_ned((-1.0, 3.5, -1.5), (1.0, 0.0, -1.5), "cam1")
    cam2 = _look_at_cam_from_ned((3.0, 3.5, -1.5), (1.0, 0.0, -1.5), "cam2")
    p0 = np.array([0.0, 0.0, -1.5])
    v0 = np.array([5.5, 0.0, 0.2])
    a0 = np.array([-0.5, 0.0, 9.8])
    dt_ns = 16_666_667

    rows1 = _synth_cam_rows(
        cam1, p0=p0, v0=v0, a0=a0, n_frames=16, dt_ns=dt_ns, led_ns=1_000_000_000
    )
    # 4.0 ms phase shift between camera shutters (normal for non-genlocked 60fps)
    rows2 = _synth_cam_rows(
        cam2,
        p0=p0,
        v0=v0,
        a0=a0,
        n_frames=16,
        dt_ns=dt_ns,
        led_ns=5_000_000_000,
        t0_offset_ns=4_000_000,
    )
    sc1 = _make_sidecar(camera_id="cam1", led_sync_pts_ns=1_000_000_000, t1_frame=15)
    sc2 = _make_sidecar(camera_id="cam2", led_sync_pts_ns=5_000_000_000, t1_frame=15)

    res = reconstruct_3d_initial_kinematics(
        sc1, rows1, cam1, sc2, rows2, cam2, sync_residual_ms=0.4
    )
    assert not res.is_quarantined
    assert res.t0_offset_ms is not None and math.isclose(
        res.t0_offset_ms, 4.0, abs_tol=1e-3
    )
    assert np.allclose(res.v0_ned_mps or (0, 0, 0), v0, atol=5e-2)


def test_full_interval_gap_and_nan_confidence_and_sync_and_accel_quarantine() -> None:
    cam1 = _look_at_cam_from_ned((-1.0, 8.0, -1.5), (1.0, 0.0, -1.5), "cam1")
    cam2 = _look_at_cam_from_ned((3.0, 8.0, -1.5), (1.0, 0.0, -1.5), "cam2")
    p0 = np.array([0.0, 0.0, -1.5])
    v0 = np.array([5.0, 0.0, 0.0])
    a0 = np.array([65.0, 0.0, 9.8])
    dt_ns = 16_666_667

    # 35 frames (~0.58 s) with a 15-frame (~0.25 s > 0.20 s) dropout
    gap_frames = set(range(15, 30))
    rows1 = _synth_cam_rows(
        cam1,
        p0=p0,
        v0=v0,
        a0=a0,
        n_frames=35,
        dt_ns=dt_ns,
        led_ns=1_000_000_000,
        skip_frames=gap_frames,
    )
    rows2 = _synth_cam_rows(
        cam2,
        p0=p0,
        v0=v0,
        a0=a0,
        n_frames=35,
        dt_ns=dt_ns,
        led_ns=5_000_000_000,
        skip_frames=gap_frames,
    )
    # Inject NaN confidence on one frame to ensure it is filtered out safely
    rows1[3]["confidence"] = float("nan")

    sc1 = _make_sidecar(camera_id="cam1", led_sync_pts_ns=1_000_000_000, t1_frame=34)
    sc2 = _make_sidecar(camera_id="cam2", led_sync_pts_ns=5_000_000_000, t1_frame=34)

    res = reconstruct_3d_initial_kinematics(
        sc1, rows1, cam1, sc2, rows2, cam2, sync_residual_ms=2.5
    )
    assert res.is_quarantined
    assert "SYNC_RESIDUAL_EXCEEDS_2MS" in res.quarantine_reasons
    assert "TRACK_GAP_EXCEEDS_0_20S" in res.quarantine_reasons
    assert "ACCEL_X_EXCEEDS_50_MPS2" in res.quarantine_reasons
    assert "ACCEL_NON_GRAV_EXCEEDS_50_MPS2" in res.quarantine_reasons


def test_reconstruct_3d_1pt_cg_fallback_and_near_zero_v_horiz() -> None:
    cam1 = _look_at_cam_from_ned((-1.0, 3.5, -1.5), (1.0, 0.0, -1.5), "cam1")
    cam2 = _look_at_cam_from_ned((3.0, 3.5, -1.5), (1.0, 0.0, -1.5), "cam2")
    p0 = np.array([0.0, 0.0, -1.5])
    v0 = np.array([0.0, 0.0, 5.0])  # Pure vertical drop
    a0 = np.array([0.0, 0.0, 9.8])
    dt_ns = 16_666_667

    rows1 = _synth_cam_rows(
        cam1,
        p0=p0,
        v0=v0,
        a0=a0,
        n_frames=15,
        dt_ns=dt_ns,
        led_ns=1_000_000_000,
        include_nose_tail=False,
    )
    rows2 = _synth_cam_rows(
        cam2,
        p0=p0,
        v0=v0,
        a0=a0,
        n_frames=15,
        dt_ns=dt_ns,
        led_ns=5_000_000_000,
        include_nose_tail=False,
    )
    sc1 = _make_sidecar(camera_id="cam1", led_sync_pts_ns=1_000_000_000, t1_frame=14)
    sc2 = _make_sidecar(camera_id="cam2", led_sync_pts_ns=5_000_000_000, t1_frame=14)

    trim_alpha = math.radians(4.5)
    res = reconstruct_3d_initial_kinematics(
        sc1, rows1, cam1, sc2, rows2, cam2, assumed_trim_alpha_rad=trim_alpha
    )
    assert not res.is_quarantined
    assert res.a_x_mps2 is None
    assert "NEAR_ZERO_HORIZONTAL_SPEED" in res.warnings
    assert res.theta_0_source == "assumed_trim_alpha"
    assert res.theta_0_uncertainty_expanded is True
    assert "THETA0_FALLBACK_ASSUMED_TRIM_ALPHA" in res.warnings


def test_reconstruct_3d_fail_closed_rejections() -> None:
    cam1 = _look_at_cam_from_ned((-1.0, 3.5, -1.5), (1.0, 0.0, -1.5), "cam1")
    cam2 = _look_at_cam_from_ned((3.0, 3.5, -1.5), (1.0, 0.0, -1.5), "cam2")

    # 1cam rejected
    sc1 = _make_sidecar(camera_id="cam1", camera_mode="1cam")
    sc2 = _make_sidecar(camera_id="cam2", camera_mode="2cam_led_sync")
    with pytest.raises(Stereo3DValidationError) as exc_1cam:
        reconstruct_3d_initial_kinematics(sc1, [], cam1, sc2, [], cam2)
    assert exc_1cam.value.code == "CAMERA_MODE_NOT_2CAM"

    # Mixed production/smoke tier rejected
    sc1_prod = _make_sidecar(camera_id="cam1", dataset_tier="production")
    sc2_smoke = _make_sidecar(camera_id="cam2", dataset_tier="smoke")
    with pytest.raises(Stereo3DValidationError) as exc_tier:
        reconstruct_3d_initial_kinematics(sc1_prod, [], cam1, sc2_smoke, [], cam2)
    assert exc_tier.value.code == "DATASET_TIER_MISMATCH"

    # Missing led_sync_subframe rejected
    sc1_nosub = _make_sidecar(camera_id="cam1", led_sync_subframe=None)
    sc2_ok = _make_sidecar(camera_id="cam2")
    with pytest.raises(Stereo3DValidationError) as exc_sub:
        reconstruct_3d_initial_kinematics(sc1_nosub, [], cam1, sc2_ok, [], cam2)
    assert exc_sub.value.code == "MISSING_LED_SYNC_SUBFRAME"


def test_triangulate_point_dlt_recovers_exact_ned() -> None:
    cam1 = _look_at_cam_from_ned((-1.0, 3.0, -1.0), (1.0, 0.0, -1.0), "cam1")
    cam2 = _look_at_cam_from_ned((3.0, 3.0, -1.0), (1.0, 0.0, -1.0), "cam2")
    pt = np.array([1.2, -0.3, -1.4])
    u1, v1, _ = cam1.project_ned(pt)
    u2, v2, _ = cam2.project_ned(pt)
    tri = triangulate_point_dlt(cam1, cam2, (u1, v1), (u2, v2))
    assert np.allclose(tri.point_ned, pt, atol=1e-9)
    assert tri.reproj_rms_px < 1e-9
