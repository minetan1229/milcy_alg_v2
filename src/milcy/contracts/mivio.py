"""mivio Tier 4 output validator (sidecar JSON + 2D track TSV).

Implements REQ-EXP-005/006 & REQ-DAT-001/003 (T-09/T-10/T-11):
- Strict JSON parsing rejecting UTF-8 BOM, duplicate keys, and non-finite numbers
  (both ``NaN``/``Infinity`` tokens and overflowing exponents like ``1e400``).
- Exact 20-key schema validation (``additionalProperties=False``, strict int/bool
  separation, mutual exclusion for ``1cam`` vs ``2cam_led_sync`` LED fields).
- Exact integer cross-multiplication FPS check (``fps_num >= 59 * fps_den``) and
  rational CFR jitter check: ``pts_delta_jitter_ms <= max(0.5 ms, 5% * dt_nom_ms)``.
- Dual fail-closed ``^smoke/`` isolation and CAL-001 strict production gate.
- Tab-delimited UTF-8 (no BOM) LF TSV validation (no embedded blank lines, strict
  ASCII int/float syntax), Single Source of Truth ``flight_time_s``, required ``cg``
  landmark presence, and exact integer nanosecond gap quarantine (``> 0.20 s``).
"""

from __future__ import annotations

import json
import math
import re
from datetime import datetime
from decimal import Decimal
from typing import Any

from milcy.contracts.ids import validate_canonical_id
from milcy.contracts.paths import is_smoke_rel_path

_CAMERA_ID_RE = re.compile(r"^[a-z0-9_]{1,8}\Z")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}\Z")
_RFC3339_Z_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z\Z")
_STRICT_UINT_RE = re.compile(r"^(?:0|[1-9][0-9]*)\Z")
_STRICT_FLOAT_RE = re.compile(
    r"^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?\Z"
)

_SIDECAR_REQUIRED_KEYS = frozenset(
    {
        "schema_version",
        "flight_trial_id",
        "camera_id",
        "dataset_tier",
        "conditioning_24h",
        "camera_mode",
        "pixel_origin",
        "avg_frame_rate_num",
        "avg_frame_rate_den",
        "shutter_speed_den",
        "is_cfr",
        "pts_delta_jitter_ms",
        "dropped_frames",
        "led_sync_subframe",
        "led_sync_pts_ns",
        "pts_to_monotonic_anchor",
        "t0_frame",
        "t1_frame",
        "flight_time_s",
        "video_sha256",
    }
)
_ANCHOR_REQUIRED_KEYS = frozenset({"pts_ns", "monotonic_ns", "captured_at_utc"})
_TSV_HEADER = [
    "frame_idx",
    "pts_ns",
    "landmark_id",
    "u_px",
    "v_px",
    "confidence",
    "occluded",
]
_ALLOWED_LANDMARKS = frozenset({"cg", "nose", "tail"})
_MAX_SAFE_INT = (1 << 63) - 1


