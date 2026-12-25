"""L2 -> L3 Frozen Print Pack DTO builder & fail-closed validator (REQ-PRT-001/002).

Implements T-10 section 3.1:
- L3 (``src/milcy_tools/``) consumes ONLY this frozen JSON DTO, never L1 internals.
- Computes ``template_hash`` (lowercase 64-hex SHA-256 over canonical RFC 8785 JSON
  of the pre-PDF DTO excluding ``template_hash``). Note: ``design_id`` identifies
  the geometry; ``template_hash`` authenticates the entire print batch DTO.
- ``validate_print_pack_dto()`` independently validates structure, coordinates,
  bounds, finite numbers, and control-character-free text in addition to
  ``template_hash`` verification.
"""

from __future__ import annotations

import hashlib
import math
import re
from typing import Any

from milcy.contracts.ids import (
    canonicalize_json_bytes,
    generate_random_id,
    validate_canonical_id,
)
from milcy.geometry.ast import (
    ISO_A4_HEIGHT_MM,
    ISO_A4_WIDTH_MM,
    PAPER_GRAIN_DIRECTION,
    PAPER_GSM,
    PAPER_NOMINAL_MASS_G,
    PAPER_THICKNESS_MM,
    VALID_FOLD_LINE_TYPES,
    VALID_FOLD_OPS,
    PaperPlaneAST,
    compile_crease_pattern,
)
from milcy.geometry.validator import (
    MAX_FOLD_STEPS,
    MIN_FOLD_SEGMENT_LENGTH_MM,
    validate_ast,
)

PRINT_DTO_SCHEMA_VERSION = "1.0"
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_CTRL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")

REQUIRED_DTO_KEYS = frozenset(
    {
        "schema_version",
        "design_id",
        "design_name",
        "split",
        "ast_schema_version",
        "print_batch_id",
        "specimen_ids",
        "template_hash",
        "paper_spec",
        "fold_lines",
        "steps",
        "nominal_inspection",
    }
)

REQUIRED_INSPECTION_KEYS = frozenset(
    {
        "wing_span_mm",
        "fuselage_length_mm",
        "dihedral_deg",
        "expected_cg_from_nose_mm",
        "mass_nominal_g",
        "mass_tol_g",
        "scale_bar_mm",
        "scale_tol_mm",
        "max_initial_te_diff_mm",
        "registration_tol_mm",
    }
)


def _is_finite_num(v: Any) -> bool:
    return (
        isinstance(v, (int, float))
        and not isinstance(v, bool)
        and math.isfinite(float(v))
    )


def _validate_safe_text(val: Any, field_name: str, max_len: int = 160) -> None:
    if not isinstance(val, str):
        raise ValueError(f"{field_name} must be a string")
    if len(val) > max_len:
        raise ValueError(f"{field_name} exceeds max length {max_len}")
    if _CTRL_CHAR_RE.search(val):
        raise ValueError(f"{field_name} contains forbidden control characters")


def _compute_template_hash(dto_without_hash: dict[str, Any]) -> str:
    payload = {k: v for k, v in dto_without_hash.items() if k != "template_hash"}
    return hashlib.sha256(canonicalize_json_bytes(payload)).hexdigest()


def build_print_pack_dto(
    ast: PaperPlaneAST,
    *,
    print_batch_id: str | None = None,
    specimen_ids: list[str] | None = None,
    n_specimens: int = 1,
) -> dict[str, Any]:
    """Validate AST and export the frozen L2 -> L3 Print Pack JSON DTO."""
    val = validate_ast(ast)
    if not val.valid:
        raise ValueError(f"cannot export invalid AST: {', '.join(val.errors)}")

    batch_id = (
        validate_canonical_id(print_batch_id)
        if print_batch_id is not None
        else generate_random_id()
    )
    if specimen_ids is not None:
        if not specimen_ids:
            raise ValueError("specimen_ids must be non-empty when provided")
        specs = [validate_canonical_id(sid) for sid in specimen_ids]
        if len(set(specs)) != len(specs):
            raise ValueError("duplicate specimen_id in specimen_ids")
    else:
        if n_specimens < 1:
            raise ValueError("n_specimens must be >= 1")
        specs = [generate_random_id() for _ in range(n_specimens)]

    compiled_lines = [line.to_dict() for line in compile_crease_pattern(ast)]
    steps_list = [
        step.to_dict() for step in sorted(ast.steps, key=lambda s: s.step_index)
    ]

    dto: dict[str, Any] = {
        "schema_version": PRINT_DTO_SCHEMA_VERSION,
        "design_id": ast.design_id(),
        "design_name": ast.name,
        "split": ast.split,
        "ast_schema_version": ast.ast_schema_version,
        "print_batch_id": batch_id,
        "specimen_ids": specs,
        "paper_spec": {
            "format": "ISO_A4",
            "width_mm": ISO_A4_WIDTH_MM,
            "height_mm": ISO_A4_HEIGHT_MM,
            "gsm": PAPER_GSM,
            "thickness_mm": PAPER_THICKNESS_MM,
            "grain_direction": PAPER_GRAIN_DIRECTION,
        },
        "fold_lines": compiled_lines,
        "steps": steps_list,
        "nominal_inspection": {
            "wing_span_mm": float(ast.wing_span_mm),
            "fuselage_length_mm": float(ast.fuselage_length_mm),
            "dihedral_deg": float(ast.dihedral_deg),
            "expected_cg_from_nose_mm": float(ast.cg_from_nose_mm),
            "mass_nominal_g": PAPER_NOMINAL_MASS_G,
            "mass_tol_g": 0.20,
            "scale_bar_mm": 100.0,
            "scale_tol_mm": 0.5,
            "max_initial_te_diff_mm": 3.0,
            "registration_tol_mm": 1.0,
        },
    }
    dto["template_hash"] = _compute_template_hash(dto)
    return dto


