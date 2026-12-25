"""Minimal Compute PC runtime guards, atomic checkpoints, and quarantine."""

from __future__ import annotations

from milcy.runtime.checkpoint import (
    GpuLockBusyError,
    acquire_gpu_flock,
    atomic_write_bytes,
    atomic_write_json,
    fsync_dir,
)
from milcy.runtime.cli_guard import (
    DANGEROUS_ACTIONS,
    CliGuardError,
    authorize_dangerous_action,
    guard_write_access,
    redact_secrets,
)
from milcy.runtime.guards import (
    ErrorCounterTracker,
    HostTelemetry,
    SafetyDecision,
    SafetyFloorEvaluator,
    ThermalHysteresisMonitor,
)
from milcy.runtime.quarantine import (
    CandidateMetrics,
    ClassificationResult,
    QuarantineItem,
    QuarantineRetentionManager,
    classify_candidate,
    compute_robust_outlier_threshold,
)

__all__ = [
    "DANGEROUS_ACTIONS",
    "CandidateMetrics",
    "ClassificationResult",
    "CliGuardError",
    "ErrorCounterTracker",
    "GpuLockBusyError",
    "HostTelemetry",
    "QuarantineItem",
    "QuarantineRetentionManager",
    "SafetyDecision",
    "SafetyFloorEvaluator",
    "ThermalHysteresisMonitor",
    "acquire_gpu_flock",
    "atomic_write_bytes",
    "atomic_write_json",
    "authorize_dangerous_action",
    "classify_candidate",
    "compute_robust_outlier_threshold",
    "fsync_dir",
    "guard_write_access",
    "redact_secrets",
]
