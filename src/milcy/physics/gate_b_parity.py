"""Gate A (CPU FP64) vs Gate B (FP32 / CUDA SM89) L1-L4 parity runner (T-18)."""

from __future__ import annotations

import json
import math
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Frozen T-10 sec 2.2 Gate A vs Gate B parity tolerances
L1_RTOL = 1e-4
L1_ATOL = 1e-6
L2_RTOL = 1e-4
L2_ATOL = 1e-6
L2_QUAT_NORM_TOL = 1e-6
L3_TIME_RTOL = 5e-3
L3_TIME_ATOL_S = 0.01
L3_POS_ATOL_M = 0.05
L4_ENERGY_TOL_FP64 = 1e-4
L4_ENERGY_TOL_FP32 = 1e-3

_SECTIONS = (
    "l1_single_rhs",
    "l2_rk4_step",
    "l3_multistep_glide",
    "l4_energy_and_compaction",
)
_EXPECTED_TOP_KEYS = frozenset(
    {
        "all_passed",
        "backend",
        "device_major",
        "device_minor",
        "tf32_override_off",
        *_SECTIONS,
    }
)


def _reject_json_constant(token: str) -> Any:
    raise ValueError(f"Non-standard JSON constant forbidden: {token}")


def _strict_bool(val: Any, name: str) -> bool:
    if not isinstance(val, bool):
        raise ValueError(f"{name} must be bool, got {type(val).__name__}")
    return val


def _strict_int(val: Any, name: str) -> int:
    if isinstance(val, bool) or not isinstance(val, int):
        raise ValueError(f"{name} must be int, got {type(val).__name__}")
    return val


def _strict_float(val: Any, name: str) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"{name} must be a finite number, got {type(val).__name__}")
    out = float(val)
    if not math.isfinite(out):
        raise ValueError(f"{name} must be finite, got {val}")
    return out


def check_parity_close(
    a: float,
    b: float,
    *,
    rtol: float,
    atol: float,
) -> tuple[bool, float]:
    """Check |a - b| <= atol + rtol * max(|a|, |b|) and return (passed, ratio)."""
    fa = _strict_float(a, "a")
    fb = _strict_float(b, "b")
    frtol = _strict_float(rtol, "rtol")
    fatol = _strict_float(atol, "atol")
    if frtol < 0.0 or fatol < 0.0:
        raise ValueError("rtol and atol must be non-negative")
    diff = abs(fa - fb)
    bound = fatol + frtol * max(abs(fa), abs(fb))
    if bound == 0.0:
        return (diff == 0.0), (0.0 if diff == 0.0 else math.inf)
    return (diff <= bound), (diff / bound)


@dataclass(frozen=True)
class GateBParityReport:
    """Structured result from native milcy_test_physics_gate_b_parity --json."""

    all_passed: bool
    backend: str
    device_major: int
    device_minor: int
    tf32_override_off: bool
    l1_single_rhs: dict[str, Any]
    l2_rk4_step: dict[str, Any]
    l3_multistep_glide: dict[str, Any]
    l4_energy_and_compaction: dict[str, Any]

    @classmethod
    def from_json(cls, payload: str) -> GateBParityReport:
        raw = json.loads(payload, parse_constant=_reject_json_constant)
        if not isinstance(raw, dict):
            raise ValueError("Gate B parity payload must be a JSON object")
        missing = _EXPECTED_TOP_KEYS - set(raw.keys())
        extra = set(raw.keys()) - _EXPECTED_TOP_KEYS
        if missing or extra:
            raise ValueError(
                "Gate B parity schema mismatch "
                f"(missing={sorted(missing)}, extra={sorted(extra)})"
            )
        backend = raw["backend"]
        if backend not in ("cpu_fp32", "cuda_sm89_fp32"):
            raise ValueError(f"Unsupported backend: {backend!r}")
        for section in _SECTIONS:
            sec_obj = raw[section]
            if not isinstance(sec_obj, dict) or not isinstance(
                sec_obj.get("passed"), bool
            ):
                raise ValueError(f"Section {section} must be a dict with bool 'passed'")
            for k, v in sec_obj.items():
                if isinstance(v, float) and not math.isfinite(v):
                    raise ValueError(f"Non-finite value in {section}.{k}")

        all_passed = _strict_bool(raw["all_passed"], "all_passed")
        expected_all = all(raw[s]["passed"] for s in _SECTIONS)
        if all_passed != expected_all:
            raise ValueError(
                f"Inconsistent all_passed={all_passed} vs sections={expected_all}"
            )

        return cls(
            all_passed=all_passed,
            backend=backend,
            device_major=_strict_int(raw["device_major"], "device_major"),
            device_minor=_strict_int(raw["device_minor"], "device_minor"),
            tf32_override_off=_strict_bool(
                raw["tf32_override_off"], "tf32_override_off"
            ),
            l1_single_rhs=dict(raw["l1_single_rhs"]),
            l2_rk4_step=dict(raw["l2_rk4_step"]),
            l3_multistep_glide=dict(raw["l3_multistep_glide"]),
            l4_energy_and_compaction=dict(raw["l4_energy_and_compaction"]),
        )


def run_native_gate_b_parity(
    binary_path: Path,
    *,
    use_cuda: bool = False,
    timeout_s: float = 120.0,
) -> GateBParityReport:
    """Invoke milcy_test_physics_gate_b_parity --json [--cuda] and parse strictly."""
    ft = _strict_float(timeout_s, "timeout_s")
    if ft <= 0.0:
        raise ValueError(f"timeout_s must be positive, got {timeout_s}")
    exe = Path(binary_path)
    if not exe.is_file():
        raise FileNotFoundError(f"Gate B parity executable not found: {exe}")
    cmd = [str(exe), "--json"]
    if use_cuda:
        cmd.append("--cuda")
    proc = subprocess.run(
        cmd,
        check=False,
        capture_output=True,
        text=True,
        timeout=ft,
    )
    if proc.returncode not in (0, 1):
        raise RuntimeError(
            f"Gate B parity binary failed (rc={proc.returncode}): {proc.stderr.strip()}"
        )
    stdout = proc.stdout.strip()
    if not stdout:
        raise RuntimeError("Gate B parity binary produced empty stdout")
    report = GateBParityReport.from_json(stdout)
    if proc.returncode == 0 and not report.all_passed:
        raise RuntimeError(
            "Inconsistent Gate B parity result: rc=0 with all_passed=False"
        )
    if proc.returncode == 1 and report.all_passed:
        raise RuntimeError(
            "Inconsistent Gate B parity result: rc=1 with all_passed=True"
        )
    if use_cuda:
        if report.backend != "cuda_sm89_fp32":
            raise RuntimeError(
                "Expected cuda_sm89_fp32 backend when use_cuda=True, "
                f"got {report.backend!r}"
            )
        if not report.tf32_override_off:
            raise RuntimeError("TF32=off contract violated in CUDA Gate B report")
        if report.device_major != 8 or report.device_minor != 9:
            raise RuntimeError(
                "Expected SM89 (8.9) device when use_cuda=True, "
                f"got {report.device_major}.{report.device_minor}"
            )
    return report
