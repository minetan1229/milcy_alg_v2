"""Stage 2 scenario/material DTOs & native Gate A physics runner (REQ-PHY-003)."""

from __future__ import annotations

import json
import math
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from milcy.geometry.ast import (
    PAPER_GRAIN_DIRECTION,
    PAPER_GSM,
    PAPER_THICKNESS_MM,
)

_MATERIAL_KEYS = frozenset(
    {
        "schema_version",
        "paper_gsm",
        "thickness_mm",
        "grain_direction",
        "youngs_modulus_md_gpa",
        "youngs_modulus_cd_gpa",
        "bending_stiffness_slot_enabled",
    }
)
_SCENARIO_KEYS = frozenset(
    {
        "scenario_id",
        "dt_s",
        "t_max_s",
        "rho_kgm3",
        "nu_m2ps",
        "g_mps2",
        "wind_ned_mps",
        "launch_speed_mps",
        "launch_pitch_deg",
        "launch_height_m",
        "schema_version",
        "material",
    }
)


def _strict_float(val: Any, name: str) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"{name} must be a finite number, got {type(val).__name__}")
    out = float(val)
    if not math.isfinite(out):
        raise ValueError(f"{name} must be finite, got {val}")
    return out


def _strict_str(val: Any, name: str) -> str:
    if not isinstance(val, str) or not val.strip():
        raise ValueError(f"{name} must be a non-empty string")
    return val


def _reject_json_constant(token: str) -> Any:
    raise ValueError(f"Non-standard JSON constant forbidden: {token}")


@dataclass(frozen=True)
class MaterialMetadata:
    """Versioned paper/stiffness slot for Stage 2 FSI extensibility (REQ-PHY-003)."""

    schema_version: str = "1.0"
    paper_gsm: float = PAPER_GSM
    thickness_mm: float = PAPER_THICKNESS_MM
    grain_direction: str = PAPER_GRAIN_DIRECTION
    youngs_modulus_md_gpa: float = 4.5
    youngs_modulus_cd_gpa: float = 2.0
    bending_stiffness_slot_enabled: bool = False

    def validate(self) -> None:
        if not isinstance(self.schema_version, str) or self.schema_version != "1.0":
            raise ValueError(
                f"Unsupported MaterialMetadata schema_version: {self.schema_version}"
            )
        _strict_str(self.grain_direction, "MaterialMetadata.grain_direction")
        if not isinstance(self.bending_stiffness_slot_enabled, bool):
            raise ValueError(
                "MaterialMetadata.bending_stiffness_slot_enabled must be bool"
            )
        for name, val in (
            ("paper_gsm", self.paper_gsm),
            ("thickness_mm", self.thickness_mm),
            ("youngs_modulus_md_gpa", self.youngs_modulus_md_gpa),
            ("youngs_modulus_cd_gpa", self.youngs_modulus_cd_gpa),
        ):
            num = _strict_float(val, f"MaterialMetadata.{name}")
            if num <= 0.0:
                raise ValueError(
                    f"MaterialMetadata.{name} must be finite positive, got {val}"
                )