def validate_print_pack_dto(dto: dict[str, Any]) -> None:
    """Fail-closed validation of a frozen L2 -> L3 Print Pack DTO."""
    if not isinstance(dto, dict):
        raise ValueError("print pack DTO must be a dict")
    missing = REQUIRED_DTO_KEYS - set(dto.keys())
    if missing:
        raise ValueError(f"missing required print DTO keys: {sorted(missing)}")
    if dto["schema_version"] != PRINT_DTO_SCHEMA_VERSION:
        raise ValueError(
            f"unsupported print DTO schema_version: {dto['schema_version']!r}"
        )
    if dto["split"] not in {"calibration", "held_out_readonly", "generated"}:
        raise ValueError(f"invalid split: {dto['split']!r}")
    _validate_safe_text(dto["design_name"], "design_name", max_len=80)
    if not dto["design_name"].strip():
        raise ValueError("design_name must be non-empty")

    validate_canonical_id(dto["design_id"])
    validate_canonical_id(dto["print_batch_id"])
    specs = dto["specimen_ids"]
    if not isinstance(specs, list) or not specs:
        raise ValueError("specimen_ids must be a non-empty list")
    for sid in specs:
        validate_canonical_id(sid)
    if len(set(specs)) != len(specs):
        raise ValueError("duplicate specimen_id in print DTO")

    ps = dto["paper_spec"]
    if (
        not isinstance(ps, dict)
        or ps.get("format") != "ISO_A4"
        or ps.get("width_mm") != ISO_A4_WIDTH_MM
        or ps.get("height_mm") != ISO_A4_HEIGHT_MM
        or ps.get("grain_direction") != PAPER_GRAIN_DIRECTION
    ):
        raise ValueError("invalid paper_spec in print DTO")

    # Independent L3 validation of fold_lines
    flines = dto["fold_lines"]
    if not isinstance(flines, list) or not flines:
        raise ValueError("fold_lines must be a non-empty list")
    for idx, line in enumerate(flines):
        if not isinstance(line, dict):
            raise ValueError(f"fold_lines[{idx}] must be a dict")
        if line.get("fold_type") not in VALID_FOLD_LINE_TYPES:
            raise ValueError(f"invalid fold_type in fold_lines[{idx}]")
        coords = (
            line.get("x0_mm"),
            line.get("y0_mm"),
            line.get("x1_mm"),
            line.get("y1_mm"),
            line.get("fold_angle_deg"),
        )
        if not all(_is_finite_num(c) for c in coords):
            raise ValueError(f"non-finite fold_lines[{idx}] coordinate")
        x0, y0, x1, y1, _ = (float(c) for c in coords)
        if not (
            0.0 <= x0 <= ISO_A4_WIDTH_MM
            and 0.0 <= x1 <= ISO_A4_WIDTH_MM
            and 0.0 <= y0 <= ISO_A4_HEIGHT_MM
            and 0.0 <= y1 <= ISO_A4_HEIGHT_MM
        ):
            raise ValueError(f"fold_lines[{idx}] out of A4 bounds")
        if math.hypot(x1 - x0, y1 - y0) < MIN_FOLD_SEGMENT_LENGTH_MM:
            raise ValueError(f"fold_lines[{idx}] segment too short")

    # Independent L3 validation of steps
    steps = dto["steps"]
    if not isinstance(steps, list) or not (1 <= len(steps) <= MAX_FOLD_STEPS):
        raise ValueError("steps must have length 1..20")
    for idx, step in enumerate(steps):
        if not isinstance(step, dict):
            raise ValueError(f"steps[{idx}] must be a dict")
        if step.get("op") not in VALID_FOLD_OPS:
            raise ValueError(f"invalid op in steps[{idx}]")
        if not _is_finite_num(step.get("fold_angle_deg")):
            raise ValueError(f"non-finite fold_angle_deg in steps[{idx}]")
        _validate_safe_text(step.get("description", ""), f"steps[{idx}].description")

    # Independent L3 validation of nominal_inspection
    ni = dto["nominal_inspection"]
    if not isinstance(ni, dict):
        raise ValueError("nominal_inspection must be a dict")
    missing_ni = REQUIRED_INSPECTION_KEYS - set(ni.keys())
    if missing_ni:
        raise ValueError(f"missing nominal_inspection keys: {sorted(missing_ni)}")
    for k in REQUIRED_INSPECTION_KEYS:
        if not _is_finite_num(ni[k]):
            raise ValueError(f"non-finite nominal_inspection.{k}")

    # Authenticate full pre-PDF DTO with SHA-256 template_hash
    th = dto["template_hash"]
    if not isinstance(th, str) or not _SHA256_RE.match(th):
        raise ValueError("template_hash must be lowercase 64-hex SHA-256")
    expected_hash = _compute_template_hash(dto)
    if th != expected_hash:
        raise ValueError(f"template_hash mismatch: expected {expected_hash}, got {th}")
