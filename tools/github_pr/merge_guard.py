"""PR マージ時の評価系・ロック対象パス変更を fail-closed 拒否するガード。
REQ-OPS-007 (2) / REQ-OPS-008 (1) に基づき、保護パス検出時は手動マージを要求する。
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping, Sequence
from typing import Any, Protocol

_DRIVE_PREFIX_RE = re.compile(r"^[A-Za-z]:")
_NORMATIVE_REQ_RE = re.compile(r"^docs/要件定義/0[1-6]_[^/]+\.md$")

_EXACT_PROTECTED_FILES: Mapping[str, str] = {
    "agents.md": "governance_or_config",
    "pyproject.toml": "governance_or_config",
    "tests/conftest.py": "evaluation_or_governance",
    "docs/要件定義/calibration_parameters.md": "calibration_parameters",
}

_PROTECTED_PREFIXES: tuple[tuple[str, str], ...] = (
    (".github/workflows", "ci_workflow"),
    (".agents", "evaluation_or_governance"),
    ("tools", "evaluation_or_governance"),
    ("tests/tools", "evaluation_or_governance"),
    ("tests/harness", "evaluation_or_governance"),
    ("tests/physics", "evaluation_or_governance"),
    ("tests/gates", "evaluation_or_governance"),
    ("tests/verify", "evaluation_or_governance"),
    ("src/physics", "physics_kernel_boundary"),
    ("src/milcy/physics", "physics_kernel_boundary"),
    ("src/milcy/physics_verify", "physics_kernel_boundary"),
)


class ProtectedPathMergeError(ValueError):
    """Raised when automated merge is blocked by protected-path or fail-closed guard."""


class _GuardApiClient(Protocol):
    def request_json(
        self,
        method: str,
        path_or_url: str,
        *,
        payload: Mapping[str, Any] | None = None,
        params: Mapping[str, str | int] | None = None,
    ) -> Any: ...

    def get_paginated(
        self,
        path: str,
        *,
        params: Mapping[str, str | int] | None = None,
        max_pages: int | None = None,
        max_items: int | None = None,
    ) -> list[dict[str, Any]]: ...


def normalize_repo_path(raw_path: str) -> str:
    """Normalize a repo-relative POSIX path; reject traversal or absolute paths."""
    if not raw_path or not raw_path.strip():
        raise ValueError("Empty repository path.")
    if any(ord(ch) < 0x20 or ch == "\x7f" for ch in raw_path):
        raise ValueError("Control character in repository path.")
    unified = unicodedata.normalize("NFC", raw_path).replace("\\", "/")
    if unified.startswith("/") or _DRIVE_PREFIX_RE.match(unified):
        raise ValueError("Absolute path is not allowed.")
    parts: list[str] = []
    for segment in unified.split("/"):
        if segment in ("", "."):
            continue
        if segment == "..":
            raise ValueError("Parent traversal segment '..' is not allowed.")
        parts.append(segment)
    if not parts:
        raise ValueError("Normalized repository path is empty.")
    return "/".join(parts)


def match_protected_path(raw_path: str) -> str | None:
    """Return protection rule name if raw_path is protected or invalid, else None."""
    try:
        normalized = normalize_repo_path(raw_path)
    except ValueError:
        return "invalid_or_unsafe_path"

    lowered = normalized.lower()
    parts = lowered.split("/")
    reason: str | None = None
    if "holdout_final" in parts:
        reason = "holdout_final_isolation"
    elif parts[-1] == "physics_invariants.json":
        reason = "physics_invariants"
    elif lowered in _EXACT_PROTECTED_FILES:
        reason = _EXACT_PROTECTED_FILES[lowered]
    elif _NORMATIVE_REQ_RE.match(lowered):
        reason = "normative_requirement"
    else:
        for prefix, rule in _PROTECTED_PREFIXES:
            if lowered == prefix or lowered.startswith(f"{prefix}/"):
                reason = rule
                break
    return reason


def extract_changed_paths(file_entries: Sequence[Any]) -> list[str]:
    """Extract current and previous paths from GitHub PR files entries (fail-closed)."""
    paths: list[str] = []
    for entry in file_entries:
        if not isinstance(entry, Mapping):
            raise ProtectedPathMergeError(
                "Malformed PR file entry; refusing merge (fail-closed)."
            )
        filename = entry.get("filename")
        if not isinstance(filename, str) or not filename.strip():
            raise ProtectedPathMergeError(
                "PR file entry missing valid filename; refusing merge (fail-closed)."
            )
        paths.append(filename)
        prev = entry.get("previous_filename")
        if prev is not None:
            if not isinstance(prev, str) or not prev.strip():
                raise ProtectedPathMergeError(
                    "PR file entry has invalid previous_filename; refusing merge."
                )
            paths.append(prev)
    return paths


def find_protected_paths(paths: Sequence[str]) -> list[tuple[str, str]]:
    """Return deduplicated (path, reason) pairs for all protected paths."""
    seen: set[tuple[str, str]] = set()
    blocked: list[tuple[str, str]] = []
    for path in paths:
        reason = match_protected_path(path)
        if reason is not None:
            key = (path, reason)
            if key not in seen:
                seen.add(key)
                blocked.append(key)
    return blocked


def verify_merge_allowed(
    client: _GuardApiClient,
    repo: str,
    pr_number: int,
    expected_sha: str,
) -> None:
    """Inspect PR metadata and changed files and refuse merge on protected paths."""
    pr_raw = client.request_json("GET", f"/repos/{repo}/pulls/{pr_number}")
    if not isinstance(pr_raw, Mapping):
        raise ProtectedPathMergeError(
            f"PR #{pr_number} metadata unavailable; refusing merge (fail-closed)."
        )
    head = pr_raw.get("head")
    head_sha = head.get("sha") if isinstance(head, Mapping) else None
    if not isinstance(head_sha, str) or head_sha.lower() != expected_sha.lower():
        raise ProtectedPathMergeError(
            f"PR #{pr_number} HEAD SHA mismatch (expected {expected_sha}, "
            f"got {head_sha!r}); refusing merge."
        )
    reported_count = pr_raw.get("changed_files")
    if (
        isinstance(reported_count, bool)
        or not isinstance(reported_count, int)
        or reported_count < 1
    ):
        raise ProtectedPathMergeError(
            f"PR #{pr_number} changed_files count is invalid ({reported_count!r}); "
            "refusing merge (fail-closed)."
        )

    files = client.get_paginated(f"/repos/{repo}/pulls/{pr_number}/files")
    if len(files) != reported_count:
        raise ProtectedPathMergeError(
            f"PR #{pr_number} changed file list incomplete "
            f"(reported {reported_count}, fetched {len(files)}); "
            "refusing merge (fail-closed)."
        )

    paths = extract_changed_paths(files)
    blocked = find_protected_paths(paths)
    if blocked:
        summary = ", ".join(f"{path} [{reason}]" for path, reason in blocked)
        raise ProtectedPathMergeError(
            f"Refused automated merge of PR #{pr_number}: protected/evaluation path(s) "
            f"modified ({summary}). Manual human review and merge on GitHub UI is "
            "required (REQ-OPS-007 / REQ-OPS-008)."
        )
