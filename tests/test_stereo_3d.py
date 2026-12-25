"""Unit tests for 2-cam 3D DLT reconstruction, calibration bar QC, and 3D OLS."""

from __future__ import annotations

import math

import numpy as np
import pytest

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
    # Camera +x is right, +y is down, +z is forward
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
        K=k_mat,
        R_cam_from_ned=r_mat,
        t_cam_from_ned=t_vec,
    )


def _make_sidecar(
    *,
    camera_id: str,
    camera_mode: str = "2cam_led_sync",
    dataset_tier: str = "production",
    conditioning_24h: str = "verified",
    is_cfr: bool = True,
    led_sync_pts_ns: int = 1_000_000_000,
    t0_frame: int = 0,
    t1_frame: int = 20,
) -> dict[str, object]:
    return {
        "schema_version": "1.0",
        "flight_trial_id": "0123456789abc",
        "camera_id": camera_id,
        "dataset_tier": dataset_tier,
        "conditioning_24h": conditioning_24h,
        "camera_mode": camera_mode,
        "pixel_origin": "top_left_center_0.0",
        "avg_frame_rate_num": 60,
        "avg_frame_rate_den": 1,
        "shutter_speed_den": 500,
        "is_cfr": is_cfr,
        "pts_delta_jitter_ms": 0.05,
        "dropped_frames": 0,
        "led_sync_subframe": 10.25 if camera_mode == "2cam_led_sync" else None,
        "led_sync_pts_ns": led_sync_pts_ns if camera_mode == "2cam_led_sync" else None,
        "t0_frame": t0_frame,
        "t1_frame": t1_frame,
        "flight_time_s": 0.333333,
    }


