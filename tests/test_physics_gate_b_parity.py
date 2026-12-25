"""Tests for T-18 6DOF+VLM Gate B L1-L4 parity, dt/2 compaction, and OCI script."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from milcy.physics.gate_b_parity import (
    L1_ATOL,
    L1_RTOL,
    L2_ATOL,
    L2_QUAT_NORM_TOL,
    L2_RTOL,
    L3_POS_ATOL_M,
    L3_TIME_ATOL_S,
    L3_TIME_RTOL,
    L4_ENERGY_TOL_FP32,
    L4_ENERGY_TOL_FP64,
    GateBParityReport,
    check_parity_close,
    run_native_gate_b_parity,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
NATIVE_DIR = REPO_ROOT / "native"
T18_OCI_SCRIPT = REPO_ROOT / "scripts" / "run_t18_gate_b_oci.sh"


def test_check_parity_close_semantics() -> None:
    assert L2_RTOL == 1e-4 and L2_ATOL == 1e-6
    assert L3_TIME_RTOL == 5e-3 and L3_TIME_ATOL_S == 0.01

    ok, ratio = check_parity_close(1.0, 1.0 + 5e-5, rtol=L1_RTOL, atol=L1_ATOL)
    assert ok is True
    assert 0.0 < ratio < 1.0

    ok_fail, ratio_fail = check_parity_close(
        1.0, 1.0 + 5e-4, rtol=L1_RTOL, atol=L1_ATOL
    )
    assert ok_fail is False
    assert ratio_fail > 1.0

    ok_zero, ratio_zero = check_parity_close(0.0, 0.0, rtol=0.0, atol=0.0)
    assert ok_zero is True
    assert ratio_zero == 0.0

    with pytest.raises(ValueError, match="finite"):
        check_parity_close(float("nan"), 0.0, rtol=1e-4, atol=1e-6)
    with pytest.raises(ValueError, match="non-negative"):
        check_parity_close(1.0, 1.0, rtol=-1e-4, atol=1e-6)


def test_gate_b_parity_report_rejects_invalid_json() -> None:
    with pytest.raises(ValueError, match="Non-standard JSON constant"):
        GateBParityReport.from_json('{"all_passed": NaN}')

    with pytest.raises(ValueError, match="schema mismatch"):
        GateBParityReport.from_json(json.dumps({"all_passed": True}))

    inconsistent = {
        "all_passed": True,
        "backend": "cpu_fp32",
        "device_major": 0,
        "device_minor": 0,
        "tf32_override_off": True,
        "l1_single_rhs": {"passed": True},
        "l2_rk4_step": {"passed": False},
        "l3_multistep_glide": {"passed": True},
        "l4_energy_and_compaction": {"passed": True},
    }
    with pytest.raises(ValueError, match="Inconsistent all_passed"):
        GateBParityReport.from_json(json.dumps(inconsistent))


def test_native_gate_b_l1_to_l4_parity_and_compaction(tmp_path: Path) -> None:
    if shutil.which("cmake") is None:
        pytest.skip("cmake not installed")

    build_dir = tmp_path / "native_build"
    cfg = subprocess.run(
        [
            "cmake",
            "-S",
            str(NATIVE_DIR),
            "-B",
            str(build_dir),
            "-DCMAKE_BUILD_TYPE=Release",
            "-DMILCY_ENABLE_CUDA=OFF",
            "-DMILCY_BUILD_PYTHON=OFF",
            "-DMILCY_BUILD_TESTS=ON",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert cfg.returncode == 0, cfg.stderr

    bld = subprocess.run(
        [
            "cmake",
            "--build",
            str(build_dir),
            "--target",
            "milcy_test_physics_gate_b_parity",
            "--parallel",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert bld.returncode == 0, bld.stderr

    exe = build_dir / "milcy_test_physics_gate_b_parity"
    report = run_native_gate_b_parity(exe, use_cuda=False)

    assert report.all_passed is True
    assert report.backend == "cpu_fp32"
    assert report.tf32_override_off is True

    # L1: Single RHS + AIC residuals
    assert report.l1_single_rhs["passed"] is True
    assert report.l1_single_rhs["aic_res_fp64"] <= 1e-12
    assert report.l1_single_rhs["aic_res_fp32"] <= 1e-5
    assert report.l1_single_rhs["max_bound_ratio"] <= 1.0

    # L2: 1-step RK4 + pre-renormalization quaternion norm
    assert report.l2_rk4_step["passed"] is True
    assert report.l2_rk4_step["max_bound_ratio"] <= 1.0
    assert report.l2_rk4_step["fp32_quat_norm_err"] <= L2_QUAT_NORM_TOL

    # L3: Multi-step glide batch (T = 2..5 s, dt = 0.005 s)
    assert report.l3_multistep_glide["passed"] is True
    assert report.l3_multistep_glide["n_trajectories"] == 32
    assert report.l3_multistep_glide["min_flight_time_s"] >= 2.0
    assert report.l3_multistep_glide["max_flight_time_s"] <= 5.0
    assert report.l3_multistep_glide["max_time_bound_ratio"] <= 1.0
    assert report.l3_multistep_glide["max_pos_abs_err_m"] <= L3_POS_ATOL_M
    assert report.l3_multistep_glide["max_quat_norm_err"] <= L2_QUAT_NORM_TOL

    # L4: Energy monitor + 2-pass dt/2 stream compaction + fail-closed checks
    assert report.l4_energy_and_compaction["passed"] is True
    assert report.l4_energy_and_compaction["fp64_max_delta_e_pos"] <= L4_ENERGY_TOL_FP64
    assert report.l4_energy_and_compaction["fp32_max_delta_e_pos"] <= L4_ENERGY_TOL_FP32
    assert report.l4_energy_and_compaction["compaction_flagged"] == 2
    assert report.l4_energy_and_compaction["compaction_rerun"] == 2
    assert report.l4_energy_and_compaction["compaction_recovered"] == 1
    assert report.l4_energy_and_compaction["compaction_final_anomalous"] == 1

    # Fail-closed when --cuda is requested on CPU-only build
    with pytest.raises(RuntimeError, match="MILCY_CUDA_ENABLED"):
        run_native_gate_b_parity(exe, use_cuda=True)

    # Fail-closed when unknown CLI flag is passed
    bad_cli = subprocess.run(
        [str(exe), "--unknown-flag"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert bad_cli.returncode == 2
    assert "Unknown argument" in bad_cli.stderr


def test_t18_oci_script_syntax_and_guards() -> None:
    assert T18_OCI_SCRIPT.is_file()
    res = subprocess.run(
        ["bash", "-n", str(T18_OCI_SCRIPT)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, res.stderr

    text = T18_OCI_SCRIPT.read_text(encoding="utf-8")
    assert "NVIDIA_TF32_OVERRIDE" in text
    assert "check_sass_fp64.py" in text
    assert "libmilcy_cuda_physics.so" in text
    assert "check_native_artifacts.py" in text
    assert "milcy_test_physics_gate_b_parity" in text
    assert "use_cuda=True" in text

    # Runtime fail-closed checks on NVIDIA_TF32_OVERRIDE=1 and empty string
    for bad_val in ("1", ""):
        env = dict(os.environ)
        env["NVIDIA_TF32_OVERRIDE"] = bad_val
        r = subprocess.run(
            ["bash", str(T18_OCI_SCRIPT)],
            check=False,
            capture_output=True,
            text=True,
            env=env,
        )
        assert r.returncode != 0
        assert "NVIDIA_TF32_OVERRIDE must be 0" in r.stderr


def test_gate_b_launcher_dispatch_and_t12_tf32_guards(tmp_path: Path) -> None:
    launcher = REPO_ROOT / "scripts" / "run_gate_b_oci.sh"
    t12_script = REPO_ROOT / "scripts" / "run_t12_smoke_oci.sh"
    for script in (launcher, t12_script):
        assert script.is_file()
        syn = subprocess.run(
            ["bash", "-n", str(script)],
            check=False,
            capture_output=True,
            text=True,
        )
        assert syn.returncode == 0, syn.stderr

    bad_arg = subprocess.run(
        ["bash", str(launcher), "--unknown-target"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert bad_arg.returncode == 2
    assert "Unknown target" in bad_arg.stderr

    extra_arg = subprocess.run(
        ["bash", str(launcher), "--t12", "--t18"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert extra_arg.returncode == 2
    assert "Too many arguments" in extra_arg.stderr

    for bad_val in ("1", ""):
        env = dict(os.environ)
        env["NVIDIA_TF32_OVERRIDE"] = bad_val
        r = subprocess.run(
            ["bash", str(launcher), "--t18"],
            check=False,
            capture_output=True,
            text=True,
            env=env,
        )
        assert r.returncode == 2
        assert "NVIDIA_TF32_OVERRIDE must be 0" in r.stderr

    unpinned_pin = tmp_path / "oci_pin_unpinned.json"
    unpinned_pin.write_text(
        json.dumps({"pin_mode": "local_image_id", "image_digest": "UNPINNED"}),
        encoding="utf-8",
    )
    for args in ([], ["--gate-a"], ["--t12"], ["--t18"], ["--all"]):
        env = dict(os.environ)
        env["MILCY_OCI_PIN_FILE"] = str(unpinned_pin)
        env.pop("NVIDIA_TF32_OVERRIDE", None)
        res = subprocess.run(
            ["bash", str(launcher), *args],
            check=False,
            capture_output=True,
            text=True,
            env=env,
        )
        assert res.returncode == 2
        assert "OCI digest is not pinned" in res.stderr

    bad_ref_pin = tmp_path / "oci_pin_bad_ref.json"
    bad_ref_pin.write_text(
        json.dumps(
            {
                "pin_mode": "repo_digest",
                "image_ref": "-bad ref",
                "image_digest": "sha256:" + "a" * 64,
            }
        ),
        encoding="utf-8",
    )
    env_bad_ref = dict(os.environ)
    env_bad_ref["MILCY_OCI_PIN_FILE"] = str(bad_ref_pin)
    env_bad_ref.pop("NVIDIA_TF32_OVERRIDE", None)
    r_ref = subprocess.run(
        ["bash", str(launcher), "--t18"],
        check=False,
        capture_output=True,
        text=True,
        env=env_bad_ref,
    )
    assert r_ref.returncode == 2
    assert "Invalid image_ref" in r_ref.stderr

    for script in (t12_script, T18_OCI_SCRIPT):
        for bad_val in ("1", ""):
            env = dict(os.environ)
            env["NVIDIA_TF32_OVERRIDE"] = bad_val
            r = subprocess.run(
                ["bash", str(script)],
                check=False,
                capture_output=True,
                text=True,
                env=env,
            )
            assert r.returncode != 0
            assert "NVIDIA_TF32_OVERRIDE must be 0" in r.stderr

        for bad_jobs in ("", "0", "-1", "abc"):
            env = dict(os.environ)
            env["NVIDIA_TF32_OVERRIDE"] = "0"
            env["MILCY_BUILD_JOBS"] = bad_jobs
            r = subprocess.run(
                ["bash", str(script)],
                check=False,
                capture_output=True,
                text=True,
                env=env,
            )
            assert r.returncode != 0
            assert "MILCY_BUILD_JOBS must be a positive integer" in r.stderr
