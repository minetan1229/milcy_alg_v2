"""tools.github_pr.merge_guard の保護パス判定および fail-closed 拒否テスト。
評価系・ロック対象パス、リネーム回避、正規化異常、メタデータ不整合を検証する。
"""

from __future__ import annotations

import unicodedata
from collections.abc import Mapping
from typing import Any

import pytest

from tools.github_pr.merge_guard import (
    ProtectedPathMergeError,
    extract_changed_paths,
    match_protected_path,
    normalize_repo_path,
    verify_merge_allowed,
)


class _StubClient:
    def __init__(self, pr_meta: Any, files: list[dict[str, Any]]) -> None:
        self._pr_meta = pr_meta
        self._files = files
        self.calls: list[tuple[str, str]] = []

    def request_json(
        self,
        method: str,
        path_or_url: str,
        *,
        payload: Mapping[str, Any] | None = None,
        params: Mapping[str, str | int] | None = None,
    ) -> Any:
        self.calls.append((method, path_or_url))
        return self._pr_meta

    def get_paginated(
        self,
        path: str,
        *,
        params: Mapping[str, str | int] | None = None,
        max_pages: int | None = None,
        max_items: int | None = None,
    ) -> list[dict[str, Any]]:
        self.calls.append(("GET_PAGINATED", path))
        return self._files


@pytest.mark.parametrize(
    ("path", "expected_reason"),
    [
        (".github/workflows/verify.yml", "ci_workflow"),
        (".GITHUB/WORKFLOWS/ci.yaml", "ci_workflow"),
        ("AGENTS.md", "governance_or_config"),
        ("agents.md", "governance_or_config"),
        ("pyproject.toml", "governance_or_config"),
        (".agents/projects.md", "evaluation_or_governance"),
        ("tools/pr_ops.py", "evaluation_or_governance"),
        ("tools/verify.py", "evaluation_or_governance"),
        ("tools/github_pr/service.py", "evaluation_or_governance"),
        ("tests/tools/test_service.py", "evaluation_or_governance"),
        ("tests/harness/test_fault_injection.py", "evaluation_or_governance"),
        ("tests/physics/test_gate_a.py", "evaluation_or_governance"),
        ("tests/gates/test_gate_a.py", "evaluation_or_governance"),
        ("tests/verify/test_verify.py", "evaluation_or_governance"),
        ("tests/conftest.py", "evaluation_or_governance"),
        ("docs/要件定義/01_scope_and_roadmap.md", "normative_requirement"),
        ("docs/要件定義/06_data_operations_security.md", "normative_requirement"),
        (
            unicodedata.normalize("NFD", "docs/要件定義/03_physics_and_gates.md"),
            "normative_requirement",
        ),
        ("docs/要件定義/calibration_parameters.md", "calibration_parameters"),
        ("physics_invariants.json", "physics_invariants"),
        ("data/sub/physics_invariants.json", "physics_invariants"),
        ("holdout_final/run1.json", "holdout_final_isolation"),
        ("data/holdout_final/trial.parquet", "holdout_final_isolation"),
        ("src/physics/solver.py", "physics_kernel_boundary"),
        ("src/milcy/physics/kernel/solver.py", "physics_kernel_boundary"),
        ("src/milcy/physics_verify/gate_b.py", "physics_kernel_boundary"),
        ("./tools\\pr_ops.py", "evaluation_or_governance"),
        ("../tools/pr_ops.py", "invalid_or_unsafe_path"),
        ("/etc/passwd", "invalid_or_unsafe_path"),
        ("C:/repo/file.py", "invalid_or_unsafe_path"),
        ("", "invalid_or_unsafe_path"),
        ("bad\x00path.py", "invalid_or_unsafe_path"),
    ],
)
def test_match_protected_path_blocks_locked_and_unsafe_paths(
    path: str, expected_reason: str
) -> None:
    assert match_protected_path(path) == expected_reason


@pytest.mark.parametrize(
    "path",
    [
        "README.md",
        "KNOWLEDGE.md",
        "docs/要件定義/todo.md",
        "docs/要件定義/handoff_basic_design.md",
        "docs/plans/roadmap.md",
        "docs/基本設計/main.md",
        "src/cli/main.py",
        "tests/unit/test_cli_helper.py",
    ],
)
def test_match_protected_path_allows_non_locked_paths(path: str) -> None:
    assert match_protected_path(path) is None


def test_normalize_repo_path_collapses_dot_and_slashes() -> None:
    assert normalize_repo_path("./docs//plans/a.md") == "docs/plans/a.md"
    with pytest.raises(ValueError, match="Parent traversal"):
        normalize_repo_path("docs/../AGENTS.md")


def test_verify_merge_allowed_passes_for_clean_pr() -> None:
    sha = "a" * 40
    client = _StubClient(
        {"head": {"sha": sha}, "changed_files": 2},
        [
            {"filename": "docs/要件定義/todo.md", "status": "added"},
            {"filename": "README.md", "status": "modified"},
        ],
    )
    verify_merge_allowed(client, "o/r", 10, sha)
    assert client.calls == [
        ("GET", "/repos/o/r/pulls/10"),
        ("GET_PAGINATED", "/repos/o/r/pulls/10/files"),
    ]


def test_verify_merge_allowed_blocks_rename_from_protected_path() -> None:
    sha = "b" * 40
    client = _StubClient(
        {"head": {"sha": sha}, "changed_files": 1},
        [
            {
                "filename": "docs/tmp_harmless.md",
                "previous_filename": "tools/pr_ops.py",
                "status": "renamed",
            }
        ],
    )
    with pytest.raises(ProtectedPathMergeError, match="tools/pr_ops.py"):
        verify_merge_allowed(client, "o/r", 11, sha)


@pytest.mark.parametrize(
    ("pr_meta", "files", "match_pattern"),
    [
        (None, [], "metadata unavailable"),
        ({"head": {"sha": "f" * 40}, "changed_files": 1}, [], "HEAD SHA mismatch"),
        ({"head": {"sha": "a" * 40}, "changed_files": 0}, [], "changed_files count"),
        ({"head": {"sha": "a" * 40}, "changed_files": True}, [], "changed_files count"),
        (
            {"head": {"sha": "a" * 40}, "changed_files": 2},
            [{"filename": "README.md"}],
            "incomplete",
        ),
        (
            {"head": {"sha": "a" * 40}, "changed_files": 1},
            [{"filename": ""}],
            "missing valid filename",
        ),
    ],
)
def test_verify_merge_allowed_fail_closed_on_invalid_metadata(
    pr_meta: Any, files: list[dict[str, Any]], match_pattern: str
) -> None:
    client = _StubClient(pr_meta, files)
    with pytest.raises(ProtectedPathMergeError, match=match_pattern):
        verify_merge_allowed(client, "o/r", 12, "a" * 40)


def test_extract_changed_paths_rejects_malformed_entries() -> None:
    with pytest.raises(ProtectedPathMergeError, match="Malformed"):
        extract_changed_paths(["not-a-mapping"])
    with pytest.raises(ProtectedPathMergeError, match="previous_filename"):
        extract_changed_paths([{"filename": "README.md", "previous_filename": "   "}])
