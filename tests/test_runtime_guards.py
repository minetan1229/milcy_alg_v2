"""Unit tests for T-13b runtime guards, atomic checkpoints, and anomaly quarantine."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

import pytest

from milcy.runtime import (
    CandidateMetrics,
    CliGuardError,
    ErrorCounterTracker,
    GpuLockBusyError,
    HostTelemetry,
    QuarantineItem,
    QuarantineRetentionManager,
    SafetyFloorEvaluator,
    ThermalHysteresisMonitor,
    acquire_gpu_flock,
    atomic_write_json,
    authorize_dangerous_action,
    classify_candidate,
    compute_robust_outlier_threshold,
    guard_write_access,
    redact_secrets,
)

_GIB = 1024**3


def test_atomic_write_json_and_symlink_rejection(tmp_path: Path) -> None:
    """Atomic JSON write persists cleanly, supports 0444, rejects NaN and symlinks."""
    target = tmp_path / "ckpt" / "state.json"
    atomic_write_json(target, {"step": 42, "ok": True}, read_only=True)
    assert json.loads(target.read_text(encoding="utf-8")) == {"ok": True, "step": 42}
    assert stat.S_IMODE(target.stat().st_mode) == 0o444

    with pytest.raises(ValueError):
        atomic_write_json(tmp_path / "nan.json", {"x": float("nan")})

    sym = tmp_path / "sym.json"
    sym.symlink_to(target)
    with pytest.raises(ValueError, match="symlink"):
        atomic_write_json(sym, {"step": 1})


def test_acquire_gpu_flock_exclusive_immutable_and_rejects_symlink(
    tmp_path: Path,
) -> None:
    """GPU flock is exclusive, never unlinks the lockfile, and rejects symlinks."""
    lock_file = tmp_path / "gpu_sm89.lock"
    with acquire_gpu_flock(lock_file):
        assert lock_file.is_file()
        with pytest.raises(GpuLockBusyError), acquire_gpu_flock(lock_file):
            pass
    # Lockfile itself must remain intact after release
    assert lock_file.is_file()

    sym_lock = tmp_path / "sym.lock"
    sym_lock.symlink_to(lock_file)
    with pytest.raises(OSError), acquire_gpu_flock(sym_lock):
        pass


def test_thermal_hysteresis_80_85_75_60s_timer_reset_and_sensor_fallback() -> None:
    """Enforces 80/77 throttle, 85->75x60s reset, sensor pause reset, and 1x halve."""
    mon = ThermalHysteresisMonitor()
    assert mon.update(79.0, 0.0)[0] == "normal"
    assert mon.update(80.0, 1.0)[0] == "throttle"
    assert mon.update(78.0, 2.0)[0] == "throttle"
    assert mon.update(77.0, 3.0)[0] == "normal"

    # Trigger pause at 85C
    assert mon.update(85.0, 10.0)[0] == "pause"
    # Drop to 75C for 59s -> still paused
    assert mon.update(75.0, 20.0)[0] == "pause"
    assert mon.update(74.0, 79.0)[0] == "pause"
    # Spike above 75C resets the 60s timer!
    assert mon.update(75.5, 80.0)[0] == "pause"
    assert mon.update(75.0, 81.0)[0] == "pause"
    # Sensor outage during pause MUST reset cool_since_s (never fail-open resume)
    act_none, w1, warns1 = mon.update(None, 120.0, current_workers=8)
    assert act_none == "pause" and w1 == 4 and len(warns1) == 1
    assert mon.state.cool_since_s is None
    # After sensor returns at t=125, must wait full 60s again
    assert mon.update(74.0, 125.0, current_workers=4)[0] == "pause"
    # Backward clock jump resets timer safely
    act_jump, _, warns_jump = mon.update(74.0, 120.0, current_workers=4)
    assert act_jump == "pause" and "MONOTONIC_CLOCK_BACKWARD_JUMP" in warns_jump
    assert mon.update(74.0, 179.0, current_workers=4)[0] == "pause"
    assert mon.update(74.0, 180.0, current_workers=4)[0] == "normal"

    # Subsequent sensor outage does NOT halve workers a second time
    _, w2, warns2 = mon.update(None, 201.0, current_workers=4)
    assert w2 == 4 and "already clamped" in warns2[0]


def test_safety_floor_evaluator_oom_ssd_and_ac_power() -> None:
    """Safety floors trigger on RAM/VRAM OOM, profile SSD floor, AC loss & bad bytes."""
    ev = SafetyFloorEvaluator()

    ok_snap = HostTelemetry(
        now_monotonic_s=0.0,
        profile="dedicated",
        gpu_temp_c=65.0,
        ram_free_bytes=8 * _GIB,
        vram_free_bytes=4 * _GIB,
        ssd_free_bytes=100 * _GIB,
        ssd_total_bytes=800 * _GIB,
        power_state="ac",
    )
    dec_ok = ev.evaluate(ok_snap)
    assert not dec_ok.should_pause and not dec_ok.emergency_flush_30s

    # Battery triggers emergency 30s flush
    dec_bat = ev.evaluate(
        HostTelemetry(**{**ok_snap.__dict__, "power_state": "battery"})
    )
    assert dec_bat.should_pause and dec_bat.emergency_flush_30s
    assert "AC_POWER_LOST_EMERGENCY_FLUSH" in dec_bat.reasons

    # Dedicated SSD floor: max(50 GiB, 3% of 800 GiB = 24 GiB) = 50 GiB
    dec_ssd = ev.evaluate(
        HostTelemetry(**{**ok_snap.__dict__, "ssd_free_bytes": 49 * _GIB})
    )
    assert dec_ssd.should_pause and "SSD_FREE_FLOOR" in dec_ssd.reasons

    # Interactive SSD floor dynamic 3% dominance: 1 TiB -> 3% = ~30.72 GiB > 20 GiB
    dec_inter_3pct = ev.evaluate(
        HostTelemetry(
            **{
                **ok_snap.__dict__,
                "profile": "interactive",
                "ssd_total_bytes": 1024 * _GIB,
                "ssd_free_bytes": 25 * _GIB,
            }
        )
    )
    assert dec_inter_3pct.should_pause and "SSD_FREE_FLOOR" in dec_inter_3pct.reasons

    # Negative / impossible telemetry fails closed with INVALID_TELEMETRY
    dec_bad = ev.evaluate(
        HostTelemetry(**{**ok_snap.__dict__, "ssd_free_bytes": 900 * _GIB})
    )
    assert dec_bad.should_pause and "INVALID_TELEMETRY" in dec_bad.reasons

    # OOM floor: RAM < 2 GiB, VRAM < 0.5 GiB
    dec_oom = ev.evaluate(
        HostTelemetry(
            **{
                **ok_snap.__dict__,
                "ram_free_bytes": _GIB,
                "vram_free_bytes": _GIB // 4,
            }
        )
    )
    assert "RAM_OOM_FLOOR" in dec_oom.reasons
    assert "VRAM_OOM_FLOOR" in dec_oom.reasons


def test_two_stream_error_counters_isolated() -> None:
    """System errors, domain init wipeout (1000/600s), and steady 200-window >=98%."""
    tracker = ErrorCounterTracker()

    # 4 consecutive system errors do not pause; 5th pauses
    for _ in range(4):
        assert tracker.record_system_outcome(is_error=True)[0] is False
    pause, reason = tracker.record_system_outcome(is_error=True)
    assert pause and reason == "SYS_ERROR_CONSECUTIVE_5"

    # Window rate: 5 errors out of 20 (25% > 20%) pauses, but not before 20 samples
    t2 = ErrorCounterTracker()
    for i in range(19):
        is_err = i in {0, 4, 8, 12, 16}  # 5 errors, no 5-streak
        assert t2.record_system_outcome(is_error=is_err)[0] is False
    pause2, reason2 = t2.record_system_outcome(is_error=False)
    assert pause2 and reason2 == "SYS_ERROR_WINDOW_GT_20PCT"

    # Init phase: 999 rejects before 600s ok; 1000th triggers DOMAIN_INIT_WIPEOUT
    t_init = ErrorCounterTracker()
    for _ in range(999):
        p_i, _ = t_init.record_domain_outcome(is_rejected=True, now_monotonic_s=0.1)
        assert p_i is False
    p_init, r_init = t_init.record_domain_outcome(is_rejected=True, now_monotonic_s=0.2)
    assert p_init and r_init == "DOMAIN_INIT_WIPEOUT"

    # Init phase 600s elapsed wipeout
    t_init_time = ErrorCounterTracker()
    p_t0, _ = t_init_time.record_domain_outcome(is_rejected=True, now_monotonic_s=10.0)
    assert p_t0 is False
    p_t, r_t = t_init_time.record_domain_outcome(
        is_rejected=True, now_monotonic_s=610.0
    )
    assert p_t and r_t == "DOMAIN_INIT_WIPEOUT"

    # Transition False -> True clears dom_window so init rejects don't trip steady >=98%
    t_trans = ErrorCounterTracker()
    for _ in range(250):
        p_tr, _ = t_trans.record_domain_outcome(is_rejected=True, now_monotonic_s=1.0)
        assert p_tr is False
    p_ok, _ = t_trans.record_domain_outcome(is_rejected=False, now_monotonic_s=2.0)
    assert p_ok is False and len(t_trans.dom_window) == 1
    p_after, _ = t_trans.record_domain_outcome(is_rejected=True, now_monotonic_s=3.0)
    assert p_after is False

    # Steady 200-window >= 98% (195/200 = 97.5% ok; 196/200 = 98% pauses, no 100-streak)
    t_win = ErrorCounterTracker()
    p_w0, _ = t_win.record_domain_outcome(is_rejected=False, now_monotonic_s=0.0)
    assert p_w0 is False
    # 5 valid spaced every 40 steps -> 195 rejects in 200 (never >=100 consecutive)
    for i in range(199):
        is_rej = i not in {39, 79, 119, 159}
        p_w, _ = t_win.record_domain_outcome(
            is_rejected=is_rej, now_monotonic_s=float(i + 1)
        )
        assert p_w is False
    # Next reject pushes out the first False (index 0) -> 196/200 == 98%
    p_98, r_98 = t_win.record_domain_outcome(is_rejected=True, now_monotonic_s=201.0)
    assert p_98 and r_98 == "DOMAIN_WINDOW_GE_98PCT_REJECTS"
    assert t_win.sys_consecutive == 0


def test_quarantine_3_lanes_mad_floor_nan_safe_ld_and_pending_backpressure() -> None:
    """3-lane classification, MAD floor, real_best cap, C_D<=0 & retention priority."""
    # Warmup < 200 (even with NaNs padded) returns None
    assert compute_robust_outlier_threshold([1.0] * 199 + [float("nan")]) is None
    # Constant archive (MAD == 0) uses eps_floor=1e-3 -> 1.0 + 5*1e-3 = 1.005
    scores = [1.0] * 200
    thresh = compute_robust_outlier_threshold(scores, eps_floor=1e-3)
    assert thresh == pytest.approx(1.005)
    # 1.25 * real_best cap binds when smaller than MAD threshold
    capped = compute_robust_outlier_threshold(scores, eps_floor=0.5, real_best=1.0)
    assert capped == pytest.approx(1.25)

    # Outlier candidate -> needs_review
    res_out = classify_candidate(
        CandidateMetrics("c1", score=1.01, ld_ratio=8.0, cd=0.05),
        normal_scores=scores,
    )
    assert res_out.lane == "needs_review" and not res_out.hard_quarantine

    # L/D > 15 warns (normal), L/D > 25 or C_D <= 0 hard-quarantines, NaN auto-rejects
    res_warn = classify_candidate(
        CandidateMetrics("c2", score=1.0, ld_ratio=16.0, cd=0.05),
        normal_scores=scores,
    )
    assert res_warn.lane == "normal" and "LD_GT_15_WARN" in res_warn.warnings

    res_hq = classify_candidate(
        CandidateMetrics("c3", score=1.0, ld_ratio=26.0, cd=0.05),
        normal_scores=scores,
    )
    assert res_hq.lane == "needs_review" and res_hq.hard_quarantine

    for bad_cd in (0.0, -0.01):
        res_cd = classify_candidate(
            CandidateMetrics("cd_bad", score=1.0, ld_ratio=8.0, cd=bad_cd),
            normal_scores=scores,
        )
        assert res_cd.lane == "needs_review" and res_cd.hard_quarantine
        assert "CD_NON_POSITIVE_HARD_QUARANTINE" in res_cd.reasons

    res_nan = classify_candidate(
        CandidateMetrics("c4", score=1.0, ld_ratio=float("nan"), cd=0.05),
        normal_scores=scores,
    )
    assert res_nan.lane == "auto_rejected" and res_nan.hard_quarantine

    # Retention: evicts resolved before smoke, NEVER deletes prod pending
    mgr = QuarantineRetentionManager(max_items=2, max_bytes=1000)
    smoke_item = QuarantineItem("s1", 300, "pending", 1, is_smoke=True)
    assert mgr.add_and_enforce(smoke_item) == ([], False)
    assert mgr.add_and_enforce(QuarantineItem("r1", 300, "resolved", 2)) == ([], False)
    # 3rd item evicts 'r1' (resolved) BEFORE older 's1' (smoke pending)
    deleted_r, bp_r = mgr.add_and_enforce(QuarantineItem("p1", 300, "pending", 3))
    assert deleted_r == ["r1"] and bp_r is False
    # 4th item evicts 's1' (smoke) -> prod pending ('p1','p2') hits max_items=2
    deleted_s, bp_s = mgr.add_and_enforce(QuarantineItem("p2", 300, "pending", 4))
    assert deleted_s == ["s1"] and bp_s is True
    # Adding 5th prod pending item NEVER deletes p1/p2
    deleted_p, bp_p = mgr.add_and_enforce(QuarantineItem("p3", 300, "pending", 5))
    assert deleted_p == [] and bp_p is True
    assert {it.item_id for it in mgr.items} == {"p1", "p2", "p3"}

    with pytest.raises(ValueError, match="duplicate"):
        mgr.add_and_enforce(QuarantineItem("p1", 10, "pending", 6))
    with pytest.raises(ValueError, match="size_bytes"):
        mgr.add_and_enforce(QuarantineItem("neg", -1, "pending", 7))


def test_cli_guard_fail_closed_and_redacted_audit_log(tmp_path: Path) -> None:
    """Blocks readonly/unsafe/non-bool/symlink states; redacts & appends audit log."""
    with pytest.raises(CliGuardError) as exc_ro:
        guard_write_access("replica_readonly")
    assert exc_ro.value.code == "READONLY_NODE_WRITE_BLOCKED"

    # Blocked while RUNNING
    with pytest.raises(CliGuardError) as exc_run:
        authorize_dangerous_action(
            node_role="primary",
            engine_state="RUNNING",
            checkpoint_flushed=True,
            gpu_lock_held=False,
            actor="user",
            action_type="open_held_out",
            target_id="sky_king",
            reason_or_diff="final 1-shot eval",
            confirmed=True,
        )
    assert exc_run.value.code == "ENGINE_NOT_STOPPED"

    # Blocked when IDLE but GPU lock still held
    with pytest.raises(CliGuardError) as exc_lock:
        authorize_dangerous_action(
            node_role="primary",
            engine_state="IDLE",
            checkpoint_flushed=False,
            gpu_lock_held=True,
            actor="user",
            action_type="promote_branch",
            target_id="b1",
            reason_or_diff="promote",
            confirmed=True,
        )
    assert exc_lock.value.code == "UNSAFE_STOPPED_STATE"

    # Blocked when confirmed is truthy string instead of strict True
    with pytest.raises(CliGuardError) as exc_conf:
        authorize_dangerous_action(
            node_role="primary",
            engine_state="IDLE",
            checkpoint_flushed=True,
            gpu_lock_held=False,
            actor="user",
            action_type="promote_branch",
            target_id="b1",
            reason_or_diff="promote",
            confirmed="yes",  # type: ignore[arg-type]
        )
    assert exc_conf.value.code == "CONFIRMATION_REQUIRED"

    # Authorized actions append 2 redacted 6-field JSONL audit entries
    audit_path = tmp_path / "audit.jsonl"
    fake_pat = "ghp_" + "B" * 36
    entry1 = authorize_dangerous_action(
        node_role="primary",
        engine_state="STOPPED",
        checkpoint_flushed=True,
        gpu_lock_held=False,
        actor="/home/alice",
        action_type="promote_branch",
        target_id="branch_01",
        reason_or_diff=f"promote from 192.168.1.10 token={fake_pat}",
        confirmed=True,
        audit_log_path=audit_path,
    )
    entry2 = authorize_dangerous_action(
        node_role="primary",
        engine_state="IDLE",
        checkpoint_flushed=False,
        gpu_lock_held=False,
        actor="/Users/bob",
        action_type="unfreeze",
        target_id="branch_01",
        reason_or_diff=(
            "https://bob:pass123@host.local/path Bearer eyJhbGciOiJIUzI1NiJ9"
        ),
        confirmed=True,
        audit_log_path=audit_path,
    )
    assert entry1["result"] == "AUTHORIZED" and entry2["result"] == "AUTHORIZED"
    assert "[REDACTED_HOME]" in entry1["actor"]
    assert "[REDACTED_HOME]" in entry2["actor"]
    assert "[REDACTED_PRIVATE_IP]" in entry1["reason_or_diff"]
    assert "pass123" not in entry2["reason_or_diff"]
    assert "[REDACTED_AUTH_HEADER]" in entry2["reason_or_diff"]
    lines = audit_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2 and fake_pat not in lines[0]
    assert os.stat(audit_path).st_mode & 0o777 == 0o600

    # Symlink audit log must be rejected fail-closed
    sym_audit = tmp_path / "sym_audit.jsonl"
    sym_audit.symlink_to(audit_path)
    with pytest.raises(CliGuardError) as exc_sym:
        authorize_dangerous_action(
            node_role="primary",
            engine_state="IDLE",
            checkpoint_flushed=True,
            gpu_lock_held=False,
            actor="alice",
            action_type="unfreeze",
            target_id="b1",
            reason_or_diff="test",
            confirmed=True,
            audit_log_path=sym_audit,
        )
    assert exc_sym.value.code == "AUDIT_LOG_SYMLINK"

    # Direct redaction check for PEM key, pre-signed URL query, webhook & API_KEY
    pem = "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAK\n-----END RSA PRIVATE KEY-----"
    red = redact_secrets(
        f"{pem} API_KEY=supersecret "
        "https://storage.example.com/obj?X-Amz-Signature=sigval "
        "https://discord.com/api/webhooks/123/abc"
    )
    assert "[REDACTED_PRIVATE_KEY]" in red
    assert "supersecret" not in red and "sigval" not in red
    assert "[REDACTED_WEBHOOK_URL]" in red
