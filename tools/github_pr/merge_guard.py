"""PR マージ時の評価系・ロック対象パス変更を fail-closed 拒否するガード。
REQ-OPS-007 (2) / REQ-OPS-008 (1) に基づき、保護パス検出時は手動マージを要求する。
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any, Literal

if TYPE_CHECKING:
    from .service import ApiClient

_DRIVE_PREFIX_RE = re.compile(r"^[A-Za-z]:")
_SHA_RE = re.compile(r"^[0-9a-fA-F]{40}$")
_NORMATIVE_REQ_RE = re.compile(r"^docs/要件定義/(?:01_要件本体/)?0[1-6]_[^/]+\.md$")
_INVISIBLE_OR_BIDI_RE = re.compile(r"[\u200b-\u200d\ufeff\u202a-\u202e\u2066-\u2069]")

_EXACT_PROTECTED_FILES: Mapping[str, str] = {
    "agents.md": "governance_or_config",
    "contributing.md": "governance_or_config",
    "pyproject.toml": "governance_or_config",
    ".gitattributes": "governance_or_config",
    ".coderabbit.yaml": "governance_or_config",
    ".gitignore": "governance_or_config",
    "uv.lock": "governance_or_config",
    "tests/conftest.py": "evaluation_or_governance",
    "docs/要件定義/main.md": "normative_requirement",
    "docs/要件定義/traceability_matrix.md": "normative_requirement",
    "docs/要件定義/glossary.md": "normative_requirement",
    "docs/要件定義/acceptance_checklist.md": "normative_requirement",
    "docs/要件定義/calibration_parameters.md": "calibration_parameters",
    "docs/要件定義/01_要件本体/readme.md": "normative_requirement",
    "docs/要件定義/02_管理台帳と辞書/readme.md": "normative_requirement",
    "docs/要件定義/02_管理台帳と辞書/要件の依存関係表.md": "normative_requirement",
    "docs/要件定義/02_管理台帳と辞書/用語と記号の辞書.md": "normative_requirement",
    "docs/要件定義/02_管理台帳と辞書/完了チェックリスト.md": "normative_requirement",
    "docs/要件定義/02_管理台帳と辞書/実測で決める校正値一覧.md": (
        "calibration_parameters"
    ),
}

_PROTECTED_BASENAMES: Mapping[str, str] = {
    "physics_invariants.json": "physics_invariants",
    "gate_tuning_provisional.json": "physics_invariants",
}

_PROTECTED_PREFIXES: tuple[tuple[str, str], ...] = (
    (".github", "ci_or_github_config"),
    (".agents", "evaluation_or_governance"),
    ("tools", "evaluation_or_governance"),
    ("tests/tools", "evaluation_or_governance"),
    ("tests/gates", "evaluation_or_governance"),
    ("tests/verify", "evaluation_or_governance"),
    ("tests/harness", "evaluation_or_governance"),
    ("tests/physics", "evaluation_or_governance"),
    ("src/physics", "physics_kernel_boundary"),
    ("src/milcy/physics", "physics_kernel_boundary"),
    ("src/milcy/physics_verify", "physics_kernel_boundary"),
    ("docs/要件定義/01_要件本体", "normative_requirement"),
    ("docs/要件定義/02_管理台帳と辞書", "normative_requirement"),
)


class ProtectedPathMergeError(ValueError):
    """Raised when automated merge is blocked by protected-path or fail-closed guard."""


def _normalize_with_form(raw_path: object, form: Literal["NFC", "NFKC"]) -> str:
    if not isinstance(raw_path, str) or not raw_path or not raw_path.strip():
        raise ValueError("Empty or non-string repository path.")
    if any(ord(ch) < 0x20 or ch == "\x7f" for ch in raw_path):
        raise ValueError("Control character in repository path.")
    if _INVISIBLE_OR_BIDI_RE.search(raw_path):
        raise ValueError("Invisible or bidi control character in repository path.")
    unified = unicodedata.normalize(form, raw_path).replace("\\", "/")
    if unified.startswith("/") or _DRIVE_PREFIX_RE.match(unified):
        raise ValueError("Absolute path is not allowed.")
    parts: list[str] = []
    for segment in unified.split("/"):
        if segment in ("", "."):
            continue
        if segment == "..":
            raise ValueError("Parent traversal segment '..' is not allowed.")
        if segment.endswith((" ", ".")):
            raise ValueError("Trailing space or dot in path segment is not allowed.")
        parts.append(segment)
    if not parts:
        raise ValueError("Normalized repository path is empty.")
    return "/".join(parts)


def normalize_repo_path(raw_path: object) -> str:
    """Normalize a repo-relative POSIX path; reject traversal or unsafe paths."""
    return _normalize_with_form(raw_path, "NFC")


def _match_normalized_path(normalized: str) -> str | None:
    lowered = normalized.lower()
    parts = lowered.split("/")
    if "holdout_final" in parts:
        return "holdout_final_isolation"
    if parts[-1] in _PROTECTED_BASENAMES:
        return _PROTECTED_BASENAMES[parts[-1]]
    if lowered in _EXACT_PROTECTED_FILES:
        return _EXACT_PROTECTED_FILES[lowered]
    if _NORMATIVE_REQ_RE.match(lowered):
        return "normative_requirement"
    for prefix, rule in _PROTECTED_PREFIXES:
        if lowered == prefix or lowered.startswith(f"{prefix}/"):
            return rule
    return None


def match_protected_path(raw_path: object) -> str | None:
    """Return protection rule name if raw_path is protected or invalid, else None."""
    try:
        nfc = _normalize_with_form(raw_path, "NFC")
        nfkc = _normalize_with_form(raw_path, "NFKC")
    except ValueError:
        return "invalid_or_unsafe_path"
    return _match_normalized_path(nfc) or _match_normalized_path(nfkc)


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
        status = str(entry.get("status", "")).lower()
        prev = entry.get("previous_filename")
        if status in ("renamed", "copied") and (
            not isinstance(prev, str) or not prev.strip()
        ):
            raise ProtectedPathMergeError(
                f"PR file entry with status={status!r} missing previous_filename; "
                "refusing merge (fail-closed)."
            )
        if prev is not None:
            if not isinstance(prev, str) or not prev.strip():
                raise ProtectedPathMergeError(
                    "PR file entry has invalid previous_filename; refusing merge."
                )
            paths.append(prev)
    return paths


def find_protected_paths(paths: Sequence[str]) -> list[tuple[str, str]]:
    """Return sorted, deduplicated (normalized_or_raw_path, reason) pairs."""
    by_key: dict[tuple[str, str], tuple[str, str]] = {}
    for path in paths:
        reason = match_protected_path(path)
        if reason is None:
            continue
        try:
            display = normalize_repo_path(path)
            dedup_key = (display.lower(), reason)
        except ValueError:
            display = repr(path)
            dedup_key = (display, reason)
        if dedup_key not in by_key:
            by_key[dedup_key] = (display, reason)
    return [by_key[k] for k in sorted(by_key)]


def verify_merge_allowed(
    client: ApiClient,
    repo: str,
    pr_number: int,
    expected_sha: str,
) -> None:
    """Inspect PR metadata and changed files and refuse merge on protected paths."""
    if isinstance(pr_number, bool) or not isinstance(pr_number, int) or pr_number < 1:
        raise ProtectedPathMergeError("PR number must be a positive integer.")
    if not isinstance(expected_sha, str) or not _SHA_RE.match(expected_sha.strip()):
        raise ProtectedPathMergeError(
            "Expected HEAD SHA must be a 40-character hex string; refusing merge."
        )
    pr_raw = client.request_json("GET", f"/repos/{repo}/pulls/{pr_number}")
    if not isinstance(pr_raw, Mapping):
        raise ProtectedPathMergeError(
            f"PR #{pr_number} metadata unavailable; refusing merge (fail-closed)."
        )
    head = pr_raw.get("head")
    head_sha = head.get("sha") if isinstance(head, Mapping) else None
    if (
        not isinstance(head_sha, str)
        or head_sha.lower() != expected_sha.strip().lower()
    ):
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
