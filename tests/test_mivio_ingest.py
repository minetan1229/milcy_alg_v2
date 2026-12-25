"""Tests for T-14 mivio Tier 4 ingestion, 2D OLS kinematics, and Phase 1A ledger."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from milcy.contracts.ids import generate_random_id
from milcy.contracts.mivio import MivioValidationError
from milcy.ingest import (
    DuplicateTrialError,
    ManifestVerificationError,
    VideoHashMismatchError,
    compute_2d_initial_kinematics,
    ingest_mivio_clip,
    verify_data_root,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def _make_synthetic_clip(
    staging_root: Path,
    *,
    dataset_tier: str = "smoke",
    conditioning_24h: str = "omitted",
    camera_mode: str = "1cam",
    camera_id: str = "cam1",
    flight_trial_id: str | None = None,
    is_cfr: bool = True,
    jitter_ms: float = 0.1,
    n_frames: int = 30,
    t0_frame: int = 2,
    t1_frame: int = 25,
    u0: float = 100.0,
    v0: float = 200.0,
    vu: float = 400.0,
    vv: float = -50.0,
    au: float = -200.0,
    av: float = 980.0,
    occlude_frames: set[int] | None = None,
    video_bytes: bytes | None = None,
    video_ext: str = ".mp4",
) -> tuple[str, str, str | None, str]:
    tid = flight_trial_id or generate_random_id()
    occlude_set = occlude_frames or set()
    dt_ns = 16_666_667  # ~60 fps
    t0_pts = 1_000_000_000 + t0_frame * dt_ns
    t1_pts = 1_000_000_000 + t1_frame * dt_ns
    flight_time_s = (t1_pts - t0_pts) * 1e-9

    vid_sha = (
        hashlib.sha256(video_bytes).hexdigest()
        if video_bytes is not None
        else "a" * 64
    )
    led_sub = 1.25 if camera_mode == "2cam_led_sync" else None
    led_pts = 1_000_000_000 if camera_mode == "2cam_led_sync" else None

    sidecar: dict[str, Any] = {
        "schema_version": "1.0",
        "flight_trial_id": tid,
        "camera_id": camera_id,
        "dataset_tier": dataset_tier,
        "conditioning_24h": conditioning_24h,
        "camera_mode": camera_mode,
        "pixel_origin": "top_left_center_0.0",
        "avg_frame_rate_num": 60,
        "avg_frame_rate_den": 1,
        "shutter_speed_den": 500,
        "is_cfr": is_cfr,
        "pts_delta_jitter_ms": jitter_ms,
        "dropped_frames": 0,
        "led_sync_subframe": led_sub,
        "led_sync_pts_ns": led_pts,
        "pts_to_monotonic_anchor": {
            "pts_ns": 1_000_000_000,
            "monotonic_ns": 5_000_000_000,
            "captured_at_utc": "2026-12-25T12:00:00Z",
        },
        "t0_frame": t0_frame,
        "t1_frame": t1_frame,
        "flight_time_s": flight_time_s,
        "video_sha256": vid_sha,
    }

    lines = ["frame_idx\tpts_ns\tlandmark_id\tu_px\tv_px\tconfidence\toccluded"]
    for f in range(n_frames):
        pts = 1_000_000_000 + f * dt_ns
        tau = (pts - t0_pts) * 1e-9
        if f in occlude_set:
            lines.append(f"{f}\t{pts}\tcg\t\t\t0.0\t1")
        else:
            u = u0 + vu * tau + 0.5 * au * tau * tau
            v = v0 + vv * tau + 0.5 * av * tau * tau
            lines.append(f"{f}\t{pts}\tcg\t{u:.6f}\t{v:.6f}\t0.98\t0")

    sidecar_rel = f"{tid}_{camera_id}_sidecar.json"
    tsv_rel = f"{tid}_{camera_id}_track.tsv"
    staging_root.mkdir(parents=True, exist_ok=True)
    (staging_root / sidecar_rel).write_text(
        json.dumps(sidecar, indent=2) + "\n", encoding="utf-8"
    )
    (staging_root / tsv_rel).write_text("\n".join(lines) + "\n", encoding="utf-8")

    video_rel: str | None = None
    if video_bytes is not None:
        video_rel = f"{tid}_{camera_id}{video_ext}"
        (staging_root / video_rel).write_bytes(video_bytes)

    return sidecar_rel, tsv_rel, video_rel, tid


def test_ingest_smoke_clip_and_verify_manifest(tmp_path: Path) -> None:
    staging = tmp_path / "staging"
    data_root = tmp_path / "data_root"
    sc_rel, tsv_rel, _, tid = _make_synthetic_clip(
        staging,
        dataset_tier="smoke",
        u0=120.0,
        v0=240.0,
        vu=500.0,
        vv=-100.0,
        au=-300.0,
        av=980.0,
    )

    res = ingest_mivio_clip(
        data_root=data_root,
        staging_root=staging,
        sidecar_rel_path=sc_rel,
        tsv_rel_path=tsv_rel,
        target_tier="smoke",
        px_per_m=100.0,
    )

    assert res.status == "ingested"
    assert res.flight_trial_id == tid
    assert res.dataset_tier == "smoke"
    assert res.commit_seq == 1
    assert res.ledger_rel_path == "smoke/ledger/trials/seg_000001.jsonl"
    assert res.manifest_core_sha256 is not None
    assert res.manifest_media_sha256 is None
    assert res.kinematics_2d is not None
    assert res.kinematics_2d.n_points >= 12
    assert res.kinematics_2d.u0_px == pytest.approx(120.0, abs=1e-4)
    assert res.kinematics_2d.vu_px_s == pytest.approx(500.0, abs=1e-3)
    assert res.kinematics_2d.au_px_s2 == pytest.approx(-300.0, abs=1e-2)
    assert res.kinematics_2d.a_x_mps2 == pytest.approx(-3.0, abs=1e-4)
    assert res.kinematics_2d.a_y_mps2 == pytest.approx(9.8, abs=1e-4)

    # Production area must remain completely untouched
    assert not (data_root / "manifest_core.json").exists()
    assert not (data_root / "ledger").exists()

    ver = verify_data_root(data_root, smoke=True)
    assert ver["verified"] is True
    assert ver["verified_core_entries"] == 3


def test_sequential_multi_clip_commits_and_sealed_segment_rollover(
    tmp_path: Path,
) -> None:
    staging = tmp_path / "staging"
    data_root = tmp_path / "data_root"

    sc1, tsv1, _, _ = _make_synthetic_clip(staging, dataset_tier="smoke")
    res1 = ingest_mivio_clip(
        data_root=data_root,
        staging_root=staging,
        sidecar_rel_path=sc1,
        tsv_rel_path=tsv1,
        target_tier="smoke",
    )
    assert res1.commit_seq == 1
    assert res1.ledger_rel_path == "smoke/ledger/trials/seg_000001.jsonl"

    sc2, tsv2, _, _ = _make_synthetic_clip(staging, dataset_tier="smoke")
    res2 = ingest_mivio_clip(
        data_root=data_root,
        staging_root=staging,
        sidecar_rel_path=sc2,
        tsv_rel_path=tsv2,
        target_tier="smoke",
    )
    assert res2.commit_seq == 2
    assert res2.ledger_rel_path == "smoke/ledger/trials/seg_000001.jsonl"

    core = json.loads((data_root / "smoke/manifest_core.json").read_text("utf-8"))
    assert core["manifest_seq"] == 2
    seg1_entry = next(
        e
        for e in core["entries"]
        if e["rel_path"] == "smoke/ledger/trials/seg_000001.jsonl"
    )
    assert seg1_entry["min_commit_seq"] == 1
    assert seg1_entry["max_commit_seq"] == 2
    assert seg1_entry["record_count"] == 2
    assert seg1_entry["sealed"] is False

    # Seal seg_000001.jsonl (0444) -> next append must roll over to seg_000002.jsonl
    os.chmod(data_root / "smoke/ledger/trials/seg_000001.jsonl", 0o444)
    sc3, tsv3, _, _ = _make_synthetic_clip(staging, dataset_tier="smoke")
    res3 = ingest_mivio_clip(
        data_root=data_root,
        staging_root=staging,
        sidecar_rel_path=sc3,
        tsv_rel_path=tsv3,
        target_tier="smoke",
    )
    assert res3.commit_seq == 3
    assert res3.ledger_rel_path == "smoke/ledger/trials/seg_000002.jsonl"

    core3 = json.loads((data_root / "smoke/manifest_core.json").read_text("utf-8"))
    seg1_after = next(
        e
        for e in core3["entries"]
        if e["rel_path"] == "smoke/ledger/trials/seg_000001.jsonl"
    )
    assert seg1_after["sealed"] is True
    assert verify_data_root(data_root, smoke=True)["verified"] is True


def test_ingest_production_clip_with_video_and_independent_smoke_seq(
    tmp_path: Path,
) -> None:
    staging = tmp_path / "staging"
    data_root = tmp_path / "data_root"
    video_data = b"fake-mp4-header-and-frames-for-t14-test"

    sc_prod, tsv_prod, vid_prod, _ = _make_synthetic_clip(
        staging,
        dataset_tier="production",
        conditioning_24h="verified",
        camera_mode="2cam_led_sync",
        video_bytes=video_data,
        video_ext=".mkv",
    )
    res_prod = ingest_mivio_clip(
        data_root=data_root,
        staging_root=staging,
        sidecar_rel_path=sc_prod,
        tsv_rel_path=tsv_prod,
        video_rel_path=vid_prod,
        target_tier="production",
        require_cal001=True,
    )
    assert res_prod.status == "ingested"
    assert res_prod.commit_seq == 1
    assert res_prod.video_rel_path is not None
    assert res_prod.video_rel_path.endswith(".mkv")
    assert res_prod.manifest_media_sha256 is not None

    # Smoke namespace has independent commit_seq starting at 1
    sc_smoke, tsv_smoke, _, _ = _make_synthetic_clip(staging, dataset_tier="smoke")
    res_smoke = ingest_mivio_clip(
        data_root=data_root,
        staging_root=staging,
        sidecar_rel_path=sc_smoke,
        tsv_rel_path=tsv_smoke,
        target_tier="smoke",
    )
    assert res_smoke.status == "ingested"
    assert res_smoke.commit_seq == 1

    ver_prod = verify_data_root(data_root, smoke=False)
    assert ver_prod["verified"] is True
    assert ver_prod["verified_media_entries"] == 1

    ver_smoke = verify_data_root(data_root, smoke=True)
    assert ver_smoke["verified"] is True
    assert ver_smoke["verified_media_entries"] == 0

    with pytest.raises(DuplicateTrialError):
        ingest_mivio_clip(
            data_root=data_root,
            staging_root=staging,
            sidecar_rel_path=sc_prod,
            tsv_rel_path=tsv_prod,
            target_tier="production",
        )


def test_tier_mismatch_video_ext_symlink_and_bad_params_fail_closed(
    tmp_path: Path,
) -> None:
    staging = tmp_path / "staging"
    data_root = tmp_path / "data_root"

    sc_rel, tsv_rel, _, _ = _make_synthetic_clip(staging, dataset_tier="smoke")
    with pytest.raises(MivioValidationError) as exc_info:
        ingest_mivio_clip(
            data_root=data_root,
            staging_root=staging,
            sidecar_rel_path=sc_rel,
            tsv_rel_path=tsv_rel,
            target_tier="production",
        )
    assert exc_info.value.code == "SMOKE_ISOLATION_MISMATCH"

    # min_confidence=nan must fail closed with ValueError (never write quarantine)
    with pytest.raises(ValueError, match="min_confidence"):
        ingest_mivio_clip(
            data_root=data_root,
            staging_root=staging,
            sidecar_rel_path=sc_rel,
            tsv_rel_path=tsv_rel,
            target_tier="smoke",
            min_confidence=float("nan"),
        )
    assert not (data_root / "smoke/quarantine").exists()

    # Symlinked staging_root must be rejected fail-closed
    sym_staging = tmp_path / "sym_staging"
    sym_staging.symlink_to(staging)
    with pytest.raises(ValueError, match="symlink"):
        ingest_mivio_clip(
            data_root=data_root,
            staging_root=sym_staging,
            sidecar_rel_path=sc_rel,
            tsv_rel_path=tsv_rel,
            target_tier="smoke",
        )

    # Disallowed video extension (.sh) must be rejected fail-closed
    sc_sh, tsv_sh, vid_sh, _ = _make_synthetic_clip(
        staging, dataset_tier="smoke", video_bytes=b"#!/bin/sh", video_ext=".sh"
    )
    with pytest.raises(ValueError, match="video extension"):
        ingest_mivio_clip(
            data_root=data_root,
            staging_root=staging,
            sidecar_rel_path=sc_sh,
            tsv_rel_path=tsv_sh,
            video_rel_path=vid_sh,
            target_tier="smoke",
        )

    # Tampered video bytes vs sidecar.video_sha256
    sc2, tsv2, vid2, _ = _make_synthetic_clip(
        staging, dataset_tier="smoke", video_bytes=b"original-video"
    )
    assert vid2 is not None
    (staging / vid2).write_bytes(b"tampered-video")
    with pytest.raises(VideoHashMismatchError):
        ingest_mivio_clip(
            data_root=data_root,
            staging_root=staging,
            sidecar_rel_path=sc2,
            tsv_rel_path=tsv2,
            video_rel_path=vid2,
            target_tier="smoke",
        )


def test_quarantine_routing_does_not_pollute_trials_ledger(tmp_path: Path) -> None:
    staging = tmp_path / "staging"
    data_root = tmp_path / "data_root"

    sc_vfr, tsv_vfr, _, _ = _make_synthetic_clip(
        staging, dataset_tier="smoke", is_cfr=False
    )
    res_vfr = ingest_mivio_clip(
        data_root=data_root,
        staging_root=staging,
        sidecar_rel_path=sc_vfr,
        tsv_rel_path=tsv_vfr,
        target_tier="smoke",
    )
    assert res_vfr.status == "quarantined"
    assert "QUARANTINE_VFR_JITTER" in res_vfr.quarantine_reasons
    assert res_vfr.quarantine_rel_path is not None
    assert (data_root / res_vfr.quarantine_rel_path).exists()
    assert not (data_root / "smoke/ledger/trials/seg_000001.jsonl").exists()

    sc_acc, tsv_acc, _, _ = _make_synthetic_clip(
        staging, dataset_tier="smoke", au=8000.0
    )
    res_acc = ingest_mivio_clip(
        data_root=data_root,
        staging_root=staging,
        sidecar_rel_path=sc_acc,
        tsv_rel_path=tsv_acc,
        target_tier="smoke",
        px_per_m=100.0,
    )
    assert res_acc.status == "quarantined"
    assert "ACCEL_X_EXCEEDS_50_MPS2" in res_acc.quarantine_reasons
    assert not (data_root / "smoke/ledger/trials/seg_000001.jsonl").exists()


def test_verify_data_root_detects_tampering_extra_files_and_symlinks(
    tmp_path: Path,
) -> None:
    staging = tmp_path / "staging"
    data_root = tmp_path / "data_root"
    sc_rel, tsv_rel, _, _ = _make_synthetic_clip(staging, dataset_tier="smoke")
    res = ingest_mivio_clip(
        data_root=data_root,
        staging_root=staging,
        sidecar_rel_path=sc_rel,
        tsv_rel_path=tsv_rel,
        target_tier="smoke",
    )
    assert res.ledger_rel_path is not None

    # Symlinked data_root rejected
    sym_root = tmp_path / "sym_data_root"
    sym_root.symlink_to(data_root)
    with pytest.raises(ManifestVerificationError, match="symlink"):
        verify_data_root(sym_root, smoke=True)

    # Extra unmanifested artifact rejected
    extra_art = data_root / "smoke/artifacts/rogue.json"
    extra_art.write_text("{}\n", encoding="utf-8")
    with pytest.raises(ManifestVerificationError, match="unmanifested"):
        verify_data_root(data_root, smoke=True)
    extra_art.unlink()

    # Orphan manifest_media.json rejected
    orphan_media = data_root / "smoke/manifest_media.json"
    orphan_media.write_text('{"schema_version":"1.0","entries":[]}\n', encoding="utf-8")
    with pytest.raises(ManifestVerificationError, match="orphan"):
        verify_data_root(data_root, smoke=True)
    orphan_media.unlink()

    # Corrupt 1 byte in ledger JSONL
    ledger_file = data_root / res.ledger_rel_path
    orig = ledger_file.read_bytes()
    ledger_file.write_bytes(orig + b" ")
    with pytest.raises(ManifestVerificationError):
        verify_data_root(data_root, smoke=True)


def test_2d_kinematics_edge_cases() -> None:
    # 1. Only 2 valid points -> INSUFFICIENT_OLS_POINTS
    rows_2 = [
        {
            "frame_idx": 0,
            "pts_ns": 1_000_000_000,
            "landmark_id": "cg",
            "u_px": 0.0,
            "v_px": 0.0,
            "confidence": 0.9,
            "occluded": 0,
        },
        {
            "frame_idx": 1,
            "pts_ns": 1_016_666_667,
            "landmark_id": "cg",
            "u_px": 10.0,
            "v_px": 5.0,
            "confidence": 0.9,
            "occluded": 0,
        },
    ]
    res2 = compute_2d_initial_kinematics(rows_2, t0_frame=0, t1_frame=1)
    assert res2.is_quarantined
    assert "INSUFFICIENT_OLS_POINTS" in res2.quarantine_reasons

    # 2. Exactly 3 valid points -> succeeds with LOW_OLS_POINT_COUNT_3 warning
    rows_3 = [
        *rows_2,
        {
            "frame_idx": 2,
            "pts_ns": 1_033_333_334,
            "landmark_id": "cg",
            "u_px": 22.0,
            "v_px": 12.0,
            "confidence": 0.9,
            "occluded": 0,
        },
    ]
    res3 = compute_2d_initial_kinematics(rows_3, t0_frame=0, t1_frame=2)
    assert not res3.is_quarantined
    assert "LOW_OLS_POINT_COUNT_3" in res3.warnings

    # 3. Degenerate rcond (sub-microsecond spacing) -> DEGENERATE_OLS_RCOND
    rows_deg = [
        {
            "frame_idx": 0,
            "pts_ns": 1_000_000_000,
            "landmark_id": "cg",
            "u_px": 0.0,
            "v_px": 0.0,
            "confidence": 0.9,
            "occluded": 0,
        },
        {
            "frame_idx": 1,
            "pts_ns": 1_000_000_001,
            "landmark_id": "cg",
            "u_px": 0.0,
            "v_px": 0.0,
            "confidence": 0.9,
            "occluded": 0,
        },
        {
            "frame_idx": 2,
            "pts_ns": 1_000_000_002,
            "landmark_id": "cg",
            "u_px": 0.0,
            "v_px": 0.0,
            "confidence": 0.9,
            "occluded": 0,
        },
    ]
    res_deg = compute_2d_initial_kinematics(rows_deg, t0_frame=0, t1_frame=2)
    assert res_deg.is_quarantined
    assert "DEGENERATE_OLS_RCOND" in res_deg.quarantine_reasons

    # 4. Reject bool px_per_m
    with pytest.raises(ValueError, match="px_per_m"):
        compute_2d_initial_kinematics(rows_2, t0_frame=0, t1_frame=1, px_per_m=True)  # type: ignore[arg-type]


def test_cli_ingest_mivio_clip_smoke_and_error_exit(tmp_path: Path) -> None:
    staging = tmp_path / "staging"
    data_root = tmp_path / "data_root"
    sc_rel, tsv_rel, _, _ = _make_synthetic_clip(staging, dataset_tier="smoke")

    proc = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "scripts" / "ingest_mivio_clip.py"),
            "--data-root",
            str(data_root),
            "--staging-root",
            str(staging),
            "--sidecar",
            sc_rel,
            "--tsv",
            tsv_rel,
            "--tier",
            "smoke",
            "--px-per-m",
            "100.0",
            "--verify",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["ingest"]["status"] == "ingested"
    assert payload["verify"]["verified"] is True

    # Error exit code 1 with structured JSON error on stderr (tier mismatch)
    proc_err = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "scripts" / "ingest_mivio_clip.py"),
            "--data-root",
            str(data_root),
            "--staging-root",
            str(staging),
            "--sidecar",
            sc_rel,
            "--tsv",
            tsv_rel,
            "--tier",
            "production",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc_err.returncode == 1
    err_payload = json.loads(proc_err.stderr)
    assert err_payload["error"] == "MivioValidationError"
    assert "SMOKE_ISOLATION_MISMATCH" in err_payload["message"]
