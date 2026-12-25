"""Unit tests for Calibration-6 RCBD, fatigue/retirement, and production QC."""

from __future__ import annotations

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
    assert len(s1) == 8  # 6 designs * 4 throws = 24 throws per block
    for sb in s1:
        assert sb.planned_throws <= 24
        assert len({did for _, did in sb.items}) == 6


def test_generate_rcbd_rejects_held_out_and_pilot_n5() -> None:
    splits = {**CAL6_SPLITS, "sky_king": "held_out_readonly"}
    with pytest.raises(ExperimentProtocolError) as exc_info:
        generate_rcbd_subblocks((*CAL6_IDS, "sky_king"), splits_by_design=splits)
    assert exc_info.value.code == "HELD_OUT_OR_INVALID_SPLIT"

    with pytest.raises(ExperimentProtocolError) as exc_n:
        generate_rcbd_subblocks(
            CAL6_IDS, splits_by_design=CAL6_SPLITS, n_specimens_per_design=5
        )
    assert exc_n.value.code == "INSUFFICIENT_SPECIMENS"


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

    # Within fatigue & relative retirement bounds
    ok_meas = SpecimenMeasurement(
        trim_throws=2,
        measured_throws=8,
        nose_crush_mm=1.8,
        te_diff_mm=4.4,  # delta = 1.9 <= 2.0, abs <= 5.0
        dihedral_asym_deg=4.5,
        crease_opening_mm=4.0,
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


def test_validate_production_qc_passes_and_catches_gaps_and_held_out() -> None:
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
                    )
                )
                seq += 1
    # Append one valid invalid-trial code entry (zero-gap audit trail)
    records.append(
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
        )
    )
    qc = validate_production_qc(records, expected_design_ids=CAL6_IDS)
    assert qc.passed is True
    assert all(v == 8 for v in qc.valid_specimens_by_design.values())

    # Removing an entry creates a sequence gap
    qc_gap = validate_production_qc(records[1:], expected_design_ids=CAL6_IDS)
    assert qc_gap.passed is False
    assert "NON_CONTIGUOUS_TRIAL_SEQ" in qc_gap.failure_reasons

    # Held-out Sky King contamination raises fail-closed
    bad_records = [
        *records,
        TrialLogEntry(
            trial_seq=seq + 1,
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
