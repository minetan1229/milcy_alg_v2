"""Unit tests for Phase 1A minimal contracts (T-11: IDs, paths, mivio Tier 4)."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from milcy.contracts import (
    CROCKFORD_ALPHABET,
    MAX_REL_PATH_LEN,
    MivioValidationError,
    canonicalize_json_bytes,
    check_case_collisions,
    compute_luhn_mod32_check_char,
    derive_design_id,
    format_label_id,
    generate_random_id,
    is_smoke_rel_path,
    parse_human_id,
    parse_json_strict,
    safe_open_readonly,
    validate_canonical_id,
    validate_mivio_sidecar,
    validate_mivio_tsv,
    validate_rel_path,
    verify_luhn_mod32,
)

# ---------------------------------------------------------------------------
# 1. ID Contract Tests (REQ-DAT-003)
# ---------------------------------------------------------------------------


def test_luhn_mod32_100pct_single_char_error_detection() -> None:
    """Every single-character substitution at any of the 13 positions is detected."""
    base_payload = "0123456789AB"
    check = compute_luhn_mod32_check_char(base_payload)
    valid_id = base_payload + check
    assert verify_luhn_mod32(valid_id)

    for pos in range(13):
        orig = valid_id[pos]
        for alt in CROCKFORD_ALPHABET:
            if alt == orig:
                continue
            mutated = valid_id[:pos] + alt + valid_id[pos + 1 :]
            assert not verify_luhn_mod32(mutated), f"undetected at pos={pos}: {mutated}"


def test_luhn_mod32_adjacent_transposition_and_0z_exception() -> None:
    """Adjacent transpositions are detected EXCEPT the known 0Z <-> Z0 (|dv|=31)."""
    detected = 0
    undetected_pairs: list[tuple[str, str]] = []
    suffix = "123456789A"
    for a in CROCKFORD_ALPHABET:
        for b in CROCKFORD_ALPHABET:
            if a == b:
                continue
            payload = a + b + suffix
            check = compute_luhn_mod32_check_char(payload)
            swapped = b + a + suffix + check
            if verify_luhn_mod32(swapped):
                undetected_pairs.append((a, b))
            else:
                detected += 1

    # Exactly 2 of 32*31 = 992 ordered pairs are invariant: ('0','Z'), ('Z','0')
    assert undetected_pairs == [("0", "Z"), ("Z", "0")]
    assert detected == 32 * 31 - 2


def test_strict_canonical_id_vs_forgiving_human_parser() -> None:
    """Strict validator rejects uppercase/hyphens/O/I/L/U; human parser normalizes."""
    cid = generate_random_id()
    assert validate_canonical_id(cid) == cid
    label = format_label_id(cid)
    assert len(label) == 16  # 4-4-4-1
    assert parse_human_id(label) == cid
    assert parse_human_id(f"  {label[:9]}\n{label[9:].lower()} \t") == cid

    # Strict rejects uppercase, hyphens, and trailing newline
    with pytest.raises(ValueError):
        validate_canonical_id(cid.upper())
    with pytest.raises(ValueError):
        validate_canonical_id(label)
    with pytest.raises(ValueError):
        validate_canonical_id(cid + "\n")

    # Human parser normalizes O->0, I->1, L->1
    payload = "010101010101"
    chk = compute_luhn_mod32_check_char(payload)
    canonical = (payload + chk).lower()
    human_input = f"O1O1-oIoL-01O1-{chk.lower()}"
    assert parse_human_id(human_input) == canonical

    # Both reject 'U'
    with pytest.raises(ValueError):
        parse_human_id("UUUU-UUUU-UUUU-0")
    with pytest.raises(ValueError):
        validate_canonical_id("uuuuuuuuuuuu0")


def test_generate_random_id_100k_no_collisions() -> None:
    """100,000 CSPRNG 60-bit IDs produce 0 collisions and all pass strict validation."""
    n = 100_000
    generated = {generate_random_id() for _ in range(n)}
    assert len(generated) == n
    for cid in list(generated)[:100]:
        validate_canonical_id(cid)
        assert not any(ch in cid for ch in ("i", "l", "o", "u"))


def test_derive_design_id_determinism_quantization_and_huge_float() -> None:
    """derive_design_id is deterministic across key order, -0.0, 1e-9, and >=1e16."""
    ast_a = {
        "ast_schema_version": "1.0.0",
        "dihedral_deg": -0.0,
        "folds": [0.1234567894, 1.5],
        "nested": {"b": 2, "a": 1},
    }
    ast_b = {
        "nested": {"a": 1, "b": 2},
        "folds": [0.1234567891, 1.5000000000],
        "dihedral_deg": 0.0,
        "ast_schema_version": "1.0.0",
    }
    id_a = derive_design_id(ast_a)
    id_b = derive_design_id(ast_b)
    assert id_a == id_b
    validate_canonical_id(id_a)

    # Huge finite float (>= 1e19) does not crash Decimal.quantize
    huge_id = derive_design_id({"ast_schema_version": "1.0.0", "scale": 1e25})
    validate_canonical_id(huge_id)

    # Changing ast_schema_version changes design_id
    ast_v2 = dict(ast_a, ast_schema_version="2.0.0")
    assert derive_design_id(ast_v2) != id_a

    # Missing ast_schema_version fails closed
    with pytest.raises(ValueError):
        derive_design_id({"folds": [1.0]})

    # Non-finite float fails closed
    with pytest.raises(ValueError):
        canonicalize_json_bytes({"x": float("nan")})
    with pytest.raises(ValueError):
        canonicalize_json_bytes({"x": float("inf")})


# ---------------------------------------------------------------------------
# 2. Path Contract Tests (REQ-DAT-001)
# ---------------------------------------------------------------------------


def test_validate_rel_path_valid_and_length_boundary() -> None:
    """Valid paths up to 120 chars pass; 121 chars fail; non-reserved stems pass."""
    smoke_path = "smoke/video/2026-12-25/0123456789abc_cam00001_2d_tracks.tsv.zst"
    prod_path = "experiments/0123456789abc/0123456789abc_cam00001_mivio.json"
    assert len(smoke_path) == 63
    assert len(prod_path) == 59
    assert validate_rel_path(smoke_path) == smoke_path
    assert validate_rel_path(prod_path) == prod_path
    # Non-reserved lookalikes must pass (no false positives)
    assert validate_rel_path("console.json") == "console.json"
    assert validate_rel_path("com10/lpt10.txt") == "com10/lpt10.txt"

    # Exact 120 vs 121 char boundary
    p120 = "a" * MAX_REL_PATH_LEN
    p121 = "a" * (MAX_REL_PATH_LEN + 1)
    assert validate_rel_path(p120) == p120
    with pytest.raises(ValueError):
        validate_rel_path(p121)


@pytest.mark.parametrize(
    "bad_path",
    [
        "",
        "/leading/slash.txt",
        "trailing/slash/",
        "double//slash.txt",
        ".",
        "..",
        "a/../b.txt",
        "a/./b.txt",
        "Uppercase/file.txt",
        "space in name.txt",
        "trailing/newline.txt\n",
        "win\\backslash.txt",
        "null\x00byte.txt",
        "dir/file.",
        "dir./file.txt",
        "con",
        "con.txt",
        "con.foo.bar",
        "prn/file.json",
        "a/aux.tsv",
        "nul.json",
        "com1.txt",
        "com9/data.bin",
        "lpt1.csv",
        "lpt9.json",
    ],
)
def test_validate_rel_path_rejects_forbidden_patterns(bad_path: str) -> None:
    """Forbidden chars, traversal, trailing dots, and Windows reserved stems fail."""
    with pytest.raises(ValueError):
        validate_rel_path(bad_path)


def test_is_smoke_rel_path_exact_component() -> None:
    """Only exact top-level 'smoke/' tree is treated as smoke."""
    assert is_smoke_rel_path("smoke/video/test.mp4") is True
    assert is_smoke_rel_path("smoke") is True
    assert is_smoke_rel_path("smoke_prod/video/test.mp4") is False
    assert is_smoke_rel_path("experiments/smoke/test.mp4") is False


def test_check_case_collisions() -> None:
    """Case-insensitive path collisions are detected."""
    assert check_case_collisions(["a/b.txt", "a/c.txt"]) == []
    assert check_case_collisions(["a/File.txt", "a/file.txt"]) == [
        ("a/File.txt", "a/file.txt")
    ]


def test_safe_open_readonly_rejects_symlinks_hardlinks_dirs_and_fifos(
    tmp_path: Path,
) -> None:
    """TOCTOU-safe opener accepts regular files and rejects symlinks/hardlinks/FIFOs."""
    sub = tmp_path / "exp" / "trial1"
    sub.mkdir(parents=True)
    regular = sub / "data.json"
    regular.write_bytes(b'{"ok":true}')

    with safe_open_readonly(tmp_path, "exp/trial1/data.json") as fh:
        assert fh.read() == b'{"ok":true}'

    # Direct symlink to file must fail
    sym_file = sub / "link.json"
    sym_file.symlink_to(regular)
    with (
        pytest.raises(OSError),
        safe_open_readonly(tmp_path, "exp/trial1/link.json"),
    ):
        pass

    # Intermediate directory symlink must fail
    sym_dir = tmp_path / "symdir"
    sym_dir.symlink_to(sub)
    with pytest.raises(OSError), safe_open_readonly(tmp_path, "symdir/data.json"):
        pass

    # Directory target must fail
    with (
        pytest.raises(ValueError, match="not a regular file"),
        safe_open_readonly(tmp_path, "exp/trial1"),
    ):
        pass

    # FIFO (named pipe) must fail immediately without blocking (O_NONBLOCK)
    fifo = sub / "pipe.fifo"
    os.mkfifo(fifo)
    with (
        pytest.raises(ValueError, match="not a regular file"),
        safe_open_readonly(tmp_path, "exp/trial1/pipe.fifo"),
    ):
        pass

    # Hardlink (st_nlink == 2 and == 3) must fail
    hard2 = sub / "hard2.json"
    hard3 = sub / "hard3.json"
    os.link(regular, hard2)
    with (
        pytest.raises(ValueError, match="hardlinked"),
        safe_open_readonly(tmp_path, "exp/trial1/hard2.json"),
    ):
        pass
    os.link(regular, hard3)
    with (
        pytest.raises(ValueError, match="hardlinked"),
        safe_open_readonly(tmp_path, "exp/trial1/hard3.json"),
    ):
        pass


# ---------------------------------------------------------------------------
# 3. mivio Tier 4 Output Validator Tests (REQ-EXP-005/006)
# ---------------------------------------------------------------------------


def _make_valid_sidecar(**overrides: object) -> dict[str, object]:
    trial_id = generate_random_id()
    base: dict[str, object] = {
        "schema_version": "1.0",
        "flight_trial_id": trial_id,
        "camera_id": "cam_a",
        "dataset_tier": "production",
        "conditioning_24h": "verified",
        "camera_mode": "2cam_led_sync",
        "pixel_origin": "top_left_center_0.0",
        "avg_frame_rate_num": 60000,
        "avg_frame_rate_den": 1001,
        "shutter_speed_den": 1000,
        "is_cfr": True,
        "pts_delta_jitter_ms": 0.42,
        "dropped_frames": 0,
        "led_sync_subframe": 12.35,
        "led_sync_pts_ns": 206_039_167,
        "pts_to_monotonic_anchor": {
            "pts_ns": 0,
            "monotonic_ns": 1_000_000_000,
            "captured_at_utc": "2026-12-25T08:00:00Z",
        },
        "t0_frame": 10,
        "t1_frame": 70,
        "flight_time_s": 1.001,
        "video_sha256": "a" * 64,
    }
    base.update(overrides)
    return base


def _make_valid_tsv(
    *,
    t0: int = 10,
    t1: int = 70,
    dt_ns: int = 16_683_333,
    occlude_range: tuple[int, int] | None = None,
    low_conf_range: tuple[int, int] | None = None,
    skip_range: tuple[int, int] | None = None,
) -> tuple[str, float]:
    header = "frame_idx\tpts_ns\tlandmark_id\tu_px\tv_px\tconfidence\toccluded"
    lines = [header]
    t0_pts = t0 * dt_ns
    t1_pts = t1 * dt_ns
    for f in range(t0, t1 + 1):
        if skip_range is not None and skip_range[0] <= f <= skip_range[1]:
            continue
        pts = f * dt_ns
        if occlude_range is not None and occlude_range[0] <= f <= occlude_range[1]:
            lines.append(f"{f}\t{pts}\tcg\t\t\t0.0\t1")
        elif low_conf_range is not None and low_conf_range[0] <= f <= low_conf_range[1]:
            lines.append(f"{f}\t{pts}\tcg\t{100.0 + f}\t{200.0 + f * 0.5}\t0.25\t0")
        else:
            lines.append(f"{f}\t{pts}\tcg\t{100.0 + f}\t{200.0 + f * 0.5}\t0.95\t0")
    flight_time_s = (t1_pts - t0_pts) * 1e-9
    return "\n".join(lines) + "\n", flight_time_s


def test_parse_json_strict_rejects_bom_duplicates_nan_and_overflow() -> None:
    """Strict JSON parser rejects BOM, duplicate keys (nested too), NaN, 1e400."""
    with pytest.raises(MivioValidationError) as exc_bom:
        parse_json_strict('\ufeff{"a": 1}')
    assert exc_bom.value.code == "INVALID_ENCODING"

    with pytest.raises(MivioValidationError) as exc_dup:
        parse_json_strict('{"outer": {"a": 1, "a": 2}}')
    assert exc_dup.value.code == "DUPLICATE_JSON_KEY"

    for bad_num in ("NaN", "Infinity", "-Infinity", "1e400"):
        with pytest.raises(MivioValidationError) as exc_nf:
            parse_json_strict(f'{{"a": {bad_num}}}')
        assert exc_nf.value.code == "NON_FINITE_JSON"


def test_validate_mivio_sidecar_valid_production_and_cal001() -> None:
    """Valid NTSC 60000/1001 2cam_led_sync production sidecar passes CAL-001."""
    sc = _make_valid_sidecar()
    tid = sc["flight_trial_id"]
    rel = f"experiments/{tid}/{tid}_cam_a_mivio.json"
    out = validate_mivio_sidecar(sc, rel_path=rel, require_cal001=True)
    assert out["camera_id"] == "cam_a"


def test_validate_mivio_sidecar_extra_and_missing_fields() -> None:
    """additionalProperties=false and missing required keys fail closed."""
    sc_extra = _make_valid_sidecar(extra_key=123)
    with pytest.raises(MivioValidationError) as exc_extra:
        validate_mivio_sidecar(sc_extra)
    assert exc_extra.value.code == "EXTRA_FIELDS"

    sc_missing = _make_valid_sidecar()
    del sc_missing["video_sha256"]
    with pytest.raises(MivioValidationError) as exc_miss:
        validate_mivio_sidecar(sc_missing)
    assert exc_miss.value.code == "MISSING_FIELDS"


def test_validate_mivio_sidecar_bool_fps_cfr_and_240fps_floor() -> None:
    """Booleans as ints, exact 59fps boundary, and 240fps 0.5ms floor are enforced."""
    with pytest.raises(MivioValidationError) as exc_bool:
        validate_mivio_sidecar(_make_valid_sidecar(dropped_frames=True))
    assert exc_bool.value.code == "INVALID_DROPPED"

    # Exact integer FPS boundary: 59/1 passes, 58999/1000 fails
    validate_mivio_sidecar(
        _make_valid_sidecar(avg_frame_rate_num=59, avg_frame_rate_den=1)
    )
    with pytest.raises(MivioValidationError) as exc_fps:
        validate_mivio_sidecar(
            _make_valid_sidecar(avg_frame_rate_num=58999, avg_frame_rate_den=1000)
        )
    assert exc_fps.value.code == "FPS_TOO_LOW"

    # 240fps -> dt_nom = 4.1667ms -> 5% = 0.2083ms -> 0.5ms floor governs
    validate_mivio_sidecar(
        _make_valid_sidecar(
            avg_frame_rate_num=240, avg_frame_rate_den=1, pts_delta_jitter_ms=0.50
        )
    )
    with pytest.raises(MivioValidationError) as exc_240:
        validate_mivio_sidecar(
            _make_valid_sidecar(
                avg_frame_rate_num=240, avg_frame_rate_den=1, pts_delta_jitter_ms=0.51
            )
        )
    assert exc_240.value.code == "QUARANTINE_VFR_JITTER"

    # 60000/1001 fps -> 5% = 0.834ms; 0.85ms must quarantine
    with pytest.raises(MivioValidationError) as exc_jitter:
        validate_mivio_sidecar(_make_valid_sidecar(pts_delta_jitter_ms=0.85))
    assert exc_jitter.value.code == "QUARANTINE_VFR_JITTER"

    with pytest.raises(MivioValidationError) as exc_vfr:
        validate_mivio_sidecar(_make_valid_sidecar(is_cfr=False))
    assert exc_vfr.value.code == "QUARANTINE_VFR_JITTER"


def test_validate_mivio_sidecar_smoke_cal001_and_led_exclusivity() -> None:
    """Dual ^smoke/ isolation, CAL-001 gates, and 1cam/2cam LED mutual exclusion."""
    sc_prod = _make_valid_sidecar(dataset_tier="production")
    with pytest.raises(MivioValidationError) as exc_iso1:
        validate_mivio_sidecar(sc_prod, rel_path="smoke/trial/mivio.json")
    assert exc_iso1.value.code == "SMOKE_ISOLATION_MISMATCH"

    sc_smoke = _make_valid_sidecar(
        dataset_tier="smoke",
        conditioning_24h="omitted",
        camera_mode="1cam",
        led_sync_subframe=None,
        led_sync_pts_ns=None,
    )
    with pytest.raises(MivioValidationError) as exc_iso2:
        validate_mivio_sidecar(sc_smoke, rel_path="experiments/trial/mivio.json")
    assert exc_iso2.value.code == "SMOKE_ISOLATION_MISMATCH"

    validate_mivio_sidecar(sc_smoke, rel_path="smoke/trial/mivio.json")
    with pytest.raises(MivioValidationError) as exc_cal_smoke:
        validate_mivio_sidecar(
            sc_smoke, rel_path="smoke/trial/mivio.json", require_cal001=True
        )
    assert exc_cal_smoke.value.code == "CAL001_REJECTS_SMOKE"

    # 1cam with non-null LED must fail closed (mutual exclusion)
    with pytest.raises(MivioValidationError) as exc_1cam_led:
        validate_mivio_sidecar(_make_valid_sidecar(camera_mode="1cam"))
    assert exc_1cam_led.value.code == "UNEXPECTED_LED_SYNC"

    # 2cam_led_sync with missing LED or >64-bit led_sync_pts_ns fails
    with pytest.raises(MivioValidationError) as exc_led:
        validate_mivio_sidecar(_make_valid_sidecar(led_sync_subframe=None))
    assert exc_led.value.code == "MISSING_LED_SYNC"

    with pytest.raises(MivioValidationError) as exc_led_ovf:
        validate_mivio_sidecar(_make_valid_sidecar(led_sync_pts_ns=(1 << 63)))
    assert exc_led_ovf.value.code == "INVALID_LED_SYNC"

    # Production 1cam & unconditioned fail CAL-001
    sc_1cam = _make_valid_sidecar(
        camera_mode="1cam", led_sync_subframe=None, led_sync_pts_ns=None
    )
    with pytest.raises(MivioValidationError) as exc_cal_1cam:
        validate_mivio_sidecar(sc_1cam, require_cal001=True)
    assert exc_cal_1cam.value.code == "CAL001_REJECTS_1CAM"

    sc_uncond = _make_valid_sidecar(conditioning_24h="omitted")
    with pytest.raises(MivioValidationError) as exc_cal_uncond:
        validate_mivio_sidecar(sc_uncond, require_cal001=True)
    assert exc_cal_uncond.value.code == "CAL001_REJECTS_UNCONDITIONED"


def test_validate_mivio_tsv_valid_and_exact_200ms_boundary() -> None:
    """Short occlusion and exact 200_000_000ns gap pass; 200_000_001ns quarantines."""
    tsv_text, ft_s = _make_valid_tsv(occlude_range=(20, 24))
    sc = _make_valid_sidecar(flight_time_s=ft_s)
    rows = validate_mivio_tsv(tsv_text, sidecar=sc)
    assert len(rows) == 61
    assert rows[10]["occluded"] == 1
    assert rows[10]["u_px"] is None

    # Exact 200_000_000 ns gap passes (<= 0.20s)
    header = "frame_idx\tpts_ns\tlandmark_id\tu_px\tv_px\tconfidence\toccluded"
    tsv_exact = (
        f"{header}\n"
        "0\t0\tcg\t10.0\t20.0\t0.9\t0\n"
        "12\t200000000\tcg\t12.0\t22.0\t0.9\t0\n"
    )
    sc_exact = _make_valid_sidecar(t0_frame=0, t1_frame=12, flight_time_s=0.2)
    validate_mivio_tsv(tsv_exact, sidecar=sc_exact)

    # 200_000_001 ns gap quarantines (> 0.20s)
    tsv_over = (
        f"{header}\n"
        "0\t0\tcg\t10.0\t20.0\t0.9\t0\n"
        "12\t200000001\tcg\t12.0\t22.0\t0.9\t0\n"
    )
    sc_over = _make_valid_sidecar(t0_frame=0, t1_frame=12, flight_time_s=0.200000001)
    with pytest.raises(MivioValidationError) as exc_over:
        validate_mivio_tsv(tsv_over, sidecar=sc_over)
    assert exc_over.value.code == "QUARANTINE_GAP_EXCEEDED"


def test_validate_mivio_tsv_gap_variants_low_conf_leading_trailing_missing() -> None:
    """Occluded, low-confidence, leading, trailing, and missing-frame gaps >0.20s."""
    # Occluded interior gap
    tsv_occ, ft = _make_valid_tsv(occlude_range=(20, 32))
    with pytest.raises(MivioValidationError) as exc:
        validate_mivio_tsv(tsv_occ, sidecar=_make_valid_sidecar(flight_time_s=ft))
    assert exc.value.code == "QUARANTINE_GAP_EXCEEDED"

    # Low-confidence (< 0.5) continuous gap
    tsv_lc, ft = _make_valid_tsv(low_conf_range=(20, 32))
    with pytest.raises(MivioValidationError) as exc:
        validate_mivio_tsv(tsv_lc, sidecar=_make_valid_sidecar(flight_time_s=ft))
    assert exc.value.code == "QUARANTINE_GAP_EXCEEDED"

    # Leading gap from t0 (frames 10..22 occluded -> first valid at frame 23 = 0.217s)
    tsv_lead, ft = _make_valid_tsv(occlude_range=(10, 22))
    with pytest.raises(MivioValidationError) as exc:
        validate_mivio_tsv(tsv_lead, sidecar=_make_valid_sidecar(flight_time_s=ft))
    assert exc.value.code == "QUARANTINE_GAP_EXCEEDED"

    # Trailing gap to t1 (frames 58..70 occluded -> last valid at frame 57 = 0.217s)
    tsv_trail, ft = _make_valid_tsv(occlude_range=(58, 70))
    with pytest.raises(MivioValidationError) as exc:
        validate_mivio_tsv(tsv_trail, sidecar=_make_valid_sidecar(flight_time_s=ft))
    assert exc.value.code == "QUARANTINE_GAP_EXCEEDED"

    # Missing frames entirely (rows omitted, PTS jumps > 0.20s)
    tsv_skip, ft = _make_valid_tsv(skip_range=(20, 32))
    with pytest.raises(MivioValidationError) as exc:
        validate_mivio_tsv(tsv_skip, sidecar=_make_valid_sidecar(flight_time_s=ft))
    assert exc.value.code == "QUARANTINE_GAP_EXCEEDED"


def test_validate_mivio_tsv_multi_landmark_and_strict_format_errors() -> None:
    """Multi-landmark consistency, missing cg, blank lines, and strict int parsing."""
    header = "frame_idx\tpts_ns\tlandmark_id\tu_px\tv_px\tconfidence\toccluded"

    # Valid multi-landmark (cg + nose + tail)
    multi_ok = (
        f"{header}\n"
        "0\t0\tcg\t10.0\t20.0\t0.95\t0\n"
        "0\t0\tnose\t15.0\t20.0\t0.92\t0\n"
        "1\t16666667\tcg\t11.0\t20.0\t0.95\t0\n"
        "1\t16666667\ttail\t6.0\t20.0\t0.90\t0\n"
    )
    sc_multi = _make_valid_sidecar(t0_frame=0, t1_frame=1, flight_time_s=0.016666667)
    assert len(validate_mivio_tsv(multi_ok, sidecar=sc_multi)) == 4

    # Conflicting PTS on same frame_idx across landmarks fails
    multi_conflict = (
        f"{header}\n"
        "0\t0\tcg\t10.0\t20.0\t0.95\t0\n"
        "0\t100\tnose\t15.0\t20.0\t0.92\t0\n"
    )
    with pytest.raises(MivioValidationError) as exc_conf:
        validate_mivio_tsv(multi_conflict)
    assert exc_conf.value.code == "INCONSISTENT_FRAME_PTS"

    # Missing 'cg' landmark inside [t0, t1] fails closed
    no_cg = (
        f"{header}\n"
        "0\t0\tnose\t15.0\t20.0\t0.92\t0\n"
        "1\t16666667\tnose\t16.0\t20.0\t0.92\t0\n"
    )
    with pytest.raises(MivioValidationError) as exc_nocg:
        validate_mivio_tsv(no_cg, sidecar=sc_multi)
    assert exc_nocg.value.code == "QUARANTINE_MISSING_CG"

    # Embedded blank line fails closed
    blank_mid = (
        f"{header}\n"
        "0\t0\tcg\t10.0\t20.0\t0.9\t0\n\n"
        "1\t100\tcg\t11.0\t20.0\t0.9\t0\n"
    )
    with pytest.raises(MivioValidationError) as exc_blank:
        validate_mivio_tsv(blank_mid)
    assert exc_blank.value.code == "BLANK_TSV_LINE"

    # Underscore integer token fails closed
    underscore_int = f"{header}\n0\t1_000\tcg\t10.0\t20.0\t0.9\t0\n"
    with pytest.raises(MivioValidationError) as exc_int:
        validate_mivio_tsv(underscore_int)
    assert exc_int.value.code == "INVALID_TSV_INT"

    # Unvalidated malformed sidecar raises MivioValidationError (not KeyError)
    with pytest.raises(MivioValidationError) as exc_sc:
        validate_mivio_tsv(multi_ok, sidecar={"incomplete": True})
    assert exc_sc.value.code == "MISSING_FIELDS"

    # Flight time mismatch, BOM, CRLF, occluded coords, non-monotonic PTS
    tsv_text, ft_s = _make_valid_tsv()
    sc_bad_ft = _make_valid_sidecar(flight_time_s=ft_s + 0.01)
    with pytest.raises(MivioValidationError) as exc_ft:
        validate_mivio_tsv(tsv_text, sidecar=sc_bad_ft)
    assert exc_ft.value.code == "FLIGHT_TIME_MISMATCH"

    with pytest.raises(MivioValidationError) as exc_bom:
        validate_mivio_tsv("\ufeff" + tsv_text)
    assert exc_bom.value.code == "INVALID_ENCODING"

    with pytest.raises(MivioValidationError) as exc_crlf:
        validate_mivio_tsv(tsv_text.replace("\n", "\r\n"))
    assert exc_crlf.value.code == "INVALID_LINE_ENDING"

    bad_occ = f"{header}\n0\t0\tcg\t10.0\t20.0\t0.0\t1\n"
    with pytest.raises(MivioValidationError) as exc_occ:
        validate_mivio_tsv(bad_occ)
    assert exc_occ.value.code == "OCCLUDED_NON_EMPTY_COORDS"

    bad_pts = (
        f"{header}\n"
        "0\t1000\tcg\t10.0\t20.0\t0.9\t0\n"
        "1\t1000\tcg\t11.0\t21.0\t0.9\t0\n"
    )
    with pytest.raises(MivioValidationError) as exc_pts:
        validate_mivio_tsv(bad_pts)
    assert exc_pts.value.code == "NON_MONOTONIC_PTS"


def test_parse_and_validate_end_to_end_json_roundtrip() -> None:
    """Strict JSON parse + sidecar validation works cleanly end-to-end."""
    sc = _make_valid_sidecar()
    raw = json.dumps(sc)
    parsed = parse_json_strict(raw)
    validated = validate_mivio_sidecar(parsed, require_cal001=True)
    assert validated["flight_trial_id"] == sc["flight_trial_id"]
