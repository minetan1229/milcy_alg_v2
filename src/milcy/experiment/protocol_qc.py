"""One-person Calibration-6 RCBD scheduler, fatigue/retirement checker, and QC gates.

Implements docs/基本設計/03 Section 4.1 (REQ-EXP-001..004, ADR-4):
- Strict separation of Calibration-6 (``split == "calibration"``) from Held-Out
  Sky King (``split == "held_out_readonly"``); any held-out design in RCBD or
  production Calibration-6 QC is rejected fail-closed.
- Deterministic RCBD block scheduling partitioned into 1-person non-HVAC
  sub-blocks (<= 20..24 throws per sub-block).
- Post-trim re-inspection baseline (``initial_te_diff_mm <= 3.0 mm``, mass
  ``4.99 +/- 0.20 g``, scale ``100.0 +/- 0.5 mm``, duplex reg ``<= 1.0 mm``).
- Fatigue caps (``trim_throws <= 3``, ``measured_throws <= 8``,
  ``trim + measured <= 10``) and relative retirement criteria against the
  post-trim baseline (``nose_crush_mm > 2.0``, ``|te_diff - baseline| > 2.0``,
  ``|te_diff| > 5.0``, ``|dihedral_asym_deg| > 5.0``, ``crease_opening_mm > 5.0``).
- Append-only zero-gap trial log and production QC gate (``n_specimen >= 8``,
  ``k_valid >= 4``, ``conditioning_24h == "verified"``,
  ``camera_mode == "2cam_led_sync"``).
"""

from __future__ import annotations

import math
import random
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

MIN_PRODUCTION_SPECIMENS = 8
REQUIRED_K_VALID = 4
MAX_TRIM_THROWS = 3
MAX_MEASURED_THROWS = 8
MAX_TOTAL_FATIGUE_THROWS = 10

NOMINAL_MASS_G = 4.99
MASS_TOL_G = 0.20
NOMINAL_SCALE_MM = 100.0
SCALE_TOL_MM = 0.5
MAX_DUPLEX_REG_MM = 1.0
MAX_INITIAL_TE_DIFF_MM = 3.0

MAX_NOSE_CRUSH_MM = 2.0
MAX_TE_DIFF_DELTA_MM = 2.0
MAX_TE_DIFF_ABS_MM = 5.0
MAX_DIHEDRAL_ASYM_DEG = 5.0
MAX_CREASE_OPENING_MM = 5.0

ALLOWED_INVALID_TRIAL_CODES = frozenset(
    {
        "wall_ceiling_hit",
        "bad_release",
        "video_missing",
        "sync_error",
        "damage_retired",
    }
)