@dataclass(frozen=True)
class ScenarioConfig:
    """External JSON-serializable flight scenario configuration (REQ-PHY-003)."""

    scenario_id: str
    dt_s: float = 0.002
    t_max_s: float = 10.0
    rho_kgm3: float = 1.225
    nu_m2ps: float = 1.5e-5
    g_mps2: float = 9.80665
    wind_ned_mps: tuple[float, float, float] = (0.0, 0.0, 0.0)
    launch_speed_mps: float = 5.0
    launch_pitch_deg: float = -5.0
    launch_height_m: float = 1.50
    schema_version: str = "1.0"
    material: MaterialMetadata = field(default_factory=MaterialMetadata)

    def validate(self) -> None:
        if not isinstance(self.schema_version, str) or self.schema_version != "1.0":
            raise ValueError(
                f"Unsupported ScenarioConfig schema_version: {self.schema_version}"
            )
        _strict_str(self.scenario_id, "scenario_id")
        dt_s = _strict_float(self.dt_s, "dt_s")
        if not (0.0005 <= dt_s <= 0.01):
            raise ValueError(f"dt_s out of safe RK4 bounds [0.0005, 0.01]: {dt_s}")
        t_max_s = _strict_float(self.t_max_s, "t_max_s")
        if t_max_s <= 0.0 or dt_s > t_max_s:
            raise ValueError(f"t_max_s must be positive and >= dt_s: {t_max_s}")
        rho = _strict_float(self.rho_kgm3, "rho_kgm3")
        if rho < 0.0:
            raise ValueError(f"rho_kgm3 must be non-negative: {rho}")
        nu = _strict_float(self.nu_m2ps, "nu_m2ps")
        if nu <= 0.0:
            raise ValueError(f"nu_m2ps must be positive: {nu}")
        g_val = _strict_float(self.g_mps2, "g_mps2")
        if g_val < 0.0:
            raise ValueError(f"g_mps2 must be non-negative: {g_val}")
        if not isinstance(self.wind_ned_mps, tuple) or len(self.wind_ned_mps) != 3:
            raise ValueError("wind_ned_mps must be a 3-tuple of finite floats")
        for idx, w in enumerate(self.wind_ned_mps):
            _strict_float(w, f"wind_ned_mps[{idx}]")
        v0 = _strict_float(self.launch_speed_mps, "launch_speed_mps")
        if v0 < 0.0:
            raise ValueError(f"launch_speed_mps must be non-negative: {v0}")
        pitch = _strict_float(self.launch_pitch_deg, "launch_pitch_deg")
        if not (-90.0 <= pitch <= 90.0):
            raise ValueError(f"launch_pitch_deg out of [-90, 90]: {pitch}")
        height = _strict_float(self.launch_height_m, "launch_height_m")
        if height <= 0.0:
            raise ValueError(f"launch_height_m must be positive: {height}")
        if not isinstance(self.material, MaterialMetadata):
            raise ValueError("material must be a MaterialMetadata instance")
        self.material.validate()

    def to_json(self) -> str:
        self.validate()
        data = asdict(self)
        data["wind_ned_mps"] = list(self.wind_ned_mps)
        return json.dumps(data, sort_keys=True, indent=2, allow_nan=False)

    @classmethod
    def from_json(cls, raw: str) -> ScenarioConfig:
        try:
            data = json.loads(raw, parse_constant=_reject_json_constant)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid ScenarioConfig JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("ScenarioConfig JSON must be an object")
        unknown_top = set(data.keys()) - _SCENARIO_KEYS
        if unknown_top:
            raise ValueError(
                f"Unknown ScenarioConfig keys forbidden: {sorted(unknown_top)}"
            )
        missing_top = _SCENARIO_KEYS - set(data.keys())
        if missing_top:
            raise ValueError(
                f"Missing required ScenarioConfig keys: {sorted(missing_top)}"
            )
        mat_raw = data["material"]
        if not isinstance(mat_raw, dict):
            raise ValueError("ScenarioConfig.material must be an object")
        unknown_mat = set(mat_raw.keys()) - _MATERIAL_KEYS
        if unknown_mat:
            raise ValueError(
                f"Unknown MaterialMetadata keys forbidden: {sorted(unknown_mat)}"
            )
        missing_mat = _MATERIAL_KEYS - set(mat_raw.keys())
        if missing_mat:
            raise ValueError(
                f"Missing required MaterialMetadata keys: {sorted(missing_mat)}"
            )
        if not isinstance(mat_raw["bending_stiffness_slot_enabled"], bool):
            raise ValueError("bending_stiffness_slot_enabled must be bool")
        material = MaterialMetadata(
            schema_version=_strict_str(
                mat_raw["schema_version"], "material.schema_version"
            ),
            paper_gsm=_strict_float(mat_raw["paper_gsm"], "material.paper_gsm"),
            thickness_mm=_strict_float(
                mat_raw["thickness_mm"], "material.thickness_mm"
            ),
            grain_direction=_strict_str(
                mat_raw["grain_direction"], "material.grain_direction"
            ),
            youngs_modulus_md_gpa=_strict_float(
                mat_raw["youngs_modulus_md_gpa"], "material.youngs_modulus_md_gpa"
            ),
            youngs_modulus_cd_gpa=_strict_float(
                mat_raw["youngs_modulus_cd_gpa"], "material.youngs_modulus_cd_gpa"
            ),
            bending_stiffness_slot_enabled=mat_raw["bending_stiffness_slot_enabled"],
        )
        wind_raw = data["wind_ned_mps"]
        if not isinstance(wind_raw, list) or len(wind_raw) != 3:
            raise ValueError("wind_ned_mps must be a 3-element list")
        cfg = cls(
            scenario_id=_strict_str(data["scenario_id"], "scenario_id"),
            dt_s=_strict_float(data["dt_s"], "dt_s"),
            t_max_s=_strict_float(data["t_max_s"], "t_max_s"),
            rho_kgm3=_strict_float(data["rho_kgm3"], "rho_kgm3"),
            nu_m2ps=_strict_float(data["nu_m2ps"], "nu_m2ps"),
            g_mps2=_strict_float(data["g_mps2"], "g_mps2"),
            wind_ned_mps=(
                _strict_float(wind_raw[0], "wind_ned_mps[0]"),
                _strict_float(wind_raw[1], "wind_ned_mps[1]"),
                _strict_float(wind_raw[2], "wind_ned_mps[2]"),
            ),
            launch_speed_mps=_strict_float(
                data["launch_speed_mps"], "launch_speed_mps"
            ),
            launch_pitch_deg=_strict_float(
                data["launch_pitch_deg"], "launch_pitch_deg"
            ),
            launch_height_m=_strict_float(data["launch_height_m"], "launch_height_m"),
            schema_version=_strict_str(data["schema_version"], "schema_version"),
            material=material,
        )
        cfg.validate()
        return cfg


