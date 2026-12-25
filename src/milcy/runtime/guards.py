"""Runtime safety floors and 2-stream error counters (REQ-RES-002, REQ-OPS-004).

Implements T-08 section 4.1 & 4.2:
- GPU thermal hysteresis:
  - >= 80C: throttle; <= 77C: unthrottle.
  - >= 85C (or continuous thermal throttling): pause; resume ONLY after staying
    <= 75C continuously for >= 60s (any spike > 75C or sensor outage resets timer).
  - Sensor unavailable: halve worker count ONCE (clamped to >= 1) + warn.
- OOM floor: RAM free < 2.0 GiB or VRAM free < 0.5 GiB -> stop/pause.
- SSD free floor (fixed denominator = total SSD bytes):
  - interactive: max(20 GiB, 3% of total)
  - dedicated: max(50 GiB, 3% of total)
- AC power removal guard with power_source_policy in {assume_ac, unknown_warn, ignore}.
- 2-stream error counter separation (system errors vs domain/physics rejections).
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field
from typing import Literal

ProfileName = Literal["interactive", "dedicated"]
PowerPolicy = Literal["assume_ac", "unknown_warn", "ignore"]
PowerState = Literal["ac", "battery", "unknown"]
ThermalAction = Literal["normal", "throttle", "pause"]

_GIB = 1024**3


@dataclass
class ThermalState:
    action: ThermalAction = "normal"
    cool_since_s: float | None = None
    sensor_fallback_applied: bool = False


class ThermalHysteresisMonitor:
    """Stateful GPU thermal hysteresis monitor per T-08 section 4.1."""

    def __init__(
        self,
        *,
        throttle_c: float = 80.0,
        unthrottle_c: float = 77.0,
        pause_c: float = 85.0,
        resume_c: float = 75.0,
        resume_hold_s: float = 60.0,
    ) -> None:
        self.throttle_c = throttle_c
        self.unthrottle_c = unthrottle_c
        self.pause_c = pause_c
        self.resume_c = resume_c
        self.resume_hold_s = resume_hold_s
        self.state = ThermalState()

    def update(
        self,
        temp_c: float | None,
        now_monotonic_s: float,
        *,
        current_workers: int = 1,
        continuous_hw_throttle: bool = False,
    ) -> tuple[ThermalAction, int, list[str]]:
        """Evaluate thermal reading and return (action, target_workers, warnings)."""
        warnings: list[str] = []
        workers = max(1, current_workers)

        if not math.isfinite(now_monotonic_s):
            self.state.cool_since_s = None
            warnings.append("NON_FINITE_MONOTONIC_CLOCK")
            return self.state.action, workers, warnings

        if temp_c is None or not math.isfinite(temp_c):
            # Never allow a sensor outage during pause to resume fail-open.
            self.state.cool_since_s = None
            if not self.state.sensor_fallback_applied:
                workers = max(1, workers // 2)
                self.state.sensor_fallback_applied = True
                warnings.append(
                    "GPU thermal sensor unavailable; halved workers once "
                    f"to {workers}"
                )
            else:
                warnings.append("GPU thermal sensor unavailable (already clamped)")
            return self.state.action, workers, warnings

        if temp_c >= self.pause_c or continuous_hw_throttle:
            self.state.action = "pause"
            self.state.cool_since_s = None
            return "pause", workers, warnings

        if self.state.action == "pause":
            if temp_c <= self.resume_c:
                if self.state.cool_since_s is None:
                    self.state.cool_since_s = now_monotonic_s
                elif now_monotonic_s < self.state.cool_since_s:
                    self.state.cool_since_s = now_monotonic_s
                    warnings.append("MONOTONIC_CLOCK_BACKWARD_JUMP")
                elif (now_monotonic_s - self.state.cool_since_s) >= self.resume_hold_s:
                    self.state.action = "normal"
                    self.state.cool_since_s = None
                    return "normal", workers, warnings
            else:
                # Any excursion above 75C resets the 60s hold timer
                self.state.cool_since_s = None
            return "pause", workers, warnings

        if temp_c >= self.throttle_c:
            self.state.action = "throttle"
        elif self.state.action == "throttle" and temp_c <= self.unthrottle_c:
            self.state.action = "normal"

        return self.state.action, workers, warnings


@dataclass(frozen=True)
class HostTelemetry:
    """Snapshot of host resource telemetry for safety floor evaluation."""

    now_monotonic_s: float
    profile: ProfileName
    gpu_temp_c: float | None
    ram_free_bytes: int
    vram_free_bytes: int
    ssd_free_bytes: int
    ssd_total_bytes: int
    power_state: PowerState
    power_policy: PowerPolicy = "unknown_warn"
    current_workers: int = 1
    continuous_hw_throttle: bool = False


@dataclass(frozen=True)
class SafetyDecision:
    should_pause: bool
    should_throttle: bool
    emergency_flush_30s: bool
    target_workers: int
    reasons: tuple[str, ...] = field(default_factory=tuple)
    warnings: tuple[str, ...] = field(default_factory=tuple)


class SafetyFloorEvaluator:
    """Evaluates all 4 non-overridable absolute safety floors (T-08 section 4.1)."""

    def __init__(self, thermal_monitor: ThermalHysteresisMonitor | None = None) -> None:
        self.thermal = thermal_monitor or ThermalHysteresisMonitor()

    def evaluate(self, snap: HostTelemetry) -> SafetyDecision:
        if snap.profile not in {"interactive", "dedicated"}:
            raise ValueError(f"invalid profile: {snap.profile!r}")
        if snap.power_policy not in {"assume_ac", "unknown_warn", "ignore"}:
            raise ValueError(f"invalid power_policy: {snap.power_policy!r}")
        if snap.ssd_total_bytes <= 0:
            raise ValueError("ssd_total_bytes must be > 0")

        reasons: list[str] = []
        warnings: list[str] = []
        should_pause = False
        should_throttle = False
        emergency_flush = False

        # 0. Telemetry sanity (fail-closed on negative or impossible byte readings)
        if (
            snap.ram_free_bytes < 0
            or snap.vram_free_bytes < 0
            or snap.ssd_free_bytes < 0
            or snap.ssd_free_bytes > snap.ssd_total_bytes
        ):
            should_pause = True
            reasons.append("INVALID_TELEMETRY")

        # 1. GPU thermal hysteresis
        t_action, target_workers, t_warns = self.thermal.update(
            snap.gpu_temp_c,
            snap.now_monotonic_s,
            current_workers=snap.current_workers,
            continuous_hw_throttle=snap.continuous_hw_throttle,
        )
        warnings.extend(t_warns)
        if t_action == "pause":
            should_pause = True
            reasons.append("GPU_THERMAL_PAUSE")
        elif t_action == "throttle":
            should_throttle = True
            reasons.append("GPU_THERMAL_THROTTLE")

        # 2. OOM floor: RAM < 2 GiB or VRAM < 0.5 GiB
        if snap.ram_free_bytes < 2 * _GIB:
            should_pause = True
            reasons.append("RAM_OOM_FLOOR")
        if snap.vram_free_bytes < (_GIB // 2):
            should_pause = True
            reasons.append("VRAM_OOM_FLOOR")

        # 3. SSD floor (exact integer 3%, fixed denominator = ssd_total_bytes)
        min_abs = 20 * _GIB if snap.profile == "interactive" else 50 * _GIB
        ssd_floor = max(min_abs, (snap.ssd_total_bytes * 3) // 100)
        if snap.ssd_free_bytes < ssd_floor:
            should_pause = True
            reasons.append("SSD_FREE_FLOOR")

        # 4. AC power removal safety stop
        if snap.power_policy != "ignore":
            if snap.power_state == "battery":
                should_pause = True
                emergency_flush = True
                reasons.append("AC_POWER_LOST_EMERGENCY_FLUSH")
            elif snap.power_state == "unknown" and snap.power_policy == "unknown_warn":
                warnings.append("POWER_STATE_UNKNOWN")

        return SafetyDecision(
            should_pause=should_pause,
            should_throttle=should_throttle,
            emergency_flush_30s=emergency_flush,
            target_workers=target_workers,
            reasons=tuple(reasons),
            warnings=tuple(warnings),
        )


class ErrorCounterTracker:
    """2-stream error separation: system/runtime errors vs domain rejections."""

    def __init__(self) -> None:
        self.sys_consecutive: int = 0
        self.sys_window: deque[bool] = deque(maxlen=20)

        self.has_found_valid: bool = False
        self.init_reject_start_s: float | None = None
        self.dom_consecutive_rejects: int = 0
        self.dom_window: deque[bool] = deque(maxlen=200)

    def record_system_outcome(self, *, is_error: bool) -> tuple[bool, str | None]:
        """Record a runtime/system outcome. Returns (should_pause, reason)."""
        self.sys_window.append(is_error)
        if is_error:
            self.sys_consecutive += 1
        else:
            self.sys_consecutive = 0

        if self.sys_consecutive >= 5:
            return True, "SYS_ERROR_CONSECUTIVE_5"
        if len(self.sys_window) == 20:
            err_rate = sum(self.sys_window) / 20.0
            if err_rate > 0.20:
                return True, "SYS_ERROR_WINDOW_GT_20PCT"
        return False, None

    def record_domain_outcome(
        self,
        *,
        is_rejected: bool,
        now_monotonic_s: float,
    ) -> tuple[bool, str | None]:
        """Record a domain/physics evaluation outcome (never mixed with sys errors)."""
        if not math.isfinite(now_monotonic_s):
            raise ValueError("now_monotonic_s must be finite")

        if not is_rejected:
            if not self.has_found_valid:
                self.has_found_valid = True
                self.init_reject_start_s = None
                self.dom_window.clear()
            self.dom_consecutive_rejects = 0
            self.dom_window.append(False)
            return False, None

        self.dom_consecutive_rejects += 1
        self.dom_window.append(True)

        if not self.has_found_valid:
            if self.init_reject_start_s is None:
                self.init_reject_start_s = now_monotonic_s
            elapsed = now_monotonic_s - self.init_reject_start_s
            if self.dom_consecutive_rejects >= 1000 or elapsed >= 600.0:
                return True, "DOMAIN_INIT_WIPEOUT"
            return False, None

        if self.dom_consecutive_rejects >= 100:
            return True, "DOMAIN_CONSECUTIVE_100_REJECTS"
        if len(self.dom_window) == 200 and (sum(self.dom_window) / 200.0) >= 0.98:
            return True, "DOMAIN_WINDOW_GE_98PCT_REJECTS"
        return False, None

    def reset_domain_counters_after_review(self) -> None:
        """Explicitly reset domain rejection counters after human review."""
        self.dom_consecutive_rejects = 0
        self.dom_window.clear()
        self.init_reject_start_s = None
