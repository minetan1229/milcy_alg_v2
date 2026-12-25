"""mivio Tier 4 single-clip ingestion pipeline (T-14 / REQ-EXP-006 / REQ-DAT-001).

Validates a staged ``mivio`` Tier 4 clip (sidecar JSON + 2D track TSV + optional
video file), runs 2D initial-window quadratic OLS kinematics, routes quarantine
violations into ``quarantine/`` without polluting ``ledger/trials/``, and commits
valid clips into append-only JSONL + ``manifest_core.json`` (+ ``manifest_media.json``
when video is staged).

Note on ``px_per_m``: Tier 4 sidecar v1.0 does not carry a camera scale factor.
When ``px_per_m=None`` (uncalibrated 1-cam smoke test), pixel-space OLS still runs
and checks point count / ``rcond``, while the physical ``|a_x_mps2| > 50 m/s^2``
gate activates whenever ``px_per_m`` is supplied.
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from milcy.contracts.ids import generate_random_id
from milcy.contracts.mivio import (
    MivioValidationError,
    parse_json_strict,
    validate_mivio_sidecar,
    validate_mivio_tsv,
)
from milcy.contracts.paths import safe_open_readonly
from milcy.ingest.kinematics_2d import (
    DEFAULT_MAX_ACCEL_X_MPS2,
    DEFAULT_MIN_CONFIDENCE,
    DEFAULT_WINDOW_S,
    Kinematics2DResult,
    compute_2d_initial_kinematics,
    validate_positive_finite,
    validate_unit_interval,
)
from milcy.ingest.ledger_store import (
    MAX_ARTIFACT_BYTES,
    MEDIA_ALLOWED_EXTENSIONS,
    DatasetTier,
    Phase1ALedgerStore,
    sha256_file_safe,
    utc_now_rfc3339,
)

IngestStatus = Literal["ingested", "quarantined"]

_QUARANTINE_VALIDATION_CODES = frozenset(
    {
        "QUARANTINE_VFR_JITTER",
        "QUARANTINE_MISSING_CG",
        "QUARANTINE_GAP_EXCEEDED",
        "FPS_TOO_LOW",
    }
)


class DuplicateTrialError(ValueError):
    """Raised when ``(flight_trial_id, camera_id)`` already exists in the ledger."""


class VideoHashMismatchError(ValueError):
    """Raised when a staged video file's SHA-256 disagrees with ``video_sha256``."""


@dataclass(frozen=True)
class IngestResult:
    """Structured outcome of ingesting one mivio Tier 4 clip."""

    status: IngestStatus
    flight_trial_id: str | None
    camera_id: str | None
    dataset_tier: DatasetTier
    commit_seq: int | None
    ledger_rel_path: str | None
    sidecar_rel_path: str | None
    track_rel_path: str | None
    video_rel_path: str | None
    manifest_core_sha256: str | None
    manifest_media_sha256: str | None
    kinematics_2d: Kinematics2DResult | None
    quarantine_event_id: str | None
    quarantine_rel_path: str | None
    quarantine_reasons: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "flight_trial_id": self.flight_trial_id,
            "camera_id": self.camera_id,
            "dataset_tier": self.dataset_tier,
            "commit_seq": self.commit_seq,
            "ledger_rel_path": self.ledger_rel_path,
            "sidecar_rel_path": self.sidecar_rel_path,
            "track_rel_path": self.track_rel_path,
            "video_rel_path": self.video_rel_path,
            "manifest_core_sha256": self.manifest_core_sha256,
            "manifest_media_sha256": self.manifest_media_sha256,
            "kinematics_2d": (
                None if self.kinematics_2d is None else self.kinematics_2d.to_dict()
            ),
            "quarantine_event_id": self.quarantine_event_id,
            "quarantine_rel_path": self.quarantine_rel_path,
            "quarantine_reasons": list(self.quarantine_reasons),
        }


def _read_staged_bounded_bytes(
    staging_root: Path, rel_path: str, *, max_bytes: int = MAX_ARTIFACT_BYTES
) -> bytes:
    with safe_open_readonly(staging_root, rel_path) as fh:
        st = os.fstat(fh.fileno())
        if st.st_size > max_bytes:
            raise ValueError(
                f"staged file {rel_path!r} size {st.st_size} exceeds {max_bytes} bytes"
            )
        data = fh.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise ValueError(
                f"staged file {rel_path!r} exceeded {max_bytes} bytes during read"
            )
        return data


