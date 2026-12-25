"""L2 physics package: AST-to-6DOF mass/aero mapping & Gate A/B native runners."""

from milcy.physics.gate_a_runner import (
    GateAPhysicsReport,
    MaterialMetadata,
    ScenarioConfig,
    run_native_gate_a,
)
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
from milcy.physics.mass_properties import (
    MassAeroProperties,
    derive_mass_aero_properties,
    verify_inertia_tensor_physical,
)

__all__ = [
    "GateAPhysicsReport",
    "GateBParityReport",
    "L1_ATOL",
    "L1_RTOL",
    "L2_ATOL",
    "L2_QUAT_NORM_TOL",
    "L2_RTOL",
    "L3_POS_ATOL_M",
    "L3_TIME_ATOL_S",
    "L3_TIME_RTOL",
    "L4_ENERGY_TOL_FP32",
    "L4_ENERGY_TOL_FP64",
    "MassAeroProperties",
    "MaterialMetadata",
    "ScenarioConfig",
    "check_parity_close",
    "derive_mass_aero_properties",
    "run_native_gate_a",
    "run_native_gate_b_parity",
    "verify_inertia_tensor_physical",
]
