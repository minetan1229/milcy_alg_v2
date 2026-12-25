"""PaperPlaneAST -> 6DOF mass, inertia, and MAC aerodynamics mapper (REQ-PHY-001).

Derives deterministic rigid-body inertia, reference wing geometry (S_ref, MAC,
span), neutral point, and MAC-based static margin from a validated
``PaperPlaneAST``, with optional measured mass/CG override per T-10 sec 2.1.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from milcy.geometry.ast import (
    ISO_A4_CENTER_X_MM,
    ISO_A4_HEIGHT_MM,
    PAPER_NOMINAL_MASS_KG,
    PaperPlaneAST,
)
from milcy.geometry.validator import validate_ast


@dataclass(frozen=True)
class MassAeroProperties:
    """Rigid-body mass/inertia and MAC aerodynamic reference properties."""

    design_id: str
    plane_name: str
    mass_kg: float
    x_cg_from_nose_m: float
    x_np_from_nose_m: float
    cg_b_m: tuple[float, float, float]  # Always (0, 0, 0) in CG-centered FRD
    i_xx: float
    i_yy: float
    i_zz: float
    i_xz: float
    s_ref_m2: float
    c_ref_m: float  # Mean Aerodynamic Chord (MAC)
    b_ref_m: float
    static_margin_mac: float  # (x_np_from_nose - x_cg_from_nose) / c_ref_m
    is_measured_override: bool = False


def verify_inertia_tensor_physical(
    i_xx: float,
    i_yy: float,
    i_zz: float,
    i_xz: float,
    tol: float = 1e-9,
) -> bool:
    """Verify positive-definiteness and principal-moment triangle inequalities."""
    vals = (i_xx, i_yy, i_zz, i_xz, tol)
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in vals):
        return False
    if not all(math.isfinite(v) for v in vals):
        return False
    if not (0.0 <= tol < 1.0):
        return False
    if i_xx <= 0.0 or i_yy <= 0.0 or i_zz <= 0.0:
        return False
    det_xz = i_xx * i_zz - i_xz * i_xz
    if det_xz <= 0.0:
        return False
    trace_xz = i_xx + i_zz
    disc = math.sqrt(max(0.0, trace_xz * trace_xz - 4.0 * det_xz))
    i1 = 0.5 * (trace_xz - disc)
    i3 = 0.5 * (trace_xz + disc)
    i2 = i_yy
    scale = 1.0 - tol
    return (
        (i1 + i2 >= i3 * scale) and (i1 + i3 >= i2 * scale) and (i2 + i3 >= i1 * scale)
    )


def derive_mass_aero_properties(
    ast: PaperPlaneAST,
    *,
    measured_mass_kg: float | None = None,
    measured_cg_from_nose_m: float | None = None,
) -> MassAeroProperties:
    """Derive 6DOF mass, inertia, and MAC aerodynamic properties from an AST.

    Raises ``ValueError`` (fail-closed) if the AST fails validation or if
    measured overrides violate physical bounds.
    """
    validation = validate_ast(ast)
    if not validation.valid:
        raise ValueError(f"Invalid PaperPlaneAST: {'; '.join(validation.errors)}")

    # Mass (nominal A4 80 gsm = 4.9896e-3 kg unless measured override given)
    if measured_mass_kg is not None:
        if (
            isinstance(measured_mass_kg, bool)
            or not isinstance(measured_mass_kg, (int, float))
            or not math.isfinite(measured_mass_kg)
            or not (0.001 <= measured_mass_kg <= 0.05)
        ):
            raise ValueError(
                f"measured_mass_kg out of [0.001, 0.05] kg: {measured_mass_kg}"
            )
        mass_kg = float(measured_mass_kg)
    else:
        mass_kg = PAPER_NOMINAL_MASS_KG

    # Extract planform cues from fold geometry (meters; y=0 at nose, y=0.297 at tail)
    length_m = ISO_A4_HEIGHT_MM * 1e-3  # 0.297 m
    half_sheet_m = ISO_A4_CENTER_X_MM * 1e-3  # 0.105 m

    non_center_offsets_m: list[float] = []
    nose_fold_count = 0
    for step in ast.steps:
        dx0 = abs(step.p0_mm[0] - ISO_A4_CENTER_X_MM) * 1e-3
        dx1 = abs(step.p1_mm[0] - ISO_A4_CENTER_X_MM) * 1e-3
        max_dx = max(dx0, dx1)
        if max_dx > 1e-3:
            non_center_offsets_m.append(max_dx)
        if min(step.p0_mm[1], step.p1_mm[1]) < 60.0 and step.op in (
            "valley",
            "mountain",
        ):
            nose_fold_count += 1

    avg_offset_m = (
        sum(non_center_offsets_m) / len(non_center_offsets_m)
        if non_center_offsets_m
        else 0.065
    )
    b_half_m = max(
        0.055, min(0.095, half_sheet_m - 0.35 * (half_sheet_m - avg_offset_m))
    )
    b_ref_m = 2.0 * b_half_m

    c_root_m = min(
        length_m, max(0.14, length_m * (0.78 - 0.03 * min(nose_fold_count, 5)))
    )
    c_tip_m = max(0.04, c_root_m * 0.45)
    c_ref_m = (2.0 / 3.0) * (
        c_root_m + c_tip_m - (c_root_m * c_tip_m) / (c_root_m + c_tip_m)
    )
    s_ref_m2 = 0.5 * (c_root_m + c_tip_m) * b_ref_m

    nominal_cg_m = length_m * max(
        0.24, min(0.42, 0.38 - 0.02 * min(nose_fold_count, 6))
    )
    if measured_cg_from_nose_m is not None:
        if (
            isinstance(measured_cg_from_nose_m, bool)
            or not isinstance(measured_cg_from_nose_m, (int, float))
            or not math.isfinite(measured_cg_from_nose_m)
            or not (0.01 <= measured_cg_from_nose_m <= length_m - 0.01)
        ):
            raise ValueError(
                f"measured_cg_from_nose_m out of range [0.01, {length_m - 0.01:.3f}]: "
                f"{measured_cg_from_nose_m}"
            )
        x_cg_from_nose_m = float(measured_cg_from_nose_m)
    else:
        x_cg_from_nose_m = nominal_cg_m

    x_le_mac_m = (length_m - c_root_m) * 0.5 + 0.25 * (c_root_m - c_tip_m)
    x_np_from_nose_m = x_le_mac_m + 0.25 * c_ref_m
    static_margin_mac = (x_np_from_nose_m - x_cg_from_nose_m) / c_ref_m

    h_keel_m = 0.018
    i_xx = mass_kg * ((b_ref_m**2) / 16.0 + (h_keel_m**2) / 12.0)
    i_yy = mass_kg * ((length_m**2) / 16.0 + (h_keel_m**2) / 12.0)
    i_zz = mass_kg * ((b_ref_m**2 + length_m**2) / 16.0)
    i_xz = mass_kg * (0.04 * length_m * h_keel_m)

    if not verify_inertia_tensor_physical(i_xx, i_yy, i_zz, i_xz):
        raise ValueError("Derived inertia tensor failed physical SPD/triangle check")

    return MassAeroProperties(
        design_id=ast.design_id,
        plane_name=ast.name,
        mass_kg=mass_kg,
        x_cg_from_nose_m=x_cg_from_nose_m,
        x_np_from_nose_m=x_np_from_nose_m,
        cg_b_m=(0.0, 0.0, 0.0),
        i_xx=i_xx,
        i_yy=i_yy,
        i_zz=i_zz,
        i_xz=i_xz,
        s_ref_m2=s_ref_m2,
        c_ref_m=c_ref_m,
        b_ref_m=b_ref_m,
        static_margin_mac=static_margin_mac,
        is_measured_override=(
            measured_mass_kg is not None or measured_cg_from_nose_m is not None
        ),
    )