class ExperimentProtocolError(ValueError):
    """Fail-closed violation of REQ-EXP-001..004 experiment protocol."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(f"[{code}] {message}")


def _check_finite(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ExperimentProtocolError(
            "INVALID_NUMBER", f"{name} must be a finite number, got {value!r}"
        )
    f = float(value)
    if not math.isfinite(f):
        raise ExperimentProtocolError(
            "NON_FINITE_NUMBER", f"{name} must be finite, got {value!r}"
        )
    return f


def _check_nonneg_int(value: object, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ExperimentProtocolError(
            "INVALID_INT", f"{name} must be int >= 0, got {value!r}"
        )
    return value


@dataclass(frozen=True)
class RCBDSubBlock:
    """One non-HVAC 1-person session sub-block (<= 24 planned throws)."""

    subblock_index: int
    items: tuple[tuple[int, str], ...]  # (rcbd_block_index, design_id)
    planned_throws: int


def generate_rcbd_subblocks(
    design_ids: Sequence[str],
    *,
    splits_by_design: Mapping[str, str],
    n_specimens_per_design: int = MIN_PRODUCTION_SPECIMENS,
    k_valid: int = REQUIRED_K_VALID,
    max_throws_per_subblock: int = 24,
    seed: int = 20261225,
) -> tuple[RCBDSubBlock, ...]:
    """Generate deterministic RCBD blocks split into 1-person non-HVAC sub-blocks."""
    if not design_ids:
        raise ExperimentProtocolError("EMPTY_DESIGNS", "design_ids must be non-empty")
    if len(set(design_ids)) != len(design_ids):
        raise ExperimentProtocolError(
            "DUPLICATE_DESIGN_ID", "design_ids must not contain duplicates"
        )
    for did in design_ids:
        split = splits_by_design.get(did)
        if split != "calibration":
            raise ExperimentProtocolError(
                "HELD_OUT_OR_INVALID_SPLIT",
                f"design {did!r} has split={split!r}; RCBD accepts only 'calibration'",
            )

    n_spec = _check_nonneg_int(n_specimens_per_design, "n_specimens_per_design")
    if n_spec < MIN_PRODUCTION_SPECIMENS:
        raise ExperimentProtocolError(
            "INSUFFICIENT_SPECIMENS",
            f"production RCBD requires n_specimens_per_design >= "
            f"{MIN_PRODUCTION_SPECIMENS}, got {n_spec}",
        )
    k_val = _check_nonneg_int(k_valid, "k_valid")
    if k_val < 1:
        raise ExperimentProtocolError("INVALID_K_VALID", "k_valid must be >= 1")
    max_throws = _check_nonneg_int(max_throws_per_subblock, "max_throws_per_subblock")
    if max_throws < k_val or max_throws > 24:
        raise ExperimentProtocolError(
            "INVALID_SUBBLOCK_CAP",
            f"max_throws_per_subblock must be in [{k_val}, 24], got {max_throws}",
        )

    rng = random.Random(seed)
    ordered_pairs: list[tuple[int, str]] = []
    base = list(design_ids)
    for block_idx in range(n_spec):
        perm = list(base)
        rng.shuffle(perm)
        for did in perm:
            ordered_pairs.append((block_idx, did))

    subblocks: list[RCBDSubBlock] = []
    cur_items: list[tuple[int, str]] = []
    cur_throws = 0
    for pair in ordered_pairs:
        if cur_items and cur_throws + k_val > max_throws:
            subblocks.append(
                RCBDSubBlock(
                    subblock_index=len(subblocks),
                    items=tuple(cur_items),
                    planned_throws=cur_throws,
                )
            )
            cur_items = []
            cur_throws = 0
        cur_items.append(pair)
        cur_throws += k_val

    if cur_items:
        subblocks.append(
            RCBDSubBlock(
                subblock_index=len(subblocks),
                items=tuple(cur_items),
                planned_throws=cur_throws,
            )
        )
    return tuple(subblocks)


@dataclass(frozen=True)
class SpecimenBaseline:
    """Post-trim re-inspection baseline (Delta = 0) for one specimen."""

    mass_g: float
    scale_x_mm: float
    scale_y_mm: float
    duplex_reg_mm: float
    baseline_te_diff_mm: float


@dataclass(frozen=True)
class InspectionDecision:
    """Accept/reject result for initial post-trim specimen inspection."""

    accepted: bool
    rejection_reasons: tuple[str, ...]


def evaluate_post_trim_inspection(baseline: SpecimenBaseline) -> InspectionDecision:
    """Check post-trim re-inspection limits (mass, scale, duplex, initial TE diff)."""
    mass = _check_finite(baseline.mass_g, "mass_g")
    sx = _check_finite(baseline.scale_x_mm, "scale_x_mm")
    sy = _check_finite(baseline.scale_y_mm, "scale_y_mm")
    dup = _check_finite(baseline.duplex_reg_mm, "duplex_reg_mm")
    te = _check_finite(baseline.baseline_te_diff_mm, "baseline_te_diff_mm")

    reasons: list[str] = []
    if abs(mass - NOMINAL_MASS_G) > MASS_TOL_G:
        reasons.append("MASS_OUT_OF_TOLERANCE")
    if abs(sx - NOMINAL_SCALE_MM) > SCALE_TOL_MM:
        reasons.append("SCALE_X_OUT_OF_TOLERANCE")
    if abs(sy - NOMINAL_SCALE_MM) > SCALE_TOL_MM:
        reasons.append("SCALE_Y_OUT_OF_TOLERANCE")
    if abs(dup) > MAX_DUPLEX_REG_MM:
        reasons.append("DUPLEX_REG_EXCEEDS_1MM")
    if abs(te) > MAX_INITIAL_TE_DIFF_MM:
        reasons.append("INITIAL_TE_DIFF_EXCEEDS_3MM")

    return InspectionDecision(
        accepted=len(reasons) == 0,
        rejection_reasons=tuple(reasons),
    )


@dataclass(frozen=True)
class SpecimenMeasurement:
    """In-session fatigue counters and physical geometry checks for a specimen."""

    trim_throws: int
    measured_throws: int
    nose_crush_mm: float
    te_diff_mm: float
    dihedral_asym_deg: float
    crease_opening_mm: float


@dataclass(frozen=True)
class FatigueDecision:
    """Fatigue cap and relative retirement verdict for one specimen."""

    retired: bool
    reasons: tuple[str, ...]


def evaluate_specimen_fatigue_and_retirement(
    baseline: SpecimenBaseline,
    measurement: SpecimenMeasurement,
) -> FatigueDecision:
    """Evaluate throw fatigue caps and post-trim relative retirement rules."""
    trim_n = _check_nonneg_int(measurement.trim_throws, "trim_throws")
    meas_n = _check_nonneg_int(measurement.measured_throws, "measured_throws")
    nose = _check_finite(measurement.nose_crush_mm, "nose_crush_mm")
    te = _check_finite(measurement.te_diff_mm, "te_diff_mm")
    base_te = _check_finite(baseline.baseline_te_diff_mm, "baseline_te_diff_mm")
    dih = _check_finite(measurement.dihedral_asym_deg, "dihedral_asym_deg")
    crease = _check_finite(measurement.crease_opening_mm, "crease_opening_mm")

    reasons: list[str] = []
    if trim_n > MAX_TRIM_THROWS:
        reasons.append("TRIM_THROWS_EXCEEDS_3")
    if meas_n > MAX_MEASURED_THROWS:
        reasons.append("MEASURED_THROWS_EXCEEDS_8")
    if trim_n + meas_n > MAX_TOTAL_FATIGUE_THROWS:
        reasons.append("TOTAL_FATIGUE_EXCEEDS_10")
    if nose > MAX_NOSE_CRUSH_MM:
        reasons.append("NOSE_CRUSH_GT_2MM")
    if abs(te - base_te) > MAX_TE_DIFF_DELTA_MM:
        reasons.append("TE_DIFF_DELTA_GT_2MM")
    if abs(te) > MAX_TE_DIFF_ABS_MM:
        reasons.append("TE_DIFF_ABS_GT_5MM")
    if abs(dih) > MAX_DIHEDRAL_ASYM_DEG:
        reasons.append("DIHEDRAL_ASYM_GT_5DEG")
    if crease > MAX_CREASE_OPENING_MM:
        reasons.append("CREASE_OPENING_GT_5MM")

    return FatigueDecision(retired=len(reasons) > 0, reasons=tuple(reasons))


@dataclass(frozen=True)
class TrialLogEntry:
    """Append-only trial log record for production Calibration-6 QC."""

    trial_seq: int
    design_id: str
    split: str
    specimen_id: str
    dataset_tier: str
    conditioning_24h: str
    camera_mode: str
    is_valid: bool
    invalid_code: str | None = None


@dataclass(frozen=True)
class ProductionQCResult:
    """Overall Calibration-6 production QC verdict."""

    passed: bool
    valid_specimens_by_design: dict[str, int]
    failure_reasons: tuple[str, ...]


def validate_production_qc(
    records: Sequence[TrialLogEntry],
    *,
    expected_design_ids: Sequence[str],
    min_specimens: int = MIN_PRODUCTION_SPECIMENS,
    required_k_valid: int = REQUIRED_K_VALID,
) -> ProductionQCResult:
    """Verify zero-gap append-only trial log and Calibration-6 production QC gates."""
    if not expected_design_ids:
        raise ExperimentProtocolError(
            "EMPTY_EXPECTED_DESIGNS", "expected_design_ids must be non-empty"
        )
    expected_set = set(expected_design_ids)
    failures: list[str] = []

    if not records:
        return ProductionQCResult(
            passed=False,
            valid_specimens_by_design={d: 0 for d in expected_design_ids},
            failure_reasons=("EMPTY_TRIAL_LOG",),
        )

    # Check strictly contiguous append-only sequence numbers starting at 1 (no gaps)
    seqs = [r.trial_seq for r in records]
    if seqs != list(range(1, len(records) + 1)):
        failures.append("NON_CONTIGUOUS_TRIAL_SEQ")

    valid_counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))

    for rec in records:
        if rec.split != "calibration":
            raise ExperimentProtocolError(
                "HELD_OUT_CONTAMINATION",
                f"trial_seq={rec.trial_seq} has split={rec.split!r}; "
                "held_out_readonly is forbidden in Calibration-6 QC",
            )
        if rec.design_id not in expected_set:
            failures.append(f"UNEXPECTED_DESIGN:{rec.design_id}")
        if rec.dataset_tier != "production":
            failures.append("NON_PRODUCTION_TIER_IN_CAL001")
        if rec.conditioning_24h != "verified":
            failures.append("CONDITIONING_24H_NOT_VERIFIED")
        if rec.camera_mode != "2cam_led_sync":
            failures.append("CAMERA_MODE_NOT_2CAM")

        if rec.is_valid:
            if rec.invalid_code is not None:
                failures.append("VALID_TRIAL_HAS_INVALID_CODE")
            valid_counts[rec.design_id][rec.specimen_id] += 1
        else:
            if rec.invalid_code not in ALLOWED_INVALID_TRIAL_CODES:
                failures.append(f"UNKNOWN_INVALID_CODE:{rec.invalid_code}")

    valid_specimens_by_design: dict[str, int] = {}
    for did in expected_design_ids:
        spec_map = valid_counts.get(did, {})
        qualifying = sum(1 for c in spec_map.values() if c >= required_k_valid)
        valid_specimens_by_design[did] = qualifying
        if qualifying < min_specimens:
            failures.append(f"INSUFFICIENT_SPECIMENS:{did}:{qualifying}<{min_specimens}")

    dedup_failures = tuple(dict.fromkeys(failures))
    return ProductionQCResult(
        passed=len(dedup_failures) == 0,
        valid_specimens_by_design=valid_specimens_by_design,
        failure_reasons=dedup_failures,
    )
