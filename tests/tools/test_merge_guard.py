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
    find_protected_paths,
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
        (".github/workflows/verify.yml", "ci_or_github_config"),
        (".github/PULL_REQUEST_TEMPLATE.md", "ci_or_github_config"),
        (".GITHUB/WORKFLOWS/ci.yaml", "ci_or_github_config"),
        ("AGENTS.md", "governance_or_config"),
        ("agents.md", "governance_or_config"),
        ("CONTRIBUTING.md", "governance_or_config"),
        (".gitattributes", "governance_or_config"),
        (".coderabbit.yaml", "governance_or_config"),
        (".gitignore", "governance_or_config"),
        ("uv.lock", "governance_or_config"),
        ("pyproject.toml", "governance_or_config"),
        (".agents/projects.md", "evaluation_or_governance"),
        ("tools/pr_ops.py", "evaluation_or_governance"),
        ("tools/verify.py", "evaluation_or_governance"),
        ("tools/github_pr/service.py", "evaluation_or_governance"),
        ("tests/tools/test_service.py", "evaluation_or_governance"),
        ("tests/gates/test_gate_a.py", "evaluation_or_governance"),
        ("tests/verify/test_verify.py", "evaluation_or_governance"),
        ("tests/harness/test_h.py", "evaluation_or_governance"),
        ("tests/physics/test_p.py", "evaluation_or_governance"),
        ("tests/conftest.py", "evaluation_or_governance"),
        ("docs/要件定義/01_scope_and_roadmap.md", "normative_requirement"),
        ("docs/要件定義/06_data_operations_security.md", "normative_requirement"),
        (
            unicodedata.normalize("NFD", "docs/要件定義/03_physics_and_gates.md"),
            "normative_requirement",
        ),
        ("docs/要件定義/main.md", "normative_requirement"),
        ("docs/要件定義/traceability_matrix.md", "normative_requirement"),
        ("docs/要件定義/glossary.md", "normative_requirement"),
        ("docs/要件定義/acceptance_checklist.md", "normative_requirement"),
        ("docs/要件定義/calibration_parameters.md", "calibration_parameters"),
        ("docs/要件定義/01_要件本体/01_目的とロードマップ.md", "normative_requirement"),
        (
            "docs/要件定義/02_管理台帳と辞書/用語と記号の辞書.md",
            "normative_requirement",
        ),
        (
            "docs/要件定義/02_管理台帳と辞書/実測で決める校正値一覧.md",
            "calibration_parameters",
        ),
        (
            "docs/要件定義/01_要件本体/07_追加要件.md",
            "normative_requirement",
        ),
        (
            "docs/要件定義/02_管理台帳と辞書/追加台帳.md",
            "normative_requirement",
        ),
        ("physics_invariants.json", "physics_invariants"),
        ("data/sub/physics_invariants.json", "physics_invariants"),
        ("data/gate_tuning_provisional.json", "physics_invariants"),
        ("holdout_final/run1.json", "holdout_final_isolation"),
        ("data/holdout_final/trial.parquet", "holdout_final_isolation"),
        ("src/physics/solver.py", "physics_kernel_boundary"),
        ("./tools\\pr_ops.py", "evaluation_or_governance"),
        ("ｔｏｏｌｓ/pr_ops.py", "evaluation_or_governance"),
        ("../tools/pr_ops.py", "invalid_or_unsafe_path"),
        ("/etc/passwd", "invalid_or_unsafe_path"),
        ("C:/repo/file.py", "invalid_or_unsafe_path"),
        ("", "invalid_or_unsafe_path"),
        ("bad\x00path.py", "invalid_or_unsafe_path"),
        ("docs/\u202e01_scope.md", "invalid_or_unsafe_path"),
        ("docs/trailing_dot.", "invalid_or_unsafe_path"),
        (123, "invalid_or_unsafe_path"),
    ],
)
def test_match_protected_path_blocks_locked_and_unsafe_paths(
    path: Any, expected_reason: str
) -> None:
    assert match_protected_path(path) == expected_reason


@pytest.mark.parametrize(
    "path",
    [
        "README.md",
        "KNOWLEDGE.md",
        "docs/要件定義/todo.md",
        "docs/要件定義/07_other.md",
        "docs/要件定義/handoff_basic_design.md",
        "docs/要件定義/03_今後の申し送りとTODO/現在の進捗TODO.md",
        "docs/要件定義/03_今後の申し送りとTODO/基本設計への申し送り.md",
        "docs/plans/roadmap.md",
        "docs/基本設計/main.md",
        "src/cli/main.py",
        "tools_extra/helper.py",
        "my_holdout_final/note.md",
        "tests/unit/test_cli_helper.py",
    ],
)
def test_match_protected_path_allows_non_locked_paths(path: str) -> None:
    assert match_protected_path(path) is None


