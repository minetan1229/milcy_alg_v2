"""Unit tests for Calibration-6 RCBD, fatigue/retirement, and production QC."""

from __future__ import annotations

import math

import pytest

from milcy.experiment.protocol_qc import (
    ExperimentProtocolError,
    SpecimenBaseline,
    SpecimenMeasurement,
    TrialLogEntry,
    evaluate_post_trim_inspection,
    evaluate_specimen_fatigue_and_retirement,
    generate_rcbd_subblocks,
    validate_production_qc,
)

CAL6_IDS = ("cal_01", "cal_02", "cal_03", "cal_04", "cal_05", "cal_06")
CAL6_SPLITS = {d: "calibration" for d in CAL6_IDS}


def test_generate_rcbd_subblocks_deterministic_and_bounded() -> None:
    s1 = generate_rcbd_subblocks(
        CAL6_IDS,
        splits_by_design=CAL6_SPLITS,
        n_specimens_per_design=8,
        k_valid=4,
        max_throws_per_subblock=24,
        seed=42,
    )
    s2 = generate_rcbd_subblocks(
        CAL6_IDS,
        splits_by_design=CAL6_SPLITS,
        n_specimens_per_design=8,
        k_valid=4,
        max_throws_per_subblock=24,
        seed=42,
    )
    assert s1 == s2
    assert len(s1) == 8
    for sb in s1:
        assert sb.planned_throws <= 24
        assert sb.max_duration_min == 30
        assert sb.rest_break_min == 10
        assert len({did for _, did in sb.items}) == 6


def test_generate_rcbd_rejects_held_out_pilot_n5_str_and_bool_seed() -> None:
    splits = {**CAL6_SPLITS, "sky_king": "held_out_readonly"}
    with pytest.raises(ExperimentProtocolError) as exc_info:
        generate_rcbd_subblocks((*CAL6_IDS, "sky_king"), splits_by_design=splits)
    assert exc_info.value.code == "HELD_OUT_OR_INVALID_SPLIT"

    with pytest.raises(ExperimentProtocolError) as exc_n:
        generate_rcbd_subblocks(
            CAL6_IDS, splits_by_design=CAL6_SPLITS, n_specimens_per_design=5
        )
    assert exc_n.value.code == "INSUFFICIENT_SPECIMENS"

    with pytest.raises(ExperimentProtocolError) as exc_str:
        generate_rcbd_subblocks("cal_01", splits_by_design=CAL6_SPLITS)
    assert exc_str.value.code == "INVALID_DESIGN_SEQUENCE"

    with pytest.raises(ExperimentProtocolError) as exc_seed:
        generate_rcbd_subblocks(CAL6_IDS, splits_by_design=CAL6_SPLITS, seed=True)
    assert exc_seed.value.code == "INVALID_SEED"


def test_post_trim_exact_decimal_boundaries_and_negative_rejection() -> None:
    # Exact 4.99 +/- 0.20 g boundaries (4.79 and 5.19) must pass without float drift
    for exact_mass in (4.79, 5.19):
        base = SpecimenBaseline(
            mass_g=exact_mass,
            scale_x_mm=99.5,
            scale_y_mm=100.5,
            duplex_reg_mm=1.0,
            baseline_te_diff_mm=-3.0,
        )
        assert evaluate_post_trim_inspection(base).accepted is True

    # Negative magnitude must fail closed
    neg_dup = SpecimenBaseline(
        mass_g=5.0,
        scale_x_mm=100.0,
        scale_y_mm=100.0,
        duplex_reg_mm=-0.1,
        baseline_te_diff_mm=0.0,
    )
    with pytest.raises(ExperimentProtocolError) as exc_neg:
        evaluate_post_trim_inspection(neg_dup)
    assert exc_neg.value.code == "NEGATIVE_MAGNITUDE"


def test_post_trim_inspection_and_relative_retirement() -> None:
    good_base = SpecimenBaseline(
        mass_g=5.02,
        scale_x_mm=100.2,
        scale_y_mm=99.8,
        duplex_reg_mm=0.6,
        baseline_te_diff_mm=2.5,
    )
    assert evaluate_post_trim_inspection(good_base).accepted is True

    bad_base = SpecimenBaseline(
        mass_g=5.30,
        scale_x_mm=100.8,
        scale_y_mm=100.0,
        duplex_reg_mm=1.2,
        baseline_te_diff_mm=3.5,
    )
    dec = evaluate_post_trim_inspection(bad_base)
    assert dec.accepted is False
    assert set(dec.rejection_reasons) == {
        "MASS_OUT_OF_TOLERANCE",
        "SCALE_X_OUT_OF_TOLERANCE",
        "DUPLEX_REG_EXCEEDS_1MM",
        "INITIAL_TE_DIFF_EXCEEDS_3MM",
    }

    ok_meas = SpecimenMeasurement(
        trim_throws=2,
        measured_throws=8,
        nose_crush_mm=2.0,
        te_diff_mm=4.5,  # exact delta = 2.0 <= 2.0, abs <= 5.0
        dihedral_asym_deg=5.0,
        crease_opening_mm=5.0,
    )
    assert evaluate_specimen_fatigue_and_retirement(good_base, ok_meas).retired is False

    # Exceeds total fatigue (11 > 10) and relative TE delta (2.1 > 2.0)
    bad_meas = SpecimenMeasurement(
        trim_throws=3,
        measured_throws=8,
        nose_crush_mm=2.1,
        te_diff_mm=4.6,
        dihedral_asym_deg=5.2,
        crease_opening_mm=5.5,
    )
    fdec = evaluate_specimen_fatigue_and_retirement(good_base, bad_meas)
    assert fdec.retired is True
    assert set(fdec.reasons) == {
        "TOTAL_FATIGUE_EXCEEDS_10",
        "NOSE_CRUSH_GT_2MM",
        "TE_DIFF_DELTA_GT_2MM",
        "DIHEDRAL_ASYM_GT_5DEG",
        "CREASE_OPENING_GT_5MM",
    }

    # Negative nose crush rejected
    with pytest.raises(ExperimentProtocolError) as exc_neg:
        evaluate_specimen_fatigue_and_retirement(
            good_base,
            SpecimenMeasurement(0, 1, -0.5, 2.5, 0.0, 0.0),
        )
    assert exc_neg.value.code == "NEGATIVE_MAGNITUDE"


