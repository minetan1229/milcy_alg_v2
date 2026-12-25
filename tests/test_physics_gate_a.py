"""Gate A (CPU FP64) 6DOF + Symmetric VLM physics & mass-property tests (T-17).

Covers REQ-PHY-001..003 and T-10 section 2.1/2.2:
- Native C++20 single-<typename Real> Gate A 5 mandatory physical checks
  + float32 L2 single-step parity (with q_bi) + negative/stall/sideslip checks.
- ctest execution for native targets.
- Calibration-6 PaperPlaneAST -> MassAeroProperties derivation, SPD/triangle
  inertia checks, MAC static margin, and measured mass/CG override validation.
- Stage 2 extensible ScenarioConfig & MaterialMetadata strict JSON round-trip.
"""

from __future__ import annotations

import dataclasses
import json
import math
import subprocess
from pathlib import Path

import pytest

from milcy.geometry.calibration6 import CALIBRATION_6_NAMES, build_calibration_6
from milcy.physics.gate_a_runner import (
    MaterialMetadata,
    ScenarioConfig,
    run_native_gate_a,
)
from milcy.physics.mass_properties import (
    derive_mass_aero_properties,
    verify_inertia_tensor_physical,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
NATIVE_DIR = REPO_ROOT / "native"


def test_native_gate_a_five_physical_checks_and_float32_parity(tmp_path: Path) -> None:
    build_dir = tmp_path / "native_build"
    report = run_native_gate_a(NATIVE_DIR, build_dir)

    assert report.all_passed is True

    c1 = report.check1_zero_air
    assert c1["passed"] is True
    assert c1["max_rel_energy_err"] <= 1e-6
    assert c1["max_parabola_err_m"] <= 1e-10
    assert c1["munk_power_err"] <= 1e-15

    c2 = report.check2_work_energy
    assert c2["passed"] is True
    assert c2["max_drag_power"] <= 0.0
    assert c2["max_damp_power"] <= 0.0
    assert c2["work_balance_rel_err"] <= 1e-5
    assert 0.0 <= c2["eps_lift_rel_diff"] < 0.15

    c3 = report.check3_symmetry
    assert c3["passed"] is True
    assert c3["max_fy_n"] <= 1e-12
    assert c3["max_mx_nm"] <= 1e-10
    assert c3["max_mz_nm"] <= 1e-10

    c4 = report.check4_steady_trim
    assert c4["passed"] is True
    assert c4["gamma_trim_deg"] < 0.0
    assert c4["dcm_dalpha"] < -0.05
    assert c4["max_trim_residual"] <= 1e-5

    c5 = report.check5_rk4_convergence
    assert c5["passed"] is True
    assert c5["observed_order"] >= 3.5

    f32 = report.float32_l2_parity
    assert f32["passed"] is True
    assert f32["max_l2_rel_err"] <= 1e-4
    assert f32["max_quat_norm_err"] <= 1e-6

    c7 = report.negative_and_regimes
    assert c7["passed"] is True
    assert c7["sideslip_antisym_err"] <= 1e-12

    subprocess.run(
        ["cmake", "--build", str(build_dir), "-j4"],
        check=True,
        capture_output=True,
        text=True,
        timeout=120,
    )
    ctest = subprocess.run(
        ["ctest", "--test-dir", str(build_dir), "--output-on-failure"],
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert "100% tests passed" in ctest.stdout


def test_calibration6_mass_and_aero_properties() -> None:
    catalog = build_calibration_6()
    assert tuple(catalog.keys()) == CALIBRATION_6_NAMES

    for name, ast in catalog.items():
        props = derive_mass_aero_properties(ast)
        assert props.plane_name == name
        assert props.design_id == ast.design_id
        assert props.mass_kg == pytest.approx(4.9896e-3, rel=1e-6)
        assert props.cg_b_m == (0.0, 0.0, 0.0)
        assert 0.01 < props.x_cg_from_nose_m < 0.25
        assert 0.05 < props.x_np_from_nose_m < 0.25
        assert math.isfinite(props.static_margin_mac)
        assert props.s_ref_m2 > 0.01
        assert props.c_ref_m > 0.05
        assert props.b_ref_m > 0.10
        assert verify_inertia_tensor_physical(
            props.i_xx, props.i_yy, props.i_zz, props.i_xz
        )
        assert props.is_measured_override is False


def test_measured_mass_and_cg_override_and_fail_closed() -> None:
    dart = build_calibration_6()["basic_dart"]
    overridden = derive_mass_aero_properties(
        dart,
        measured_mass_kg=5.12e-3,
        measured_cg_from_nose_m=0.095,
    )
    assert overridden.is_measured_override is True
    assert overridden.mass_kg == pytest.approx(5.12e-3)
    assert overridden.x_cg_from_nose_m == pytest.approx(0.095)

    for bad_mass in (-1.0, 0.0, 0.1, float("nan"), float("inf"), True):
        with pytest.raises(ValueError, match="measured_mass_kg"):
            derive_mass_aero_properties(dart, measured_mass_kg=bad_mass)  # type: ignore[arg-type]

    for bad_cg in (-0.01, 0.0, 0.500, float("nan"), float("inf"), False):
        with pytest.raises(ValueError, match="measured_cg_from_nose_m"):
            derive_mass_aero_properties(dart, measured_cg_from_nose_m=bad_cg)  # type: ignore[arg-type]

    invalid_ast = dataclasses.replace(dart, name="")
    with pytest.raises(ValueError, match="Invalid PaperPlaneAST"):
        derive_mass_aero_properties(invalid_ast)


def test_verify_inertia_tensor_rejects_non_physical() -> None:
    assert verify_inertia_tensor_physical(1.0e-5, 1.0e-5, 5.0e-5, 0.0) is False
    assert verify_inertia_tensor_physical(1.0e-5, 2.0e-5, 2.0e-5, 2.0e-5) is False
    assert verify_inertia_tensor_physical(0.0, 2.0e-5, 2.0e-5, 0.0) is False
    assert verify_inertia_tensor_physical(-1.0e-5, 2.0e-5, 2.0e-5, 0.0) is False
    assert verify_inertia_tensor_physical(float("nan"), 2e-5, 2e-5, 0.0) is False
    assert verify_inertia_tensor_physical(True, 2e-5, 2e-5, 0.0) is False  # type: ignore[arg-type]
    assert verify_inertia_tensor_physical(1e-5, 2e-5, 2.5e-5, 0.0, tol=1.5) is False


def test_stage2_scenario_config_json_roundtrip_and_strict_validation() -> None:
    cfg = ScenarioConfig(
        scenario_id="indoor_still_air_v1",
        dt_s=0.002,
        t_max_s=8.0,
        rho_kgm3=1.225,
        wind_ned_mps=(0.0, 0.0, 0.0),
        launch_speed_mps=5.2,
        launch_pitch_deg=-4.0,
        launch_height_m=1.50,
        material=MaterialMetadata(
            youngs_modulus_md_gpa=4.8,
            youngs_modulus_cd_gpa=2.1,
            bending_stiffness_slot_enabled=False,
        ),
    )
    assert ScenarioConfig(scenario_id="default_check").launch_height_m == pytest.approx(
        1.50
    )
    raw = cfg.to_json()
    restored = ScenarioConfig.from_json(raw)
    assert restored == cfg

    # Direct validation failures
    with pytest.raises(ValueError, match="dt_s"):
        ScenarioConfig(scenario_id="bad_dt", dt_s=0.05).validate()
    with pytest.raises(ValueError, match="rho_kgm3"):
        ScenarioConfig(scenario_id="bad_rho", rho_kgm3=-0.1).validate()
    with pytest.raises(ValueError, match="launch_pitch_deg"):
        ScenarioConfig(
            scenario_id="bad_pitch", launch_pitch_deg=float("nan")
        ).validate()
    with pytest.raises(ValueError, match="t_max_s"):
        ScenarioConfig(scenario_id="bad_tmax", dt_s=0.005, t_max_s=0.002).validate()

    # JSON tampering: unknown keys, bool-as-float, NaN constant, bad material
    base = json.loads(raw)

    tampered_extra = dict(base, unexpected_key=123)
    with pytest.raises(ValueError, match="Unknown ScenarioConfig keys"):
        ScenarioConfig.from_json(json.dumps(tampered_extra))

    tampered_mat_extra = dict(base)
    tampered_mat_extra["material"] = dict(base["material"], extra_mat=1)
    with pytest.raises(ValueError, match="Unknown MaterialMetadata keys"):
        ScenarioConfig.from_json(json.dumps(tampered_mat_extra))

    tampered_bool = dict(base, rho_kgm3=False)
    with pytest.raises(ValueError, match="rho_kgm3"):
        ScenarioConfig.from_json(json.dumps(tampered_bool))

    tampered_mat_bool = dict(base)
    tampered_mat_bool["material"] = dict(base["material"], paper_gsm=True)
    with pytest.raises(ValueError, match="paper_gsm"):
        ScenarioConfig.from_json(json.dumps(tampered_mat_bool))

    with pytest.raises(ValueError, match="Non-standard JSON constant"):
        ScenarioConfig.from_json(raw.replace("1.225", "NaN"))
