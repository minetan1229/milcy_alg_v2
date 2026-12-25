"""3-lane anomaly quarantine, NaN-safe L/D sanity & backpressure (REQ-OPS-003).

Implements T-08 section 5.2:
- 3 lanes: ``normal``, ``auto_rejected``, ``needs_review``.
- Robust outlier threshold after >= 200 finite normal warmup evaluations:
  ``min(median + 5 * max(1.4826 * MAD, eps_floor), 1.25 * real_best)``
  (when ``real_best`` is None, uses only the robust MAD threshold).
- NaN-safe 2-stage low-Re paper airplane sanity:
  - Hard Quarantine: ``not (ld <= 25.0)`` or ``not (cd > 0.0)`` or non-finite or
    Gate B failure or AoA out of range.
  - Warn: ``ld > 15.0``.
- Quarantine evidence retention (500 MB / 200 items):
  - Auto-rotation prioritizes ``resolved`` / ``rejected`` before ``is_smoke``.
  - Production ``pending`` items are NEVER auto-deleted; reaching capacity triggers
    ``backpressure_pause=True`` until human review clears them.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from statistics import median
from typing import Literal

Lane = Literal["normal", "auto_rejected", "needs_review"]
ReviewStatus = Literal["pending", "resolved", "rejected"]


@dataclass(frozen=True)
class CandidateMetrics:
    candidate_id: str
    score: float
    ld_ratio: float
    cd: float
    gate_b_passed: bool = True
    topology_valid: bool = True
    aoa_in_range: bool = True


@dataclass(frozen=True)
class ClassificationResult:
    lane: Lane
    hard_quarantine: bool
    warnings: tuple[str, ...]
    reasons: tuple[str, ...]


@dataclass
class QuarantineItem:
    item_id: str
    size_bytes: int
    status: ReviewStatus
    created_seq: int
    is_smoke: bool = False


def compute_robust_outlier_threshold(
    normal_scores: list[float],
    *,
    warmup_min: int = 200,
    eps_floor: float = 1e-3,
    real_best: float | None = None,
) -> float | None:
    """Compute ``median + 5*max(1.4826*MAD, eps_floor)`` (cap: 1.25*real_best)."""
    if warmup_min < 1:
        raise ValueError("warmup_min must be >= 1")
    if not math.isfinite(eps_floor) or eps_floor <= 0.0:
        raise ValueError("eps_floor must be finite and > 0")
    if real_best is not None and (not math.isfinite(real_best) or real_best <= 0.0):
        raise ValueError("real_best must be finite and > 0 when provided")

    finite_scores = [x for x in normal_scores if math.isfinite(x)]
    if len(finite_scores) < warmup_min:
        return None
    med = float(median(finite_scores))
    abs_devs = [abs(x - med) for x in finite_scores]
    mad = float(median(abs_devs))
    sigma_robust = max(1.4826 * mad, eps_floor)
    mad_thresh = med + 5.0 * sigma_robust
    if real_best is not None:
        return min(mad_thresh, 1.25 * real_best)
    return mad_thresh


def classify_candidate(
    metrics: CandidateMetrics,
    *,
    normal_scores: list[float],
    warmup_min: int = 200,
    eps_floor: float = 1e-3,
    real_best: float | None = None,
) -> ClassificationResult:
    """Classify an evaluated candidate into normal / auto_rejected / needs_review."""
    reasons: list[str] = []
    warnings: list[str] = []

    if not metrics.topology_valid:
        reasons.append("TOPOLOGY_INVALID")
    if not metrics.gate_b_passed:
        reasons.append("GATE_B_FAILED")
    if not math.isfinite(metrics.score):
        reasons.append("NON_FINITE_SCORE")
    if not math.isfinite(metrics.ld_ratio) or not math.isfinite(metrics.cd):
        reasons.append("NON_FINITE_AERO")

    if reasons:
        return ClassificationResult(
            lane="auto_rejected",
            hard_quarantine=True,
            warnings=tuple(warnings),
            reasons=tuple(reasons),
        )

    # NaN-safe 2-stage low-Re sanity
    hard_q = False
    if not (metrics.ld_ratio <= 25.0):
        hard_q = True
        reasons.append("LD_GT_25_HARD_QUARANTINE")
    if not (metrics.cd > 0.0):
        hard_q = True
        reasons.append("CD_NON_POSITIVE_HARD_QUARANTINE")
    if not metrics.aoa_in_range:
        hard_q = True
        reasons.append("AOA_OUT_OF_RANGE_HARD_QUARANTINE")

    if metrics.ld_ratio > 15.0:
        warnings.append("LD_GT_15_WARN")

    thresh = compute_robust_outlier_threshold(
        normal_scores,
        warmup_min=warmup_min,
        eps_floor=eps_floor,
        real_best=real_best,
    )
    is_outlier = thresh is not None and metrics.score > thresh
    if is_outlier:
        reasons.append("ROBUST_OUTLIER_THRESHOLD_EXCEEDED")

    if hard_q or is_outlier:
        return ClassificationResult(
            lane="needs_review",
            hard_quarantine=hard_q,
            warnings=tuple(warnings),
            reasons=tuple(reasons),
        )

    return ClassificationResult(
        lane="normal",
        hard_quarantine=False,
        warnings=tuple(warnings),
        reasons=(),
    )


class QuarantineRetentionManager:
    """Enforces 500MB/200-item retention with pending non-deletion & backpressure."""

    def __init__(
        self,
        *,
        max_items: int = 200,
        max_bytes: int = 500 * 1024 * 1024,
    ) -> None:
        if max_items < 1:
            raise ValueError("max_items must be >= 1")
        if max_bytes < 1:
            raise ValueError("max_bytes must be >= 1")
        self.max_items = max_items
        self.max_bytes = max_bytes
        self.items: list[QuarantineItem] = []

    def total_bytes(self) -> int:
        return sum(i.size_bytes for i in self.items)

    def add_and_enforce(
        self, new_item: QuarantineItem
    ) -> tuple[list[str], bool]:
        """Add item, rotate resolved/rejected before smoke; never delete prod pending.

        Returns ``(deleted_item_ids, backpressure_pause)``.
        """
        if isinstance(new_item.size_bytes, bool) or new_item.size_bytes < 0:
            raise ValueError("size_bytes must be a non-negative integer")
        if any(it.item_id == new_item.item_id for it in self.items):
            raise ValueError(f"duplicate quarantine item_id: {new_item.item_id!r}")

        self.items.append(new_item)
        deleted: list[str] = []

        while len(self.items) > self.max_items or self.total_bytes() > self.max_bytes:
            # Eligible for rotation: resolved/rejected first, then smoke items
            evict_candidates = [
                it
                for it in self.items
                if it.status in {"resolved", "rejected"} or it.is_smoke
            ]
            if not evict_candidates:
                # Production pending items fill capacity -> backpressure, NEVER delete
                return deleted, True
            oldest = min(
                evict_candidates,
                key=lambda it: (
                    0 if it.status in {"resolved", "rejected"} else 1,
                    it.created_seq,
                ),
            )
            self.items.remove(oldest)
            deleted.append(oldest.item_id)

        # Even if within limit right now, check if prod pending alone hit capacity
        prod_pending = [
            it for it in self.items if it.status == "pending" and not it.is_smoke
        ]
        pending_full = (
            len(prod_pending) >= self.max_items
            or sum(it.size_bytes for it in prod_pending) >= self.max_bytes
        )
        return deleted, pending_full