def ingest_mivio_clip(
    *,
    data_root: Path,
    staging_root: Path,
    sidecar_rel_path: str,
    tsv_rel_path: str,
    target_tier: DatasetTier,
    video_rel_path: str | None = None,
    px_per_m: float | None = None,
    require_cal001: bool = False,
    min_confidence: float = DEFAULT_MIN_CONFIDENCE,
    window_s: float = DEFAULT_WINDOW_S,
    max_accel_x_mps2: float = DEFAULT_MAX_ACCEL_X_MPS2,
    primary_epoch: int = 1,
) -> IngestResult:
    """Validate and ingest one mivio Tier 4 clip into ``data_root`` fail-closed."""
    # Up-front fail-closed parameter & root validation (before any disk mutation)
    if target_tier not in {"production", "smoke"}:
        raise ValueError(f"invalid target_tier: {target_tier!r}")
    if isinstance(require_cal001, bool) is False:
        raise ValueError("require_cal001 must be a bool")
    if (
        isinstance(primary_epoch, bool)
        or not isinstance(primary_epoch, int)
        or primary_epoch < 1
    ):
        raise ValueError(f"primary_epoch must be int >= 1, got {primary_epoch!r}")
    min_conf = validate_unit_interval(min_confidence, "min_confidence")
    win_s = validate_positive_finite(window_s, "window_s")
    accel_lim = validate_positive_finite(max_accel_x_mps2, "max_accel_x_mps2")
    scale: float | None = (
        None if px_per_m is None else validate_positive_finite(px_per_m, "px_per_m")
    )
    if staging_root.is_symlink():
        raise ValueError(f"staging_root must not be a symlink: {staging_root}")
    if data_root.is_symlink():
        raise ValueError(f"data_root must not be a symlink: {data_root}")

    video_ext: str | None = None
    if video_rel_path is not None:
        raw_suffix = Path(video_rel_path).suffix.lower()
        video_ext = raw_suffix if raw_suffix else ".mp4"
        if video_ext not in MEDIA_ALLOWED_EXTENSIONS:
            raise ValueError(
                f"video extension {video_ext!r} not in "
                f"{sorted(MEDIA_ALLOWED_EXTENSIONS)}"
            )

    sidecar_bytes = _read_staged_bounded_bytes(staging_root, sidecar_rel_path)
    tsv_bytes = _read_staged_bounded_bytes(staging_root, tsv_rel_path)
    raw_tsv_sha256 = hashlib.sha256(tsv_bytes).hexdigest()

    try:
        sidecar_text = sidecar_bytes.decode("utf-8")
        tsv_text = tsv_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise MivioValidationError(
            "INVALID_ENCODING", f"sidecar/TSV must be valid UTF-8: {exc}"
        ) from exc

    parsed_sidecar = parse_json_strict(sidecar_text)
    expected_prefix = "smoke/" if target_tier == "smoke" else ""
    synthetic_target_rel = f"{expected_prefix}ledger/trials/seg_000001.jsonl"

    def _quarantine(
        reasons: tuple[str, ...],
        *,
        flight_trial_id: str | None,
        camera_id: str | None,
        kin: Kinematics2DResult | None,
        detail: str,
    ) -> IngestResult:
        store = Phase1ALedgerStore(
            data_root, dataset_tier=target_tier, primary_epoch=primary_epoch
        )
        event_id = generate_random_id()
        diag_payload: dict[str, Any] = {
            "schema_version": "1.0",
            "event_id": event_id,
            "recorded_at_utc": utc_now_rfc3339(),
            "dataset_tier": target_tier,
            "flight_trial_id": flight_trial_id,
            "camera_id": camera_id,
            "source_sidecar_rel_path": sidecar_rel_path,
            "source_tsv_rel_path": tsv_rel_path,
            "raw_tsv_sha256": raw_tsv_sha256,
            "reasons": list(reasons),
            "detail": detail,
            "kinematics_2d": None if kin is None else kin.to_dict(),
        }
        q_rel = store.write_quarantine_diag(event_id, diag_payload)
        return IngestResult(
            status="quarantined",
            flight_trial_id=flight_trial_id,
            camera_id=camera_id,
            dataset_tier=target_tier,
            commit_seq=None,
            ledger_rel_path=None,
            sidecar_rel_path=None,
            track_rel_path=None,
            video_rel_path=None,
            manifest_core_sha256=None,
            manifest_media_sha256=None,
            kinematics_2d=kin,
            quarantine_event_id=event_id,
            quarantine_rel_path=q_rel,
            quarantine_reasons=reasons,
        )

    # 1. Validate sidecar (quarantine CFR/FPS; fail-closed on schema/tier errors)
    try:
        sidecar = validate_mivio_sidecar(
            parsed_sidecar,
            rel_path=synthetic_target_rel,
            require_cal001=require_cal001,
        )
    except MivioValidationError as exc:
        if exc.code in _QUARANTINE_VALIDATION_CODES:
            tid = parsed_sidecar.get("flight_trial_id")
            cid = parsed_sidecar.get("camera_id")
            return _quarantine(
                (exc.code,),
                flight_trial_id=tid if isinstance(tid, str) else None,
                camera_id=cid if isinstance(cid, str) else None,
                kin=None,
                detail=str(exc),
            )
        raise

    flight_trial_id: str = sidecar["flight_trial_id"]
    camera_id: str = sidecar["camera_id"]

    # 2. Validate TSV against sidecar
    try:
        rows = validate_mivio_tsv(
            tsv_text,
            sidecar=sidecar,
            min_confidence=min_conf,
        )
    except MivioValidationError as exc:
        if exc.code in _QUARANTINE_VALIDATION_CODES:
            return _quarantine(
                (exc.code,),
                flight_trial_id=flight_trial_id,
                camera_id=camera_id,
                kin=None,
                detail=str(exc),
            )
        raise

    # 3. Stream-verify optional staged video SHA-256 (zero full-file RAM load)
    if video_rel_path is not None:
        actual_vid_sha, _ = sha256_file_safe(staging_root, video_rel_path)
        if actual_vid_sha != sidecar["video_sha256"]:
            raise VideoHashMismatchError(
                f"video SHA-256 mismatch: actual={actual_vid_sha}, "
                f"sidecar={sidecar['video_sha256']}"
            )

    # 4. Run 2D initial-window quadratic OLS kinematics
    kin = compute_2d_initial_kinematics(
        rows,
        t0_frame=sidecar["t0_frame"],
        t1_frame=sidecar["t1_frame"],
        window_s=win_s,
        min_confidence=min_conf,
        px_per_m=scale,
        max_accel_x_mps2=accel_lim,
    )
    if kin.is_quarantined:
        return _quarantine(
            kin.quarantine_reasons,
            flight_trial_id=flight_trial_id,
            camera_id=camera_id,
            kin=kin,
            detail=f"2D OLS kinematics quarantine: {list(kin.quarantine_reasons)}",
        )

    store = Phase1ALedgerStore(
        data_root, dataset_tier=target_tier, primary_epoch=primary_epoch
    )

    # 5. Reject duplicate (flight_trial_id, camera_id) fail-closed via streaming scan
    for rec in store.iter_ledger_records("trials"):
        if rec.get("op") != "upsert":
            continue
        pl = rec.get("payload") or {}
        if (
            pl.get("flight_trial_id") == flight_trial_id
            and pl.get("camera_id") == camera_id
        ):
            raise DuplicateTrialError(
                f"duplicate (flight_trial_id={flight_trial_id!r}, "
                f"camera_id={camera_id!r}) already exists in {target_tier} ledger"
            )

    # 6. Persist artifacts (whitelisted .json <= 10 MB) and optional streamed media
    tr2 = flight_trial_id[:2]
    stored_sidecar_rel = store.write_artifact_json(
        f"{tr2}/{flight_trial_id}/{camera_id}_sidecar.json",
        sidecar,
    )
    track_doc: dict[str, Any] = {
        "schema_version": "1.0",
        "flight_trial_id": flight_trial_id,
        "camera_id": camera_id,
        "raw_tsv_sha256": raw_tsv_sha256,
        "row_count": len(rows),
        "rows": rows,
    }
    stored_track_rel = store.write_artifact_json(
        f"{tr2}/{flight_trial_id}/{camera_id}_track.json",
        track_doc,
    )

    stored_video_rel: str | None = None
    media_trial_map: dict[str, str] | None = None
    precomputed_media: dict[str, tuple[str, int]] | None = None
    if video_rel_path is not None and video_ext is not None:
        stored_video_rel, vid_sha, vid_size = store.copy_media_stream(
            staging_root,
            video_rel_path,
            f"{tr2}/{flight_trial_id}/{camera_id}_001{video_ext}",
            expected_sha256=sidecar["video_sha256"],
        )
        media_trial_map = {stored_video_rel: flight_trial_id}
        precomputed_media = {stored_video_rel: (vid_sha, vid_size)}

    # 7. Append flight_trial envelope to JSONL ledger
    trial_payload: dict[str, Any] = {
        "flight_trial_id": flight_trial_id,
        "camera_id": camera_id,
        "dataset_tier": target_tier,
        "conditioning_24h": sidecar["conditioning_24h"],
        "camera_mode": sidecar["camera_mode"],
        "flight_time_s": sidecar["flight_time_s"],
        "video_sha256": sidecar["video_sha256"],
        "raw_tsv_sha256": raw_tsv_sha256,
        "sidecar_rel_path": stored_sidecar_rel,
        "track_rel_path": stored_track_rel,
        "video_rel_path": stored_video_rel,
        "sidecar": sidecar,
        "kinematics_2d": kin.to_dict(),
    }
    commit_seq, ledger_rel = store.append_upsert(
        ledger_name="trials",
        record_type="flight_trial",
        payload=trial_payload,
    )

    # 8. Strict commit order: manifest_media.json -> manifest_core.json
    core_sha, media_sha = store.commit_manifests(
        media_trial_map=media_trial_map,
        precomputed_media=precomputed_media,
    )

    return IngestResult(
        status="ingested",
        flight_trial_id=flight_trial_id,
        camera_id=camera_id,
        dataset_tier=target_tier,
        commit_seq=commit_seq,
        ledger_rel_path=ledger_rel,
        sidecar_rel_path=stored_sidecar_rel,
        track_rel_path=stored_track_rel,
        video_rel_path=stored_video_rel,
        manifest_core_sha256=core_sha,
        manifest_media_sha256=media_sha,
        kinematics_2d=kin,
        quarantine_event_id=None,
        quarantine_rel_path=None,
        quarantine_reasons=(),
    )