@dataclass(frozen=True)
class GateAPhysicsReport:
    """Result of native C++20 FP64 Gate A 5 physical checks + float32 parity."""

    all_passed: bool
    check1_zero_air: dict[str, Any]
    check2_work_energy: dict[str, Any]
    check3_symmetry: dict[str, Any]
    check4_steady_trim: dict[str, Any]
    check5_rk4_convergence: dict[str, Any]
    float32_l2_parity: dict[str, Any]
    negative_and_regimes: dict[str, Any]


def run_native_gate_a(
    native_src_dir: Path,
    build_dir: Path,
) -> GateAPhysicsReport:
    """Configure, build, and execute C++20 ``milcy_test_physics_gate_a --json``."""
    if not (native_src_dir / "CMakeLists.txt").is_file():
        raise ValueError(f"CMakeLists.txt not found in {native_src_dir}")
    build_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "cmake",
            "-S",
            str(native_src_dir),
            "-B",
            str(build_dir),
            "-DCMAKE_BUILD_TYPE=Release",
            "-DMILCY_BUILD_TESTS=ON",
            "-DMILCY_ENABLE_CUDA=OFF",
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=120,
    )
    subprocess.run(
        [
            "cmake",
            "--build",
            str(build_dir),
            "--target",
            "milcy_test_physics_gate_a",
            "-j4",
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=120,
    )
    exe = build_dir / "milcy_test_physics_gate_a"
    if not exe.is_file():
        raise RuntimeError(f"Compiled test binary missing: {exe}")
    proc = subprocess.run(
        [str(exe), "--json"],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    payload = json.loads(proc.stdout.strip(), parse_constant=_reject_json_constant)
    if not isinstance(payload, dict) or not isinstance(payload.get("all_passed"), bool):
        raise ValueError("Malformed Gate A JSON payload from native runner")
    return GateAPhysicsReport(
        all_passed=payload["all_passed"] is True,
        check1_zero_air=dict(payload["check1_zero_air"]),
        check2_work_energy=dict(payload["check2_work_energy"]),
        check3_symmetry=dict(payload["check3_symmetry"]),
        check4_steady_trim=dict(payload["check4_steady_trim"]),
        check5_rk4_convergence=dict(payload["check5_rk4_convergence"]),
        float32_l2_parity=dict(payload["float32_l2_parity"]),
        negative_and_regimes=dict(payload["negative_and_regimes"]),
    )
