"""Automatic topology & manufacturability validator + lexicographic tie-breaker.

Implements REQ-DOM-002, REQ-DOM-003, REQ-DOM-004 (T-10 section 1.3):
- Flat-fold intermediate steps (is_flat_fold=True): Kawasaki's theorem
  (sum odd sector angles == 180 deg) & Maekawa's theorem (|M - V| == 2).
- 3D non-flat completed geometry (is_flat_fold=False): developability
  (sum sector angles == 360 deg), zero 3D self-intersection, zero layer
  penetration, zero non-developable edge/area strain.
- Manufacturability caps: min fold width >= 5.0 mm, main layers <= 8,
  nose 15 mm lock exception <= 12, steps in [1, 20].
- Non-transitive lexicographic tie-breaker (<= 0.05 s single bucket from best).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from milcy.geometry.ast import (
    AST_SCHEMA_VERSION,
    FORBIDDEN_AST_TOKENS,
    ISO_A4_HEIGHT_MM,
    ISO_A4_WIDTH_MM,
    VALID_FOLD_OPS,
    PaperPlaneAST,
    compile_crease_pattern,
    is_centered_horizontal,
    is_centerline,
)

MIN_FOLD_WIDTH_MM = 5.0
MAX_LAYERS_MAIN = 8
MAX_LAYERS_NOSE_15MM = 12
MAX_FOLD_STEPS = 20
MIN_FOLD_SEGMENT_LENGTH_MM = 1.0
ANGLE_TOL_DEG = 1e-3
STRAIN_TOL = 1e-4


@dataclass(frozen=True)
class ValidationResult:
    valid: bool
    errors: tuple[str, ...]


def _is_strict_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _is_finite_real(v: Any) -> bool:
    return (
        isinstance(v, (int, float))
        and not isinstance(v, bool)
        and math.isfinite(float(v))
    )


def _normalize_key(k: str) -> str:
    return k.strip().lower().replace("-", "_")


def _scan_extra_fields(obj: Any, errors: list[str], prefix: str = "") -> None:
    """Fail-closed scan of extra_fields: reject forbidden and unknown keys."""
    if isinstance(obj, dict):
        for raw_k in sorted(obj.keys(), key=str):
            k_str = str(raw_k)
            norm = _normalize_key(k_str)
            full_key = f"{prefix}.{k_str}" if prefix else k_str
            if any(tok in norm for tok in FORBIDDEN_AST_TOKENS):
                errors.append(f"FORBIDDEN_AST_FIELD: {full_key!r}")
            else:
                errors.append(f"UNKNOWN_AST_FIELD: {full_key!r}")
            _scan_extra_fields(obj[raw_k], errors, prefix=full_key)
    elif isinstance(obj, (list, tuple)):
        for idx, item in enumerate(obj):
            _scan_extra_fields(item, errors, prefix=f"{prefix}[{idx}]")


def validate_ast(ast: PaperPlaneAST) -> ValidationResult:
    """Validate PaperPlaneAST fail-closed against topology & manufacturability."""
    errors: list[str] = []

    if ast.ast_schema_version != AST_SCHEMA_VERSION:
        errors.append(
            f"UNSUPPORTED_AST_SCHEMA: expected {AST_SCHEMA_VERSION!r}, "
            f"got {ast.ast_schema_version!r}"
        )
    if ast.split not in {"calibration", "held_out_readonly", "generated"}:
        errors.append(f"INVALID_SPLIT: {ast.split!r}")
    if not isinstance(ast.name, str) or not ast.name.strip():
        errors.append("EMPTY_DESIGN_NAME")

    # REQ-DOM-004: fail-closed rejection of forbidden & unknown extra_fields
    if ast.extra_fields:
        _scan_extra_fields(ast.extra_fields, errors)

    # Quantitative scalar finiteness & bounds
    scalars = {
        "dihedral_deg": ast.dihedral_deg,
        "wing_span_mm": ast.wing_span_mm,
        "fuselage_length_mm": ast.fuselage_length_mm,
        "min_fold_width_mm": ast.min_fold_width_mm,
        "cg_from_nose_mm": ast.cg_from_nose_mm,
    }
    for sname, sval in scalars.items():
        if not _is_finite_real(sval):
            errors.append(f"NON_FINITE_SCALAR: {sname}")

    if _is_finite_real(ast.wing_span_mm) and not (
        10.0 <= ast.wing_span_mm <= ISO_A4_WIDTH_MM
    ):
        errors.append(f"WING_SPAN_OUT_OF_RANGE: {ast.wing_span_mm}")
    if _is_finite_real(ast.fuselage_length_mm) and not (
        20.0 <= ast.fuselage_length_mm <= ISO_A4_HEIGHT_MM
    ):
        errors.append(f"FUSELAGE_LENGTH_OUT_OF_RANGE: {ast.fuselage_length_mm}")
    if _is_finite_real(ast.dihedral_deg) and not (-60.0 <= ast.dihedral_deg <= 60.0):
        errors.append(f"DIHEDRAL_OUT_OF_RANGE: {ast.dihedral_deg}")
    if (
        _is_finite_real(ast.cg_from_nose_mm)
        and _is_finite_real(ast.fuselage_length_mm)
        and not (0.0 < ast.cg_from_nose_mm < ast.fuselage_length_mm)
    ):
        errors.append(f"CG_OUT_OF_FUSELAGE: {ast.cg_from_nose_mm}")

    # REQ-DOM-003: manufacturability quantitative limits (strict int checks)
    if _is_finite_real(ast.min_fold_width_mm) and (
        ast.min_fold_width_mm < MIN_FOLD_WIDTH_MM
    ):
        errors.append(
            f"MIN_FOLD_WIDTH_LT_5MM: {ast.min_fold_width_mm:.3f} < {MIN_FOLD_WIDTH_MM}"
        )
    if not _is_strict_int(ast.max_layers_main) or not (
        1 <= ast.max_layers_main <= MAX_LAYERS_MAIN
    ):
        errors.append(
            f"MAX_LAYERS_MAIN_EXCEEDED: {ast.max_layers_main} (limit {MAX_LAYERS_MAIN})"
        )
    if not _is_strict_int(ast.max_layers_nose_15mm) or not (
        1 <= ast.max_layers_nose_15mm <= MAX_LAYERS_NOSE_15MM
    ):
        errors.append(
            f"MAX_LAYERS_NOSE_EXCEEDED: {ast.max_layers_nose_15mm} "
            f"(limit {MAX_LAYERS_NOSE_15MM})"
        )
    if (
        _is_strict_int(ast.max_layers_main)
        and _is_strict_int(ast.max_layers_nose_15mm)
        and ast.max_layers_nose_15mm < ast.max_layers_main
    ):
        errors.append("NOSE_LAYERS_LT_MAIN_LAYERS")

    n_steps = len(ast.steps)
    if n_steps < 1 or n_steps > MAX_FOLD_STEPS:
        errors.append(f"STEP_COUNT_OUT_OF_RANGE: {n_steps} (allowed 1..20)")

    # Validate fold step numbering, runtime op, symmetry, A4 bounds, lengths
    seen_step_indices: set[int] = set()
    for step in ast.steps:
        if not _is_strict_int(step.step_index) or step.step_index < 1:
            errors.append(f"INVALID_STEP_INDEX: {step.step_index}")
        elif step.step_index in seen_step_indices:
            errors.append(f"DUPLICATE_STEP_INDEX: {step.step_index}")
        else:
            seen_step_indices.add(step.step_index)

        if step.op not in VALID_FOLD_OPS:
            errors.append(f"INVALID_FOLD_OP: step={step.step_index} op={step.op!r}")

        x0, y0 = step.p0_mm
        x1, y1 = step.p1_mm
        if not all(_is_finite_real(v) for v in (x0, y0, x1, y1, step.fold_angle_deg)):
            errors.append(f"NON_FINITE_STEP_COORD: step={step.step_index}")
            continue
        if not (0.0 <= x0 <= ISO_A4_WIDTH_MM and 0.0 <= x1 <= ISO_A4_WIDTH_MM):
            errors.append(f"FOLD_X_OUT_OF_A4: step={step.step_index}")
        if not (0.0 <= y0 <= ISO_A4_HEIGHT_MM and 0.0 <= y1 <= ISO_A4_HEIGHT_MM):
            errors.append(f"FOLD_Y_OUT_OF_A4: step={step.step_index}")
        if not (-180.0 <= step.fold_angle_deg <= 180.0) or step.fold_angle_deg == 0.0:
            errors.append(
                f"INVALID_FOLD_ANGLE: step={step.step_index} "
                f"angle={step.fold_angle_deg}"
            )
        seg_len = math.hypot(x1 - x0, y1 - y0)
        if seg_len < MIN_FOLD_SEGMENT_LENGTH_MM:
            errors.append(
                f"DEGENERATE_FOLD_SEGMENT: step={step.step_index} len={seg_len:.3f}"
            )
        # REQ-DOM-002: symmetric=False allowed only for self-symmetric segments
        if not step.symmetric and not (
            is_centerline(x0, x1) or is_centered_horizontal(x0, y0, x1, y1)
        ):
            errors.append(f"ASYMMETRIC_FOLD_FORBIDDEN: step={step.step_index}")

    if (
        n_steps >= 1
        and len(seen_step_indices) == n_steps
        and sorted(seen_step_indices) != list(range(1, n_steps + 1))
    ):
            errors.append("NON_CONTIGUOUS_STEP_INDICES")

    # Check compiled crease pattern for exact duplicate (coords, fold_type)
    compiled = compile_crease_pattern(ast)
    seen_segs: set[tuple[int, int, int, int, str]] = set()
    for line in compiled:
        key = (
            round(line.x0_mm * 1000),
            round(line.y0_mm * 1000),
            round(line.x1_mm * 1000),
            round(line.y1_mm * 1000),
            line.fold_type,
        )
        if key in seen_segs:
            errors.append(f"DUPLICATE_FOLD_LINE: step={line.step_index}")
        seen_segs.add(key)

    # Topology checks: strict separation of flat-fold vs 3D non-flat vertices
    for vtx in ast.interior_vertices:
        angles = vtx.sector_angles_deg
        if len(angles) < 3 or any(not _is_finite_real(a) or a <= 0.0 for a in angles):
            errors.append(f"INVALID_VERTEX_SECTORS: {vtx.vertex_id}")
            continue
        total_angle = sum(angles)
        if abs(total_angle - 360.0) > ANGLE_TOL_DEG:
            errors.append(
                f"NON_DEVELOPABLE_VERTEX: {vtx.vertex_id} sum={total_angle:.3f}"
            )
        if vtx.is_flat_fold:
            if len(angles) % 2 != 0:
                errors.append(
                    f"FLAT_FOLD_ODD_DEGREE: {vtx.vertex_id} deg={len(angles)}"
                )
            else:
                odd_sum = sum(angles[0::2])
                if abs(odd_sum - 180.0) > ANGLE_TOL_DEG:
                    errors.append(
                        f"KAWASAKI_VIOLATION: {vtx.vertex_id} odd_sum={odd_sum:.3f}"
                    )
            if (
                not _is_strict_int(vtx.mountain_count)
                or not _is_strict_int(vtx.valley_count)
                or vtx.mountain_count < 0
                or vtx.valley_count < 0
            ):
                errors.append(f"INVALID_MV_COUNT: {vtx.vertex_id}")
            elif vtx.mountain_count + vtx.valley_count != len(angles):
                errors.append(f"MAEKAWA_DEGREE_MISMATCH: {vtx.vertex_id}")
            elif abs(vtx.mountain_count - vtx.valley_count) != 2:
                errors.append(
                    f"MAEKAWA_VIOLATION: {vtx.vertex_id} "
                    f"|M({vtx.mountain_count})-V({vtx.valley_count})| != 2"
                )

    # 3D completed geometry non-penetration & developable strain checks
    pc = ast.panel_check
    if pc.has_self_intersection:
        errors.append("PANEL_3D_SELF_INTERSECTION")
    if pc.has_layer_penetration:
        errors.append("PANEL_3D_LAYER_PENETRATION")
    if (
        not _is_finite_real(pc.max_edge_strain)
        or pc.max_edge_strain < 0.0
        or pc.max_edge_strain > STRAIN_TOL
    ):
        errors.append(f"NON_DEVELOPABLE_EDGE_STRAIN: {pc.max_edge_strain}")
    if (
        not _is_finite_real(pc.max_area_strain)
        or pc.max_area_strain < 0.0
        or pc.max_area_strain > STRAIN_TOL
    ):
        errors.append(f"NON_DEVELOPABLE_AREA_STRAIN: {pc.max_area_strain}")

    return ValidationResult(valid=len(errors) == 0, errors=tuple(errors))


@dataclass(frozen=True)
class CandidateScoreEntry:
    """Candidate summary for non-transitive tie-breaker ranking."""

    design_id: str
    cvar10_s: float
    step_count: int
    max_layers_main: int
    min_fold_width_mm: float


def rank_tie_bucket(
    candidates: list[CandidateScoreEntry],
    *,
    score_window_s: float = 0.05,
) -> tuple[list[CandidateScoreEntry], list[CandidateScoreEntry]]:
    """Extract the single <= 0.05 s top bucket (no pairwise chaining) & sort it.

    Returns ``(sorted_top_bucket, remaining_by_score_desc)``.
    Bucket lexicographic order (T-10 section 1.3):
    1. ``step_count`` ascending
    2. ``max_layers_main`` ascending
    3. ``min_fold_width_mm`` descending
    4. ``design_id`` ascending
    """
    if not candidates:
        return [], []
    if not _is_finite_real(score_window_s) or score_window_s < 0.0:
        raise ValueError("score_window_s must be finite and >= 0")
    for c in candidates:
        if not _is_finite_real(c.cvar10_s) or not _is_finite_real(c.min_fold_width_mm):
            raise ValueError(f"non-finite candidate metric: {c.design_id}")
        if not _is_strict_int(c.step_count) or c.step_count < 1:
            raise ValueError(f"invalid step_count: {c.step_count!r}")
        if not _is_strict_int(c.max_layers_main) or c.max_layers_main < 1:
            raise ValueError(f"invalid max_layers_main: {c.max_layers_main!r}")

    best_score = max(c.cvar10_s for c in candidates)
    cutoff = best_score - score_window_s

    top_bucket = [c for c in candidates if c.cvar10_s >= cutoff - 1e-12]
    rest = [c for c in candidates if c.cvar10_s < cutoff - 1e-12]

    top_sorted = sorted(
        top_bucket,
        key=lambda c: (
            c.step_count,
            c.max_layers_main,
            -c.min_fold_width_mm,
            c.design_id,
        ),
    )
    rest_sorted = sorted(rest, key=lambda c: (-c.cvar10_s, c.design_id))
    return top_sorted, rest_sorted