def test_normalize_repo_path_collapses_dot_and_slashes() -> None:
    assert normalize_repo_path("./docs//plans/a.md") == "docs/plans/a.md"
    with pytest.raises(ValueError, match="Parent traversal"):
        normalize_repo_path("docs/../AGENTS.md")


def test_find_protected_paths_deduplicates_normalized_and_sorts() -> None:
    blocked = find_protected_paths(
        ["./tools/pr_ops.py", "tools/pr_ops.py", "AGENTS.md"]
    )
    assert blocked == [
        ("AGENTS.md", "governance_or_config"),
        ("tools/pr_ops.py", "evaluation_or_governance"),
    ]


def test_verify_merge_allowed_passes_for_clean_pr_and_case_insensitive_sha() -> None:
    sha_lower = "a" * 40
    client = _StubClient(
        {"head": {"sha": sha_lower.upper()}, "changed_files": 2},
        [
            {"filename": "docs/要件定義/todo.md", "status": "added"},
            {"filename": "README.md", "status": "modified"},
        ],
    )
    verify_merge_allowed(client, "o/r", 10, sha_lower)
    assert client.calls == [
        ("GET", "/repos/o/r/pulls/10"),
        ("GET_PAGINATED", "/repos/o/r/pulls/10/files"),
    ]


def test_verify_merge_allowed_blocks_rename_both_directions() -> None:
    sha = "b" * 40
    client_from = _StubClient(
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
        verify_merge_allowed(client_from, "o/r", 11, sha)

    client_to = _StubClient(
        {"head": {"sha": sha}, "changed_files": 1},
        [
            {
                "filename": "tools/new_script.py",
                "previous_filename": "docs/tmp_harmless.md",
                "status": "renamed",
            }
        ],
    )
    with pytest.raises(ProtectedPathMergeError, match="tools/new_script.py"):
        verify_merge_allowed(client_to, "o/r", 11, sha)


@pytest.mark.parametrize(
    ("expected_sha", "pr_meta", "files", "match_pattern"),
    [
        ("", {"head": {"sha": ""}, "changed_files": 1}, [], "40-character"),
        ("a" * 40, None, [], "metadata unavailable"),
        (
            "a" * 40,
            {"head": {"sha": "f" * 40}, "changed_files": 1},
            [],
            "HEAD SHA mismatch",
        ),
        (
            "a" * 40,
            {"head": {"sha": "a" * 40}, "changed_files": 0},
            [],
            "changed_files count",
        ),
        (
            "a" * 40,
            {"head": {"sha": "a" * 40}, "changed_files": -1},
            [],
            "changed_files count",
        ),
        (
            "a" * 40,
            {"head": {"sha": "a" * 40}, "changed_files": True},
            [],
            "changed_files count",
        ),
        (
            "a" * 40,
            {"head": {"sha": "a" * 40}, "changed_files": 2},
            [{"filename": "README.md"}],
            "incomplete",
        ),
        (
            "a" * 40,
            {"head": {"sha": "a" * 40}, "changed_files": 1},
            [{"filename": ""}],
            "missing valid filename",
        ),
        (
            "a" * 40,
            {"head": {"sha": "a" * 40}, "changed_files": 1},
            [{"filename": "README.md", "status": "renamed"}],
            "missing previous_filename",
        ),
    ],
)
def test_verify_merge_allowed_fail_closed_on_invalid_metadata(
    expected_sha: str,
    pr_meta: Any,
    files: list[dict[str, Any]],
    match_pattern: str,
) -> None:
    client = _StubClient(pr_meta, files)
    with pytest.raises(ProtectedPathMergeError, match=match_pattern):
        verify_merge_allowed(client, "o/r", 12, expected_sha)


def test_extract_changed_paths_rejects_malformed_entries() -> None:
    with pytest.raises(ProtectedPathMergeError, match="Malformed"):
        extract_changed_paths(["not-a-mapping"])
    with pytest.raises(ProtectedPathMergeError, match="previous_filename"):
        extract_changed_paths([{"filename": "README.md", "previous_filename": "   "}])


def test_extract_changed_paths_copied_without_previous_filename_fails_closed() -> None:
    with pytest.raises(ProtectedPathMergeError, match="previous_filename"):
        extract_changed_paths([{"filename": "docs/new.md", "status": "copied"}])


def test_verify_merge_allowed_rejects_bool_pr_number() -> None:
    api = _StubClient(
        {"head": {"sha": "a" * 40}, "changed_files": 1}, [{"filename": "README.md"}]
    )
    with pytest.raises(ProtectedPathMergeError, match="positive integer"):
        verify_merge_allowed(api, "o/r", True, "a" * 40)
