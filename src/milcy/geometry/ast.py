"""Zero-thickness neutral-surface Geometry AST & crease compilation (REQ-DOM-001/002).

Implements T-10 section 1.1 & 1.2:
- Immutable ISO A4 paper spec (210 x 297 mm, 80 g/m^2, Y-grain, 4.9896e-3 kg).
- Strictly linear, left-right symmetric folds around x = 105.0 mm (centerline
  folds are single-normalized, never duplicated).
- Strict REQ-DOM-004 separation: forbids natural curl, springback, cut, glue,
  tape, and ballast fields in the design-space AST schema.
- Deterministic RFC 8785 canonical JSON -> content-addressed 12+1 Crockford
  Base32 Luhn mod 32 ``design_id`` derivation (includes geometric inputs and
  declared ``interior_vertices``; excludes derived verification results such as
  ``panel_check``).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Literal

from milcy.contracts.ids import derive_design_id

ISO_A4_WIDTH_MM = 210.0
ISO_A4_HEIGHT_MM = 297.0
ISO_A4_CENTER_X_MM = ISO_A4_WIDTH_MM / 2.0  # 105.0 mm
PAPER_GSM = 80.0
PAPER_THICKNESS_MM = 0.105
PAPER_NOMINAL_MASS_KG = 4.9896e-3
PAPER_NOMINAL_MASS_G = 4.99
PAPER_GRAIN_DIRECTION = "Y_long_edge"

AST_SCHEMA_VERSION = "1.0"

SplitType = Literal["calibration", "held_out_readonly", "generated"]
FoldOp = Literal["valley", "mountain", "gusset", "winglet", "elevon", "accordion"]
FoldLineType = Literal["mountain", "valley", "crease"]

VALID_FOLD_OPS = frozenset(
    {"valley", "mountain", "gusset", "winglet", "elevon", "accordion"}
)
VALID_FOLD_LINE_TYPES = frozenset({"mountain", "valley", "crease"})

FORBIDDEN_AST_TOKENS = (
    "natural_curl",
    "springback",
    "humidity_warp",
    "cut",
    "glue",
    "tape",
    "ballast",
)


def _norm_zero(v: float) -> float:
    return 0.0 if v == 0.0 else float(v)


@dataclass(frozen=True)
class FoldStep:
    """Single constructive linear fold operation on the A4 neutral surface."""

    step_index: int
    op: FoldOp
    p0_mm: tuple[float, float]
    p1_mm: tuple[float, float]
    fold_angle_deg: float
    symmetric: bool = True
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "description": self.description,
            "fold_angle_deg": _norm_zero(self.fold_angle_deg),
            "op": self.op,
            "p0_mm": [_norm_zero(self.p0_mm[0]), _norm_zero(self.p0_mm[1])],
            "p1_mm": [_norm_zero(self.p1_mm[0]), _norm_zero(self.p1_mm[1])],
            "step_index": int(self.step_index),
            "symmetric": bool(self.symmetric),
        }


@dataclass(frozen=True)
class InteriorVertex:
    """Interior fold vertex metadata for flat-fold or 3D developability checks.

    - ``is_flat_fold=True``: local necessary conditions Kawasaki (sum odd
      sector angles == 180 deg) and Maekawa (|M - V| == 2). Global layer
      non-penetration is enforced separately by ``PanelStrainCheck``.
    - ``is_flat_fold=False`` (3D non-flat completed geometry): NOT subject to
      Kawasaki/Maekawa; subject to developability (sum sector angles == 360 deg).
    """

    vertex_id: str
    sector_angles_deg: tuple[float, ...]
    mountain_count: int
    valley_count: int
    is_flat_fold: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "is_flat_fold": bool(self.is_flat_fold),
            "mountain_count": int(self.mountain_count),
            "sector_angles_deg": [_norm_zero(a) for a in self.sector_angles_deg],
            "valley_count": int(self.valley_count),
            "vertex_id": self.vertex_id,
        }


@dataclass(frozen=True)
class PanelStrainCheck:
    """3D non-flat panel integrity metrics (derived check, excluded from design_id)."""

    has_self_intersection: bool = False
    has_layer_penetration: bool = False
    max_edge_strain: float = 0.0
    max_area_strain: float = 0.0


@dataclass(frozen=True)
class PaperPlaneAST:
    """Zero-thickness neutral-surface paper airplane AST (schema 1.0)."""

    name: str
    split: SplitType
    steps: tuple[FoldStep, ...]
    dihedral_deg: float
    wing_span_mm: float
    fuselage_length_mm: float
    min_fold_width_mm: float
    max_layers_main: int
    max_layers_nose_15mm: int
    cg_from_nose_mm: float
    ast_schema_version: str = AST_SCHEMA_VERSION
    interior_vertices: tuple[InteriorVertex, ...] = field(default_factory=tuple)
    panel_check: PanelStrainCheck = field(default_factory=PanelStrainCheck)
    extra_fields: dict[str, Any] = field(default_factory=dict)

    def to_canonical_dict(self) -> dict[str, Any]:
        """Return SI-normalized canonical dict for content-addressed design_id.

        Includes all geometric design inputs and declared ``interior_vertices``.
        Excludes derived verification results (``panel_check``).
        """
        return {
            "ast_schema_version": self.ast_schema_version,
            "cg_from_nose_m": _norm_zero(self.cg_from_nose_mm) * 1e-3,
            "dihedral_deg": _norm_zero(self.dihedral_deg),
            "fuselage_length_m": _norm_zero(self.fuselage_length_mm) * 1e-3,
            "interior_vertices": [
                v.to_dict()
                for v in sorted(self.interior_vertices, key=lambda x: x.vertex_id)
            ],
            "max_layers_main": int(self.max_layers_main),
            "max_layers_nose_15mm": int(self.max_layers_nose_15mm),
            "min_fold_width_m": _norm_zero(self.min_fold_width_mm) * 1e-3,
            "name": self.name,
            "paper_spec": {
                "grain_direction": PAPER_GRAIN_DIRECTION,
                "gsm": PAPER_GSM,
                "height_m": ISO_A4_HEIGHT_MM * 1e-3,
                "width_m": ISO_A4_WIDTH_MM * 1e-3,
            },
            "split": self.split,
            "steps": [
                s.to_dict() for s in sorted(self.steps, key=lambda x: x.step_index)
            ],
            "wing_span_m": _norm_zero(self.wing_span_mm) * 1e-3,
        }

    def design_id(self) -> str:
        """Derive deterministic 12+1 Crockford Base32 Luhn mod 32 design_id."""
        return derive_design_id(self.to_canonical_dict())


@dataclass(frozen=True)
class CompiledFoldLine:
    """Single compiled 2D crease line on the A4 sheet (top-left origin, mm)."""

    step_index: int
    fold_type: FoldLineType
    x0_mm: float
    y0_mm: float
    x1_mm: float
    y1_mm: float
    fold_angle_deg: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "fold_angle_deg": _norm_zero(self.fold_angle_deg),
            "fold_type": self.fold_type,
            "step_index": int(self.step_index),
            "x0_mm": _norm_zero(self.x0_mm),
            "x1_mm": _norm_zero(self.x1_mm),
            "y0_mm": _norm_zero(self.y0_mm),
            "y1_mm": _norm_zero(self.y1_mm),
        }


def _op_to_fold_line_type(op: FoldOp, angle_deg: float) -> FoldLineType:
    if op == "mountain":
        return "mountain"
    if op == "valley":
        return "valley"
    if op in {"winglet", "elevon"}:
        return "valley" if angle_deg >= 0.0 else "mountain"
    return "crease"


def is_centerline(x0: float, x1: float, tol_mm: float = 1e-6) -> bool:
    return (
        abs(x0 - ISO_A4_CENTER_X_MM) <= tol_mm
        and abs(x1 - ISO_A4_CENTER_X_MM) <= tol_mm
    )


def is_centered_horizontal(
    x0: float, y0: float, x1: float, y1: float, tol_mm: float = 1e-6
) -> bool:
    return abs(y0 - y1) <= tol_mm and abs((x0 + x1) - ISO_A4_WIDTH_MM) <= tol_mm


def _mirror_x(x_mm: float) -> float:
    return _norm_zero(ISO_A4_WIDTH_MM - x_mm)


def _canonical_endpoints(
    x0: float, y0: float, x1: float, y1: float
) -> tuple[float, float, float, float]:
    nx0, ny0, nx1, ny1 = (
        _norm_zero(x0),
        _norm_zero(y0),
        _norm_zero(x1),
        _norm_zero(y1),
    )
    if (nx0, ny0) <= (nx1, ny1):
        return (nx0, ny0, nx1, ny1)
    return (nx1, ny1, nx0, ny0)


def compile_crease_pattern(ast: PaperPlaneAST) -> list[CompiledFoldLine]:
    """Deterministically compile AST steps into 2D A4 crease lines.

    Enforces left-right symmetry around x = 105.0 mm and single-normalizes
    centerline folds so y_b = 0 is never duplicated.
    """
    lines: list[CompiledFoldLine] = []
    for step in sorted(ast.steps, key=lambda s: s.step_index):
        x0, y0 = step.p0_mm
        x1, y1 = step.p1_mm
        if not all(
            not isinstance(v, bool) and math.isfinite(v)
            for v in (x0, y0, x1, y1, step.fold_angle_deg)
        ):
            continue
        ftype = _op_to_fold_line_type(step.op, step.fold_angle_deg)
        cx0, cy0, cx1, cy1 = _canonical_endpoints(x0, y0, x1, y1)
        lines.append(
            CompiledFoldLine(
                step_index=step.step_index,
                fold_type=ftype,
                x0_mm=cx0,
                y0_mm=cy0,
                x1_mm=cx1,
                y1_mm=cy1,
                fold_angle_deg=_norm_zero(step.fold_angle_deg),
            )
        )
        if step.symmetric and not is_centerline(x0, x1):
            mx0, my0, mx1, my1 = _canonical_endpoints(
                _mirror_x(x0), y0, _mirror_x(x1), y1
            )
            lines.append(
                CompiledFoldLine(
                    step_index=step.step_index,
                    fold_type=ftype,
                    x0_mm=mx0,
                    y0_mm=my0,
                    x1_mm=mx1,
                    y1_mm=my1,
                    fold_angle_deg=_norm_zero(step.fold_angle_deg),
                )
            )
    return lines
