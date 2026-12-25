"""L2 Geometry AST, validator, Calibration-6 catalog, and frozen Print DTO."""

from milcy.geometry.ast import (
    ISO_A4_HEIGHT_MM,
    ISO_A4_WIDTH_MM,
    PAPER_GRAIN_DIRECTION,
    PAPER_GSM,
    PAPER_NOMINAL_MASS_G,
    PAPER_NOMINAL_MASS_KG,
    PAPER_THICKNESS_MM,
    CompiledFoldLine,
    FoldStep,
    InteriorVertex,
    PanelStrainCheck,
    PaperPlaneAST,
    compile_crease_pattern,
)
from milcy.geometry.calibration6 import CALIBRATION_6_NAMES, build_calibration_6
from milcy.geometry.print_dto import build_print_pack_dto, validate_print_pack_dto
from milcy.geometry.validator import (
    CandidateScoreEntry,
    ValidationResult,
    rank_tie_bucket,
    validate_ast,
)

__all__ = [
    "CALIBRATION_6_NAMES",
    "CandidateScoreEntry",
    "CompiledFoldLine",
    "FoldStep",
    "ISO_A4_HEIGHT_MM",
    "ISO_A4_WIDTH_MM",
    "InteriorVertex",
    "PAPER_GRAIN_DIRECTION",
    "PAPER_GSM",
    "PAPER_NOMINAL_MASS_G",
    "PAPER_NOMINAL_MASS_KG",
    "PAPER_THICKNESS_MM",
    "PanelStrainCheck",
    "PaperPlaneAST",
    "ValidationResult",
    "build_calibration_6",
    "build_print_pack_dto",
    "compile_crease_pattern",
    "rank_tie_bucket",
    "validate_ast",
    "validate_print_pack_dto",
]
