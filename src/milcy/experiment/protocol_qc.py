"""One-person Calibration-6 RCBD scheduler, fatigue/retirement checker, and QC gates.

Implements docs/基本設計/03 Section 4.1 (REQ-EXP-001..004, ADR-4):
- Strict separation of Calibration-6 (``split == "calibration"``) from Held-Out
  Sky King (``split == "held_out_readonly"``); any held-out design in RCBD or
  production Calibration-6 QC is rejected fail-closed.
- Deterministic RCBD block scheduling partitioned into 1-person non-HVAC
  sub-blocks (<= 20..24 throws, 30 min cap, 10 min rest break).
- Exact Decimal boundary checks for post-trim re-inspection (``mass 4.99 +/- 0.20 g``,
  ``scale 100.0 +/- 0.5 mm``, ``duplex <= 1.0 mm``, ``initial TE diff <= 3.0 mm``)
  and non-negative validation on physical magnitude measurements.
- Fatigue caps (``trim_throws <= 3``, ``measured_throws <= 8`` including invalid
  throws, ``trim + measured <= 10``) and post-trim relative retirement rules.
- Append-only zero-gap trial log and production QC gate preserving pre-retirement
  valid trials, damage rates, and readonly result mappings.
"""

from __future__ import annotations

import math
import random
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from types import MappingProxyType

MIN_PRODUCTION_SPECIMENS = 8
REQUIRED_K_VALID = 4
MAX_TRIM_THROWS = 3
MAX_MEASURED_THROWS = 8
MAX_TOTAL_FATIGUE_THROWS = 10
MAX_THROWS_PER_SUBBLOCK = 24
MAX_SUBBLOCK_DURATION_MIN = 30
SUBBLOCK_REST_BREAK_MIN = 10

NOMINAL_MASS_G = Decimal("4.99")
MASS_TOL_G = Decimal("0.20")
NOMINAL_SCALE_MM = Decimal("100.0")
SCALE_TOL_MM = Decimal("0.5")
MAX_DUPLEX_REG_MM = Decimal("1.0")
MAX_INITIAL_TE_DIFF_MM = Decimal("3.0")

MAX_NOSE_CRUSH_MM = Decimal("2.0")
MAX_TE_DIFF_DELTA_MM = Decimal("2.0")
MAX_TE_DIFF_ABS_MM = Decimal("5.0")
MAX_DIHEDRAL_ASYM_DEG = Decimal("5.0")
MAX_CREASE_OPENING_MM = Decimal("5.0")

ALLOWED_INVALID_TRIAL_CODES = frozenset(
    {
        "wall_ceiling_hit",
        "bad_release",
        "video_missing",
        "sync_error",
        "damage_retired",
    }
)
ALLOWED_THROW_PHASES = frozenset({"trim", "measured"})