class MivioValidationError(ValueError):
    """Fail-closed validation or quarantine error for mivio Tier 4 outputs."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(f"[{code}] {message}")


def _is_strict_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_strict_number(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _validate_rfc3339_z(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not _RFC3339_Z_RE.fullmatch(value):
        raise MivioValidationError(
            "INVALID_TIMESTAMP",
            f"{field_name} must be ISO8601 UTC ending with 'Z', got {value!r}",
        )
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise MivioValidationError(
            "INVALID_TIMESTAMP", f"{field_name} is not a valid datetime: {value!r}"
        ) from exc
    return value


def parse_json_strict(raw_text: str) -> dict[str, Any]:
    """Parse JSON rejecting BOM, duplicate keys, and any non-finite float."""
    if raw_text.startswith("\ufeff"):
        raise MivioValidationError("INVALID_ENCODING", "UTF-8 BOM is forbidden")

    def _no_dup_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        obj: dict[str, Any] = {}
        for key, val in pairs:
            if key in obj:
                raise MivioValidationError(
                    "DUPLICATE_JSON_KEY", f"duplicate JSON key: {key!r}"
                )
            obj[key] = val
        return obj

    def _reject_constant(token: str) -> Any:
        raise MivioValidationError(
            "NON_FINITE_JSON", f"non-finite JSON constant is forbidden: {token!r}"
        )

    def _parse_finite_float(token: str) -> float:
        val = float(token)
        if not math.isfinite(val):
            raise MivioValidationError(
                "NON_FINITE_JSON", f"overflowing float literal is forbidden: {token!r}"
            )
        return val

    try:
        parsed = json.loads(
            raw_text,
            object_pairs_hook=_no_dup_pairs,
            parse_constant=_reject_constant,
            parse_float=_parse_finite_float,
        )
    except MivioValidationError:
        raise
    except json.JSONDecodeError as exc:
        raise MivioValidationError("INVALID_JSON", f"JSON parse error: {exc}") from exc

    if not isinstance(parsed, dict):
        raise MivioValidationError("INVALID_SCHEMA", "top-level JSON must be an object")
    return parsed


def _validate_sidecar_envelope(
    data: dict[str, Any],
    *,
    rel_path: str | None,
    require_cal001: bool,
) -> None:
    keys = frozenset(data.keys())
    missing = sorted(_SIDECAR_REQUIRED_KEYS - keys)
    extra = sorted(keys - _SIDECAR_REQUIRED_KEYS)
    if missing:
        raise MivioValidationError(
            "MISSING_FIELDS", f"missing required sidecar fields: {missing}"
        )
    if extra:
        raise MivioValidationError(
            "EXTRA_FIELDS",
            f"unexpected sidecar fields (additionalProperties=false): {extra}",
        )

    if data["schema_version"] != "1.0":
        raise MivioValidationError(
            "UNSUPPORTED_SCHEMA",
            f"unsupported schema_version: {data['schema_version']!r}",
        )

    try:
        validate_canonical_id(data["flight_trial_id"])
    except ValueError as exc:
        raise MivioValidationError("INVALID_ID", str(exc)) from exc

    cam_id = data["camera_id"]
    if not isinstance(cam_id, str) or not _CAMERA_ID_RE.fullmatch(cam_id):
        raise MivioValidationError(
            "INVALID_CAMERA_ID", f"invalid camera_id: {cam_id!r}"
        )

    dataset_tier = data["dataset_tier"]
    if dataset_tier not in {"production", "smoke"}:
        raise MivioValidationError(
            "INVALID_DATASET_TIER", f"invalid dataset_tier: {dataset_tier!r}"
        )

    conditioning_24h = data["conditioning_24h"]
    if conditioning_24h not in {"verified", "omitted"}:
        raise MivioValidationError(
            "INVALID_CONDITIONING", f"invalid conditioning_24h: {conditioning_24h!r}"
        )

    camera_mode = data["camera_mode"]
    if camera_mode not in {"2cam_led_sync", "1cam"}:
        raise MivioValidationError(
            "INVALID_CAMERA_MODE", f"invalid camera_mode: {camera_mode!r}"
        )

    if data["pixel_origin"] != "top_left_center_0.0":
        raise MivioValidationError(
            "INVALID_PIXEL_ORIGIN",
            f"pixel_origin must be 'top_left_center_0.0', got {data['pixel_origin']!r}",
        )

    if rel_path is not None:
        path_is_smoke = is_smoke_rel_path(rel_path)
        meta_is_smoke = dataset_tier == "smoke"
        if path_is_smoke != meta_is_smoke:
            raise MivioValidationError(
                "SMOKE_ISOLATION_MISMATCH",
                f"path {rel_path!r} (smoke={path_is_smoke}) conflicts with "
                f"dataset_tier={dataset_tier!r}",
            )

    if require_cal001:
        if dataset_tier != "production":
            raise MivioValidationError(
                "CAL001_REJECTS_SMOKE", "CAL-001 requires dataset_tier=='production'"
            )
        if conditioning_24h != "verified":
            raise MivioValidationError(
                "CAL001_REJECTS_UNCONDITIONED",
                "CAL-001 requires conditioning_24h=='verified'",
            )
        if camera_mode != "2cam_led_sync":
            raise MivioValidationError(
                "CAL001_REJECTS_1CAM", "CAL-001 requires camera_mode=='2cam_led_sync'"
            )


def _validate_sidecar_timing(data: dict[str, Any]) -> None:
    fps_num = data["avg_frame_rate_num"]
    fps_den = data["avg_frame_rate_den"]
    if not (_is_strict_int(fps_num) and _is_strict_int(fps_den)):
        raise MivioValidationError(
            "INVALID_FPS", "avg_frame_rate_num and avg_frame_rate_den must be ints"
        )
    if fps_num <= 0 or fps_den <= 0:
        raise MivioValidationError(
            "INVALID_FPS", "avg_frame_rate_num and avg_frame_rate_den must be > 0"
        )
    if fps_num < 59 * fps_den:
        fps = fps_num / fps_den
        raise MivioValidationError(
            "FPS_TOO_LOW", f"effective frame rate {fps:.3f} fps < 59.0 fps"
        )

    shutter_den = data["shutter_speed_den"]
    if not _is_strict_int(shutter_den) or shutter_den <= 0:
        raise MivioValidationError(
            "INVALID_SHUTTER", "shutter_speed_den must be a positive integer"
        )

    is_cfr = data["is_cfr"]
    if not isinstance(is_cfr, bool):
        raise MivioValidationError("INVALID_TYPE", "is_cfr must be a boolean")

    jitter_ms = data["pts_delta_jitter_ms"]
    if not _is_strict_number(jitter_ms) or float(jitter_ms) < 0.0:
        raise MivioValidationError(
            "INVALID_JITTER", "pts_delta_jitter_ms must be a finite number >= 0"
        )
    dt_nom_ms = 1000.0 * fps_den / fps_num
    jitter_limit_ms = max(0.5, 0.05 * dt_nom_ms)
    if not is_cfr or float(jitter_ms) > jitter_limit_ms:
        raise MivioValidationError(
            "QUARANTINE_VFR_JITTER",
            f"CFR violation: is_cfr={is_cfr}, jitter={float(jitter_ms):.3f}ms "
            f"(limit={jitter_limit_ms:.3f}ms)",
        )

    dropped = data["dropped_frames"]
    if not _is_strict_int(dropped) or dropped < 0:
        raise MivioValidationError("INVALID_DROPPED", "dropped_frames must be int >= 0")

    camera_mode = data["camera_mode"]
    led_sub = data["led_sync_subframe"]
    led_pts = data["led_sync_pts_ns"]
    if camera_mode == "2cam_led_sync" and (led_sub is None or led_pts is None):
        raise MivioValidationError(
            "MISSING_LED_SYNC",
            "2cam_led_sync requires non-null led_sync_subframe and led_sync_pts_ns",
        )
    if camera_mode == "1cam" and (led_sub is not None or led_pts is not None):
        raise MivioValidationError(
            "UNEXPECTED_LED_SYNC",
            "1cam mode requires led_sync_subframe and led_sync_pts_ns to be null",
        )
    if led_sub is not None and (not _is_strict_number(led_sub) or float(led_sub) < 0.0):
        raise MivioValidationError(
            "INVALID_LED_SYNC", "led_sync_subframe must be finite number >= 0 or null"
        )
    if led_pts is not None and (
        not _is_strict_int(led_pts) or led_pts < 0 or led_pts > _MAX_SAFE_INT
    ):
        raise MivioValidationError(
            "INVALID_LED_SYNC", "led_sync_pts_ns must be 64-bit int >= 0 or null"
        )


def _validate_sidecar_anchor_and_frames(data: dict[str, Any]) -> None:
    anchor = data["pts_to_monotonic_anchor"]
    if (
        not isinstance(anchor, dict)
        or frozenset(anchor.keys()) != _ANCHOR_REQUIRED_KEYS
    ):
        raise MivioValidationError(
            "INVALID_ANCHOR",
            "pts_to_monotonic_anchor must have exact keys "
            "{pts_ns, monotonic_ns, captured_at_utc}",
        )
    for k in ("pts_ns", "monotonic_ns"):
        v = anchor[k]
        if not _is_strict_int(v) or v < 0 or v > _MAX_SAFE_INT:
            raise MivioValidationError(
                "INVALID_ANCHOR", f"anchor.{k} must be 64-bit int >= 0"
            )
    _validate_rfc3339_z(
        anchor["captured_at_utc"], "pts_to_monotonic_anchor.captured_at_utc"
    )

    t0 = data["t0_frame"]
    t1 = data["t1_frame"]
    if not (_is_strict_int(t0) and _is_strict_int(t1)):
        raise MivioValidationError(
            "INVALID_FRAMES", "t0_frame and t1_frame must be ints"
        )
    if t0 < 0 or t1 <= t0:
        raise MivioValidationError(
            "INVALID_FRAMES", f"must satisfy 0 <= t0_frame < t1_frame, got {t0}, {t1}"
        )

    ft = data["flight_time_s"]
    if not _is_strict_number(ft) or float(ft) <= 0.0:
        raise MivioValidationError(
            "INVALID_FLIGHT_TIME", f"flight_time_s must be finite > 0, got {ft!r}"
        )

    sha = data["video_sha256"]
    if not isinstance(sha, str) or not _SHA256_RE.fullmatch(sha):
        raise MivioValidationError(
            "INVALID_SHA256", f"video_sha256 must be 64 lowercase hex chars: {sha!r}"
        )


def validate_mivio_sidecar(
    data: object,
    *,
    rel_path: str | None = None,
    require_cal001: bool = False,
) -> dict[str, Any]:
    """Validate a mivio Tier 4 sidecar JSON object fail-closed."""
    if not isinstance(data, dict):
        raise MivioValidationError("INVALID_SCHEMA", "sidecar must be a JSON object")
    _validate_sidecar_envelope(data, rel_path=rel_path, require_cal001=require_cal001)
    _validate_sidecar_timing(data)
    _validate_sidecar_anchor_and_frames(data)
    return data


def _parse_strict_uint(token: str, line_no: int, field_name: str) -> int:
    if not _STRICT_UINT_RE.fullmatch(token):
        raise MivioValidationError(
            "INVALID_TSV_INT",
            f"line {line_no}: {field_name} must be a strict non-negative integer",
        )
    val = int(token)
    if val > _MAX_SAFE_INT:
        raise MivioValidationError(
            "INVALID_TSV_INT", f"line {line_no}: {field_name} exceeds 64-bit max"
        )
    return val


def _parse_strict_float(token: str, line_no: int, code: str, field_name: str) -> float:
    if not _STRICT_FLOAT_RE.fullmatch(token):
        raise MivioValidationError(
            code, f"line {line_no}: invalid {field_name} {token!r}"
        )
    val = float(token)
    if not math.isfinite(val):
        raise MivioValidationError(
            code, f"line {line_no}: non-finite {field_name} {token!r}"
        )
    return val


def validate_mivio_tsv(
    raw_text: str,
    *,
    sidecar: dict[str, Any] | None = None,
    min_confidence: float = 0.5,
    max_gap_s: float = 0.20,
    flight_time_tol_s: float = 1e-6,
) -> list[dict[str, Any]]:
    """Validate a mivio Tier 4 2D track TSV file fail-closed."""
    if raw_text.startswith("\ufeff"):
        raise MivioValidationError("INVALID_ENCODING", "UTF-8 BOM is forbidden in TSV")
    if "\r" in raw_text:
        raise MivioValidationError("INVALID_LINE_ENDING", "CRLF is forbidden; use LF")
    if not raw_text:
        raise MivioValidationError("EMPTY_TSV", "TSV file is empty")

    # Strip at most one trailing LF; any embedded blank line fails closed
    body = raw_text[:-1] if raw_text.endswith("\n") else raw_text
    lines = body.split("\n")
    if not lines or lines[0] == "":
        raise MivioValidationError("EMPTY_TSV", "TSV file is empty")

    header = lines[0].split("\t")
    if header != _TSV_HEADER:
        raise MivioValidationError(
            "INVALID_TSV_HEADER", f"expected header {_TSV_HEADER}, got {header}"
        )

    rows: list[dict[str, Any]] = []
    last_per_landmark: dict[str, tuple[int, int]] = {}
    frame_pts_map: dict[int, int] = {}

    for line_no, line in enumerate(lines[1:], start=2):
        if line == "":
            raise MivioValidationError(
                "BLANK_TSV_LINE", f"line {line_no}: embedded blank line is forbidden"
            )
        cols = line.split("\t")
        if len(cols) != 7:
            raise MivioValidationError(
                "INVALID_TSV_COLUMNS",
                f"line {line_no}: expected 7 tab-separated columns, got {len(cols)}",
            )
        f_str, pts_str, lm, u_str, v_str, conf_str, occ_str = cols

        frame_idx = _parse_strict_uint(f_str, line_no, "frame_idx")
        pts_ns = _parse_strict_uint(pts_str, line_no, "pts_ns")

        if lm not in _ALLOWED_LANDMARKS:
            raise MivioValidationError(
                "INVALID_LANDMARK", f"line {line_no}: unknown landmark_id {lm!r}"
            )

        prev = last_per_landmark.get(lm)
        if prev is not None:
            prev_frame, prev_pts = prev
            if frame_idx <= prev_frame:
                raise MivioValidationError(
                    "NON_MONOTONIC_FRAME",
                    f"line {line_no}: frame_idx {frame_idx} <= {prev_frame} for {lm!r}",
                )
            if pts_ns <= prev_pts:
                raise MivioValidationError(
                    "NON_MONOTONIC_PTS",
                    f"line {line_no}: pts_ns {pts_ns} <= {prev_pts} for {lm!r}",
                )
        last_per_landmark[lm] = (frame_idx, pts_ns)

        existing_pts = frame_pts_map.get(frame_idx)
        if existing_pts is not None and existing_pts != pts_ns:
            raise MivioValidationError(
                "INCONSISTENT_FRAME_PTS",
                f"line {line_no}: frame {frame_idx} has conflicting pts_ns",
            )
        frame_pts_map[frame_idx] = pts_ns

        if occ_str not in {"0", "1"}:
            raise MivioValidationError(
                "INVALID_OCCLUDED", f"line {line_no}: occluded must be '0' or '1'"
            )
        occluded = int(occ_str)

        confidence = _parse_strict_float(
            conf_str, line_no, "INVALID_CONFIDENCE", "confidence"
        )
        if not (0.0 <= confidence <= 1.0):
            raise MivioValidationError(
                "INVALID_CONFIDENCE", f"line {line_no}: confidence out of [0, 1]"
            )

        u_px: float | None
        v_px: float | None
        if occluded == 1:
            if u_str != "" or v_str != "":
                raise MivioValidationError(
                    "OCCLUDED_NON_EMPTY_COORDS",
                    f"line {line_no}: u_px/v_px must be empty when occluded==1",
                )
            u_px = None
            v_px = None
        else:
            u_px = _parse_strict_float(u_str, line_no, "INVALID_COORDS", "u_px")
            v_px = _parse_strict_float(v_str, line_no, "INVALID_COORDS", "v_px")

        rows.append(
            {
                "frame_idx": frame_idx,
                "pts_ns": pts_ns,
                "landmark_id": lm,
                "u_px": u_px,
                "v_px": v_px,
                "confidence": confidence,
                "occluded": occluded,
            }
        )

    if not rows:
        raise MivioValidationError("EMPTY_TSV", "TSV contains no data rows")

    if sidecar is not None:
        validated_sidecar = validate_mivio_sidecar(sidecar)
        t0 = validated_sidecar["t0_frame"]
        t1 = validated_sidecar["t1_frame"]
        if t0 not in frame_pts_map or t1 not in frame_pts_map:
            raise MivioValidationError(
                "MISSING_T0_T1_FRAME",
                f"t0_frame={t0} or t1_frame={t1} missing from TSV frames",
            )
        t0_pts = frame_pts_map[t0]
        t1_pts = frame_pts_map[t1]
        if t1_pts <= t0_pts:
            raise MivioValidationError(
                "NON_POSITIVE_FLIGHT_PTS",
                f"pts_ns[t1]={t1_pts} must be > pts_ns[t0]={t0_pts}",
            )
        pts_ft_s = (t1_pts - t0_pts) * 1e-9
        sc_ft = float(validated_sidecar["flight_time_s"])
        if abs(sc_ft - pts_ft_s) > flight_time_tol_s:
            raise MivioValidationError(
                "FLIGHT_TIME_MISMATCH",
                f"sidecar flight_time_s={validated_sidecar['flight_time_s']} != "
                f"PTS delta {pts_ft_s:.9f}",
            )

        # Require primary 'cg' landmark inside [t0, t1] and check exact integer ns gaps
        cg_rows = [
            r for r in rows if r["landmark_id"] == "cg" and t0 <= r["frame_idx"] <= t1
        ]
        if not cg_rows:
            raise MivioValidationError(
                "QUARANTINE_MISSING_CG",
                "no 'cg' landmark rows inside [t0_frame, t1_frame]",
            )
        valid_pts = sorted(
            {
                r["pts_ns"]
                for r in cg_rows
                if r["occluded"] == 0 and r["confidence"] >= min_confidence
            }
        )
        if not valid_pts:
            raise MivioValidationError(
                "QUARANTINE_GAP_EXCEEDED",
                "no valid unoccluded 'cg' points inside [t0_frame, t1_frame]",
            )
        max_gap_ns = int(Decimal(str(max_gap_s)) * Decimal("1000000000"))
        gaps_ns = [
            valid_pts[0] - t0_pts,
            t1_pts - valid_pts[-1],
            *(valid_pts[i] - valid_pts[i - 1] for i in range(1, len(valid_pts))),
        ]
        max_observed_gap_ns = max(gaps_ns)
        if max_observed_gap_ns > max_gap_ns:
            raise MivioValidationError(
                "QUARANTINE_GAP_EXCEEDED",
                f"missing/occluded/low-confidence gap "
                f"{max_observed_gap_ns * 1e-9:.6f}s > {max_gap_s:.3f}s",
            )

    return rows