def test_validate_production_qc_fatigue_retirement_and_immutability() -> None:
    records: list[TrialLogEntry] = []
    seq = 1
    for did in CAL6_IDS:
        for sp in range(8):
            for _ in range(4):
                records.append(
                    TrialLogEntry(
                        trial_seq=seq,
                        design_id=did,
                        split="calibration",
                        specimen_id=f"{did}_s{sp}",
                        dataset_tier="production",
                        conditioning_24h="verified",
                        camera_mode="2cam_led_sync",
                        is_valid=True,
                        session_id="sess_1",
                    )
                )
                seq += 1

    # Add an early-retired specimen (2 valid throws before damage_retired)
    for _ in range(2):
        records.append(
            TrialLogEntry(
                trial_seq=seq,
                design_id="cal_01",
                split="calibration",
                specimen_id="cal_01_early",
                dataset_tier="production",
                conditioning_24h="verified",
                camera_mode="2cam_led_sync",
                is_valid=True,
                session_id="sess_1",
            )
        )
        seq += 1
    records.append(
        TrialLogEntry(
            trial_seq=seq,
            design_id="cal_01",
            split="calibration",
            specimen_id="cal_01_early",
            dataset_tier="production",
            conditioning_24h="verified",
            camera_mode="2cam_led_sync",
            is_valid=False,
            invalid_code="damage_retired",
            session_id="sess_1",
        )
    )
    seq += 1

    qc = validate_production_qc(records, expected_design_ids=CAL6_IDS)
    assert qc.passed is True
    assert all(v == 8 for v in qc.valid_specimens_by_design.values())
    assert qc.retired_specimens_by_design["cal_01"] == 1
    assert qc.pre_retirement_valid_trials_by_design["cal_01"] == 2
    assert math.isclose(qc.damage_rate_by_design["cal_01"], 1.0 / 9.0, rel_tol=1e-9)

    # Result mappings must be immutable
    with pytest.raises(TypeError):
        qc.valid_specimens_by_design["cal_01"] = 99  # type: ignore[index]

    # Adding 5 invalid measured throws on cal_01_s0 (4 valid + 5 invalid = 9 > 8) fails
    over_fatigue = list(records)
    for _ in range(5):
        over_fatigue.append(
            TrialLogEntry(
                trial_seq=seq,
                design_id="cal_01",
                split="calibration",
                specimen_id="cal_01_s0",
                dataset_tier="production",
                conditioning_24h="verified",
                camera_mode="2cam_led_sync",
                is_valid=False,
                invalid_code="wall_ceiling_hit",
                session_id="sess_1",
            )
        )
        seq += 1
    qc_fat = validate_production_qc(over_fatigue, expected_design_ids=CAL6_IDS)
    assert qc_fat.passed is False
    assert "MEASURED_THROWS_EXCEEDS_8:cal_01_s0" in qc_fat.failure_reasons

    # Cross-design specimen reuse detected
    reuse = [
        *records,
        TrialLogEntry(
            trial_seq=len(records) + 1,
            design_id="cal_02",
            split="calibration",
            specimen_id="cal_01_s0",
            dataset_tier="production",
            conditioning_24h="verified",
            camera_mode="2cam_led_sync",
            is_valid=True,
        ),
    ]
    qc_reuse = validate_production_qc(reuse, expected_design_ids=CAL6_IDS)
    assert qc_reuse.passed is False
    assert "CROSS_DESIGN_SPECIMEN_REUSE:cal_01_s0" in qc_reuse.failure_reasons

    # bool trial_seq rejected as non-contiguous
    qc_bool = validate_production_qc(
        [
            TrialLogEntry(
                trial_seq=True,  # type: ignore[arg-type]
                design_id="cal_01",
                split="calibration",
                specimen_id="cal_01_s0",
                dataset_tier="production",
                conditioning_24h="verified",
                camera_mode="2cam_led_sync",
                is_valid=True,
            )
        ],
        expected_design_ids=("cal_01",),
        min_specimens=1,
        required_k_valid=1,
    )
    assert qc_bool.passed is False
    assert "NON_CONTIGUOUS_TRIAL_SEQ" in qc_bool.failure_reasons

    # Held-out Sky King contamination raises fail-closed
    bad_records = [
        *records,
        TrialLogEntry(
            trial_seq=len(records) + 1,
            design_id="sky_king",
            split="held_out_readonly",
            specimen_id="sk_s0",
            dataset_tier="production",
            conditioning_24h="verified",
            camera_mode="2cam_led_sync",
            is_valid=True,
        ),
    ]
    with pytest.raises(ExperimentProtocolError) as exc_info:
        validate_production_qc(bad_records, expected_design_ids=CAL6_IDS)
    assert exc_info.value.code == "HELD_OUT_CONTAMINATION"