class ExperimentProtocolError(ValueError):
    """Fail-closed violation of REQ-EXP-001..004 experiment protocol."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(f"[{code}] {message}")


def _to_exact_decimal(
    value: object, name: str, *, non_negative: bool = False
) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ExperimentProtocolError(
            "INVALID_NUMBER", f"{name} must be a finite number, got {value!r}"
        )
    if isinstance(value, float) and not math.isfinite(value):
        raise ExperimentProtocolError(
            "NON_FINITE_NUMBER", f"{name} must be finite, got {value!r}"
        )
    dec = value if isinstance(value, Decimal) else Decimal(str(value))
    if not dec.is_finite():
        raise ExperimentProtocolError(
            "NON_FINITE_NUMBER", f"{name} must be finite, got {value!r}"
        )
    if non_negative and dec < 0:
        raise ExperimentProtocolError(
            "NEGATIVE_MAGNITUDE", f"{name} must be >= 0, got {value!r}"
        )
    return dec


def _check_nonneg_int(value: object, name: str, *, min_val: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < min_val:
        raise ExperimentProtocolError(
            "INVALID_INT", f"{name} must be int >= {min_val}, got {value!r}"
        )
    return value


def _validate_design_id_sequence(
    design_ids: Sequence[str], name: str
) -> tuple[str, ...]:
    if isinstance(design_ids, (str, bytes)):
        raise ExperimentProtocolError(
            "INVALID_DESIGN_SEQUENCE", f"{name} must be a sequence of design IDs"
        )
    items = tuple(design_ids)
    if not items:
        raise ExperimentProtocolError("EMPTY_DESIGNS", f"{name} must be non-empty")
    for did in items:
        if not isinstance(did, str) or not did.strip():
            raise ExperimentProtocolError(
                "INVALID_DESIGN_ID", f"{name} contains invalid design_id={did!r}"
            )
    if len(set(items)) != len(items):
        raise ExperimentProtocolError(
            "DUPLICATE_DESIGN_ID", f"{name} must not contain duplicates"
        )
    return items


@dataclass(frozen=True)
class RCBDSubBlock:
    """One non-HVAC 1-person session sub-block (<= 24 planned throws / 30 min)."""

    subblock_index: int
    items: tuple[tuple[int, str], ...]
    planned_throws: int
    max_duration_min: int = MAX_SUBBLOCK_DURATION_MIN
    rest_break_min: int = SUBBLOCK_REST_BREAK_MIN


def generate_rcbd_subblocks(
    design_ids: Sequence[str],
    *,
    splits_by_design: Mapping[str, str],
    n_specimens_per_design: int = MIN_PRODUCTION_SPECIMENS,
    k_valid: int = REQUIRED_K_VALID,
    max_throws_per_subblock: int = MAX_THROWS_PER_SUBBLOCK,
    seed: int = 20261225,
) -> tuple[RCBDSubBlock, ...]:
    """Generate deterministic RCBD blocks split into 1-person non-HVAC sub-blocks."""
    clean_ids = _validate_design_id_sequence(design_ids, "design_ids")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ExperimentProtocolError("INVALID_SEED", f"seed must be int, got {seed!r}")

    for did in clean_ids:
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
    k_val = _check_nonneg_int(k_valid, "k_valid", min_val=1)
    max_throws = _check_nonneg_int(max_throws_per_subblock, "max_throws_per_subblock")
    if max_throws < k_val or max_throws > MAX_THROWS_PER_SUBBLOCK:
        raise ExperimentProtocolError(
            "INVALID_SUBBLOCK_CAP",
            f"max_throws_per_subblock must be in [{k_val}, "
            f"{MAX_THROWS_PER_SUBBLOCK}], got {max_throws}",
        )

    rng = random.Random(seed)
    ordered_pairs: list[tuple[int, str]] = []
    base = list(clean_ids)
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
    """Check post-trim re-inspection limits with exact Decimal boundary comparison."""
    mass = _to_exact_decimal(baseline.mass_g, "mass_g", non_negative=True)
    sx = _to_exact_decimal(baseline.scale_x_mm, "scale_x_mm", non_negative=True)
    sy = _to_exact_decimal(baseline.scale_y_mm, "scale_y_mm", non_negative=True)
    dup = _to_exact_decimal(baseline.duplex_reg_mm, "duplex_reg_mm", non_negative=True)
    te = _to_exact_decimal(baseline.baseline_te_diff_mm, "baseline_te_diff_mm")

    reasons: list[str] = []
    if abs(mass - NOMINAL_MASS_G) > MASS_TOL_G:
        reasons.append("MASS_OUT_OF_TOLERANCE")
    if abs(sx - NOMINAL_SCALE_MM) > SCALE_TOL_MM:
        reasons.append("SCALE_X_OUT_OF_TOLERANCE")
    if abs(sy - NOMINAL_SCALE_MM) > SCALE_TOL_MM:
        reasons.append("SCALE_Y_OUT_OF_TOLERANCE")
    if dup > MAX_DUPLEX_REG_MM:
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
    nose = _to_exact_decimal(
        measurement.nose_crush_mm, "nose_crush_mm", non_negative=True
    )
    te = _to_exact_decimal(measurement.te_diff_mm, "te_diff_mm")
    base_te = _to_exact_decimal(baseline.baseline_te_diff_mm, "baseline_te_diff_mm")
    dih = _to_exact_decimal(measurement.dihedral_asym_deg, "dihedral_asym_deg")
    crease = _to_exact_decimal(
        measurement.crease_opening_mm, "crease_opening_mm", non_negative=True
    )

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
    throw_phase: str = "measured"
    session_id: str | None = None
    replaces_specimen_id: str | None = None


@dataclass(frozen=True)
class ProductionQCResult:
    """Immutable Calibration-6 production QC verdict with damage/retirement stats."""

    passed: bool
    valid_specimens_by_design: Mapping[str, int]
    retired_specimens_by_design: Mapping[str, int]
    pre_retirement_valid_trials_by_design: Mapping[str, int]
    damage_rate_by_design: Mapping[str, float]
    failure_reasons: tuple[str, ...]

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "valid_specimens_by_design",
            MappingProxyType(dict(self.valid_specimens_by_design)),
        )
        object.__setattr__(
            self,
            "retired_specimens_by_design",
            MappingProxyType(dict(self.retired_specimens_by_design)),
        )
        object.__setattr__(
            self,
            "pre_retirement_valid_trials_by_design",
            MappingProxyType(dict(self.pre_retirement_valid_trials_by_design)),
        )
        object.__setattr__(
            self,
            "damage_rate_by_design",
            MappingProxyType(dict(self.damage_rate_by_design)),
        )


def validate_production_qc(
    records: Sequence[TrialLogEntry],
    *,
    expected_design_ids: Sequence[str],
    min_specimens: int = MIN_PRODUCTION_SPECIMENS,
    required_k_valid: int = REQUIRED_K_VALID,
) -> ProductionQCResult:
    """Verify zero-gap append-only trial log and Calibration-6 production QC gates."""
    expected_ids = _validate_design_id_sequence(
        expected_design_ids, "expected_design_ids"
    )
    min_spec = _check_nonneg_int(min_specimens, "min_specimens", min_val=1)
    req_k = _check_nonneg_int(required_k_valid, "required_k_valid", min_val=1)
    expected_set = set(expected_ids)

    zeros_i = {d: 0 for d in expected_ids}
    zeros_f = {d: 0.0 for d in expected_ids}
    if not records:
        return ProductionQCResult(
            passed=False,
            valid_specimens_by_design=zeros_i,
            retired_specimens_by_design=zeros_i,
            pre_retirement_valid_trials_by_design=zeros_i,
            damage_rate_by_design=zeros_f,
            failure_reasons=("EMPTY_TRIAL_LOG",),
        )

    failures: dict[str, None] = {}
    valid_counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    trim_counts: dict[str, int] = defaultdict(int)
    measured_counts: dict[str, int] = defaultdict(int)
    specimen_owner: dict[str, str] = {}
    specimens_by_design: dict[str, set[str]] = defaultdict(set)
    retired_by_design: dict[str, set[str]] = defaultdict(set)
    specimen_session: dict[str, str] = {}

    for expected_seq, rec in enumerate(records, start=1):
        if isinstance(rec.trial_seq, bool) or rec.trial_seq != expected_seq:
            failures["NON_CONTIGUOUS_TRIAL_SEQ"] = None
        if not isinstance(rec.is_valid, bool):
            raise ExperimentProtocolError(
                "INVALID_BOOL", f"is_valid must be bool, got {rec.is_valid!r}"
            )
        if not isinstance(rec.specimen_id, str) or not rec.specimen_id.strip():
            raise ExperimentProtocolError(
                "INVALID_SPECIMEN_ID",
                f"specimen_id must be non-empty string, got {rec.specimen_id!r}",
            )
        if rec.split != "calibration":
            raise ExperimentProtocolError(
                "HELD_OUT_CONTAMINATION",
                f"trial_seq={rec.trial_seq} has split={rec.split!r}; "
                "held_out_readonly is forbidden in Calibration-6 QC",
            )
        if rec.throw_phase not in ALLOWED_THROW_PHASES:
            failures[f"UNKNOWN_THROW_PHASE:{rec.throw_phase}"] = None

        prev_owner = specimen_owner.get(rec.specimen_id)
        if prev_owner is not None and prev_owner != rec.design_id:
            failures[f"CROSS_DESIGN_SPECIMEN_REUSE:{rec.specimen_id}"] = None
        specimen_owner[rec.specimen_id] = rec.design_id
        specimens_by_design[rec.design_id].add(rec.specimen_id)

        if rec.session_id is not None:
            specimen_session[rec.specimen_id] = rec.session_id
        if rec.replaces_specimen_id is not None:
            old_sess = specimen_session.get(rec.replaces_specimen_id)
            if old_sess is not None and rec.session_id == old_sess:
                failures[f"REPLACEMENT_SAME_SESSION:{rec.specimen_id}"] = None

        row_ok = True
        if rec.design_id not in expected_set:
            failures[f"UNEXPECTED_DESIGN:{rec.design_id}"] = None
            row_ok = False
        if rec.dataset_tier != "production":
            failures["NON_PRODUCTION_TIER_IN_CAL001"] = None
            row_ok = False
        if rec.conditioning_24h != "verified":
            failures["CONDITIONING_24H_NOT_VERIFIED"] = None
            row_ok = False
        if rec.camera_mode != "2cam_led_sync":
            failures["CAMERA_MODE_NOT_2CAM"] = None
            row_ok = False

        if rec.throw_phase == "trim":
            trim_counts[rec.specimen_id] += 1
        elif rec.throw_phase == "measured":
            measured_counts[rec.specimen_id] += 1

        if rec.is_valid:
            if rec.invalid_code is not None:
                failures["VALID_TRIAL_HAS_INVALID_CODE"] = None
            elif row_ok and rec.throw_phase == "measured":
                valid_counts[rec.design_id][rec.specimen_id] += 1
        elif rec.invalid_code not in ALLOWED_INVALID_TRIAL_CODES:
            failures[f"UNKNOWN_INVALID_CODE:{rec.invalid_code}"] = None
        elif rec.invalid_code == "damage_retired":
            retired_by_design[rec.design_id].add(rec.specimen_id)

    for sp_id in specimen_owner:
        t_n = trim_counts[sp_id]
        m_n = measured_counts[sp_id]
        if t_n > MAX_TRIM_THROWS:
            failures[f"TRIM_THROWS_EXCEEDS_3:{sp_id}"] = None
        if m_n > MAX_MEASURED_THROWS:
            failures[f"MEASURED_THROWS_EXCEEDS_8:{sp_id}"] = None
        if t_n + m_n > MAX_TOTAL_FATIGUE_THROWS:
            failures[f"TOTAL_FATIGUE_EXCEEDS_10:{sp_id}"] = None

    valid_spec_by_design: dict[str, int] = {}
    retired_spec_by_design: dict[str, int] = {}
    pre_retire_valid_by_design: dict[str, int] = {}
    damage_rate_by_design: dict[str, float] = {}

    for did in expected_ids:
        spec_map = valid_counts.get(did, {})
        qualifying = sum(1 for c in spec_map.values() if c >= req_k)
        valid_spec_by_design[did] = qualifying
        retired_set = retired_by_design.get(did, set())
        retired_spec_by_design[did] = len(retired_set)
        pre_retire_valid_by_design[did] = sum(
            spec_map.get(sp, 0) for sp in retired_set
        )
        total_sp = len(specimens_by_design.get(did, set()))
        damage_rate_by_design[did] = (
            len(retired_set) / total_sp if total_sp > 0 else 0.0
        )
        if qualifying < min_spec:
            failures[f"INSUFFICIENT_SPECIMENS:{did}:{qualifying}<{min_spec}"] = None

    return ProductionQCResult(
        passed=len(failures) == 0,
        valid_specimens_by_design=valid_spec_by_design,
        retired_specimens_by_design=retired_spec_by_design,
        pre_retirement_valid_trials_by_design=pre_retire_valid_by_design,
        damage_rate_by_design=damage_rate_by_design,
        failure_reasons=tuple(failures.keys()),
    )