def _synth_2cam_rows(
    cam1: CameraCalibration,
    cam2: CameraCalibration,
    *,
    p0: np.ndarray,
    v0: np.ndarray,
    a0: np.ndarray,
    n_frames: int = 15,
    dt_ns: int = 16_666_667,
    led1_ns: int = 1_000_000_000,
    led2_ns: int = 5_000_000_000,
    t0_offset_cam2_ns: int = 0,
    include_nose_tail: bool = True,
    pitch_rad: float = math.radians(8.0),
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    rows1: list[dict[str, object]] = []
    rows2: list[dict[str, object]] = []
    # Unit body axis in NED (nose - tail) along +x with climb pitch_rad (z negative)
    body_axis = np.array([math.cos(pitch_rad), 0.0, -math.sin(pitch_rad)]) * 0.25

    for idx in range(n_frames):
        tau1 = idx * dt_ns * 1e-9
        pts1 = led1_ns + 500_000_000 + idx * dt_ns
        pos1 = p0 + v0 * tau1 + 0.5 * a0 * tau1 * tau1
        u1, v1, _ = cam1.project_ned(pos1)
        rows1.append(
            {
                "frame_idx": idx,
                "pts_ns": pts1,
                "landmark_id": "cg",
                "u_px": u1,
                "v_px": v1,
                "confidence": 0.99,
                "occluded": 0,
            }
        )
        if include_nose_tail:
            un1, vn1, _ = cam1.project_ned(pos1 + 0.5 * body_axis)
            ut1, vt1, _ = cam1.project_ned(pos1 - 0.5 * body_axis)
            rows1.append(
                {
                    "frame_idx": idx,
                    "pts_ns": pts1,
                    "landmark_id": "nose",
                    "u_px": un1,
                    "v_px": vn1,
                    "confidence": 0.98,
                    "occluded": 0,
                }
            )
            rows1.append(
                {
                    "frame_idx": idx,
                    "pts_ns": pts1,
                    "landmark_id": "tail",
                    "u_px": ut1,
                    "v_px": vt1,
                    "confidence": 0.98,
                    "occluded": 0,
                }
            )

        tau2 = (idx * dt_ns + t0_offset_cam2_ns) * 1e-9
        pts2 = led2_ns + 500_000_000 + idx * dt_ns + t0_offset_cam2_ns
        pos2 = p0 + v0 * tau2 + 0.5 * a0 * tau2 * tau2
        u2, v2, _ = cam2.project_ned(pos2)
        rows2.append(
            {
                "frame_idx": idx,
                "pts_ns": pts2,
                "landmark_id": "cg",
                "u_px": u2,
                "v_px": v2,
                "confidence": 0.99,
                "occluded": 0,
            }
        )
        if include_nose_tail:
            un2, vn2, _ = cam2.project_ned(pos2 + 0.5 * body_axis)
            ut2, vt2, _ = cam2.project_ned(pos2 - 0.5 * body_axis)
            rows2.append(
                {
                    "frame_idx": idx,
                    "pts_ns": pts2,
                    "landmark_id": "nose",
                    "u_px": un2,
                    "v_px": vn2,
                    "confidence": 0.98,
                    "occluded": 0,
                }
            )
            rows2.append(
                {
                    "frame_idx": idx,
                    "pts_ns": pts2,
                    "landmark_id": "tail",
                    "u_px": ut2,
                    "v_px": vt2,
                    "confidence": 0.98,
                    "occluded": 0,
                }
            )
    return rows1, rows2


def test_camera_calibration_rejects_left_handed_rotation() -> None:
    k_mat = np.eye(3)
    k_mat[0, 0] = k_mat[1, 1] = 1000.0
    r_left = np.diag([1.0, 1.0, -1.0])
    with pytest.raises(Stereo3DValidationError) as exc_info:
        CameraCalibration("cam1", k_mat, r_left, np.zeros(3))
    assert exc_info.value.code == "NON_RIGHT_HANDED_ROTATION"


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

    # Nearly coincident cameras should fail parallel-ray degeneracy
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


def test_reconstruct_3d_exact_recovery_with_2pt_theta0() -> None:
    cam1 = _look_at_cam_from_ned((-1.0, 3.5, -1.5), (1.0, 0.0, -1.5), "cam1")
    cam2 = _look_at_cam_from_ned((3.0, 3.5, -1.5), (1.0, 0.0, -1.5), "cam2")
    p0 = np.array([0.0, 0.0, -1.5])
    v0 = np.array([6.0, 0.0, -0.6])  # Slight climb in NED (-z is up)
    a0 = np.array([-1.2, 0.0, 9.5])
    pitch_true = math.radians(10.0)

    rows1, rows2 = _synth_2cam_rows(
        cam1, cam2, p0=p0, v0=v0, a0=a0, include_nose_tail=True, pitch_rad=pitch_true
    )
    sc1 = _make_sidecar(camera_id="cam1", led_sync_pts_ns=1_000_000_000, t1_frame=14)
    sc2 = _make_sidecar(camera_id="cam2", led_sync_pts_ns=5_000_000_000, t1_frame=14)

    res = reconstruct_3d_initial_kinematics(
        sc1, rows1, cam1, sc2, rows2, cam2, require_production_cal001=True
    )
    assert not res.is_quarantined
    assert res.n_points_3d == 12  # 0..11 within 0.20s (12*16_666_667ns > 0.20s)
    assert res.p0_ned_m is not None
    assert res.v0_ned_mps is not None
    assert res.a0_ned_mps2 is not None
    assert np.allclose(res.p0_ned_m, p0, atol=1e-6)
    assert np.allclose(res.v0_ned_mps, v0, atol=1e-5)
    assert np.allclose(res.a0_ned_mps2, a0, atol=1e-4)
    assert math.isclose(res.gamma_0_rad or 0.0, math.atan2(0.6, 6.0), abs_tol=1e-6)
    assert res.theta_0_source == "observed_2pt_axis"
    assert res.theta_0_uncertainty_expanded is False
    assert math.isclose(res.theta_0_rad or 0.0, pitch_true, abs_tol=1e-5)


def test_reconstruct_3d_1pt_cg_fallback_sets_assumed_trim_alpha() -> None:
    cam1 = _look_at_cam_from_ned((-1.0, 3.5, -1.5), (1.0, 0.0, -1.5), "cam1")
    cam2 = _look_at_cam_from_ned((3.0, 3.5, -1.5), (1.0, 0.0, -1.5), "cam2")
    p0 = np.array([0.0, 0.0, -1.5])
    v0 = np.array([5.0, 0.0, 0.5])
    a0 = np.array([-0.8, 0.0, 9.8])

    rows1, rows2 = _synth_2cam_rows(
        cam1, cam2, p0=p0, v0=v0, a0=a0, include_nose_tail=False
    )
    sc1 = _make_sidecar(camera_id="cam1", led_sync_pts_ns=1_000_000_000, t1_frame=14)
    sc2 = _make_sidecar(camera_id="cam2", led_sync_pts_ns=5_000_000_000, t1_frame=14)

    trim_alpha = math.radians(4.5)
    res = reconstruct_3d_initial_kinematics(
        sc1, rows1, cam1, sc2, rows2, cam2, assumed_trim_alpha_rad=trim_alpha
    )
    assert not res.is_quarantined
    assert res.theta_0_source == "assumed_trim_alpha"
    assert res.theta_0_uncertainty_expanded is True
    assert "THETA0_FALLBACK_ASSUMED_TRIM_ALPHA" in res.warnings
    assert math.isclose(
        res.theta_0_rad or 0.0, (res.gamma_0_rad or 0.0) + trim_alpha, abs_tol=1e-9
    )


def test_reconstruct_3d_rejects_1cam_fail_closed() -> None:
    cam1 = _look_at_cam_from_ned((-1.0, 3.5, -1.5), (1.0, 0.0, -1.5), "cam1")
    cam2 = _look_at_cam_from_ned((3.0, 3.5, -1.5), (1.0, 0.0, -1.5), "cam2")
    sc1 = _make_sidecar(camera_id="cam1", camera_mode="1cam")
    sc2 = _make_sidecar(camera_id="cam2", camera_mode="2cam_led_sync")
    with pytest.raises(Stereo3DValidationError) as exc_info:
        reconstruct_3d_initial_kinematics(sc1, [], cam1, sc2, [], cam2)
    assert exc_info.value.code == "CAMERA_MODE_NOT_2CAM"


def test_reconstruct_3d_quarantines_sync_drift_and_excess_accel() -> None:
    cam1 = _look_at_cam_from_ned((-1.0, 3.5, -1.5), (1.0, 0.0, -1.5), "cam1")
    cam2 = _look_at_cam_from_ned((3.0, 3.5, -1.5), (1.0, 0.0, -1.5), "cam2")
    p0 = np.array([0.0, 0.0, -1.5])
    v0 = np.array([5.0, 0.0, 0.0])
    a0 = np.array([-65.0, 0.0, 9.8])  # Exceeds 50 m/s^2 quarantine threshold

    # 3.5 ms sync residual (> 2.0 ms)
    rows1, rows2 = _synth_2cam_rows(
        cam1, cam2, p0=p0, v0=v0, a0=a0, t0_offset_cam2_ns=3_500_000
    )
    sc1 = _make_sidecar(camera_id="cam1", led_sync_pts_ns=1_000_000_000, t1_frame=14)
    sc2 = _make_sidecar(camera_id="cam2", led_sync_pts_ns=5_000_000_000, t1_frame=14)

    res = reconstruct_3d_initial_kinematics(sc1, rows1, cam1, sc2, rows2, cam2)
    assert res.is_quarantined
    assert "SYNC_RESIDUAL_EXCEEDS_2MS" in res.quarantine_reasons
    assert "ACCEL_EXCEEDS_50_MPS2" in res.quarantine_reasons


def test_triangulate_point_dlt_recovers_exact_ned() -> None:
    cam1 = _look_at_cam_from_ned((-1.0, 3.0, -1.0), (1.0, 0.0, -1.0), "cam1")
    cam2 = _look_at_cam_from_ned((3.0, 3.0, -1.0), (1.0, 0.0, -1.0), "cam2")
    pt = np.array([1.2, -0.3, -1.4])
    u1, v1, _ = cam1.project_ned(pt)
    u2, v2, _ = cam2.project_ned(pt)
    tri = triangulate_point_dlt(cam1, cam2, (u1, v1), (u2, v2))
    assert np.allclose(tri.point_ned, pt, atol=1e-9)
    assert tri.reproj_rms_px < 1e-9
