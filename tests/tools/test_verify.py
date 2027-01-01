"""tools/verify.py の違反サンプル fixture に対する自己テストおよび境界値テスト。
秘密/衛生・LF/BOM/衝突・文書ゲート・docs_fast 判定・skipped 検知を検証する。
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import Any

import pytest

from tools import verify


def test_check_text_and_paths_detects_bom_crlf_utf8_nfd_and_collision(
    tmp_path: Path,
) -> None:
    (tmp_path / "bom.txt").write_bytes(b"\xef\xbb\xbfhello\n")
    (tmp_path / "crlf.txt").write_bytes(b"a\r\nb\r\n")
    (tmp_path / "bad_utf8.txt").write_bytes(b"\xff\xfe\xfd")
    (tmp_path / "ok.txt").write_text("clean\n", encoding="utf-8")

    nfd_name = unicodedata.normalize("NFD", "が.txt")
    errors = verify.check_text_and_paths(
        tmp_path,
        [
            "bom.txt",
            "crlf.txt",
            "bad_utf8.txt",
            "ok.txt",
            "Dup.txt",
            "dup.txt",
            nfd_name,
        ],
    )
    joined = "\n".join(errors)
    assert "UTF-8 BOM" in joined
    assert "non-LF" in joined
    assert "invalid UTF-8" in joined
    assert "case collision" in joined
    assert "not NFC" in joined


def test_check_secrets_and_hygiene_detects_leaks_and_abs_paths(tmp_path: Path) -> None:
    fake_pat = "github_pat_" + "A" * 24
    fake_home = "/" + "Users/alice/repo"
    fake_uri = "file" + ":///tmp/a.txt"
    (tmp_path / "leak.txt").write_text(f"token={fake_pat}\n", encoding="utf-8")
    (tmp_path / "path.txt").write_text(f"{fake_home}\n{fake_uri}\n", encoding="utf-8")
    (tmp_path / "clean.txt").write_text("relative/path.md\n", encoding="utf-8")

    errors = verify.check_secrets_and_hygiene(
        tmp_path, ["leak.txt", "path.txt", "clean.txt"]
    )
    assert any("github_pat" in e and "leak.txt" in e for e in errors)
    assert any("unix_home_or_sandbox" in e and "path.txt" in e for e in errors)
    assert any("file_uri" in e and "path.txt" in e for e in errors)
    assert not any("clean.txt" in e for e in errors)


def test_check_docs_gate_links_placeholders_and_allowlist(tmp_path: Path) -> None:
    req_dir = tmp_path / "docs" / "要件定義"
    req_dir.mkdir(parents=True)
    (req_dir / "target.md").write_text("# Target\n", encoding="utf-8")
    (req_dir / "normal.md").write_text(
        "[ok](./target.md)\n[bad](./missing.md)\n[TBD]\n`[TBD]`\n```\n[TODO]\n```\n",
        encoding="utf-8",
    )
    (req_dir / "handoff_basic_design.md").write_text(
        "[ok](./target.md)\n[TBD]\n", encoding="utf-8"
    )
    (req_dir / "calibration_parameters.md").write_text(
        "[ok](./target.md)\n[TBD]\n", encoding="utf-8"
    )
    (req_dir / "main.md").write_text(
        "- [t](./target.md)\n"
        "- [n](./normal.md)\n"
        "- [h](./handoff_basic_design.md)\n"
        "- [c](./calibration_parameters.md)\n",
        encoding="utf-8",
    )

    rel_paths = [
        "docs/要件定義/main.md",
        "docs/要件定義/target.md",
        "docs/要件定義/normal.md",
        "docs/要件定義/handoff_basic_design.md",
        "docs/要件定義/calibration_parameters.md",
    ]
    errors = verify.check_docs_gate(tmp_path, rel_paths)
    assert any("missing.md" in e for e in errors)
    assert any("normal.md:3" in e and "[TBD]" in e for e in errors)
    assert not any("handoff_basic_design.md" in e for e in errors)
    assert not any("calibration_parameters.md" in e for e in errors)
    assert not any("normal.md:4" in e or "normal.md:6" in e for e in errors)


def _init_git_repo(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True
    )
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)


def test_is_docs_fast_only_enforces_locked_docs_and_fail_closed(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    (tmp_path / "docs" / "plans").mkdir(parents=True)
    (tmp_path / "docs" / "要件定義").mkdir(parents=True)
    (tmp_path / "docs" / "plans" / "a.md").write_text("# A\n", encoding="utf-8")
    (tmp_path / "docs" / "要件定義" / "01_scope.md").write_text(
        "# S\n", encoding="utf-8"
    )
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=tmp_path, check=True)
    subprocess.run(["git", "branch", "-M", "master"], cwd=tmp_path, check=True)

    # Unlocked docs change -> docs_fast True
    subprocess.run(["git", "checkout", "-q", "-b", "docs/ok"], cwd=tmp_path, check=True)
    (tmp_path / "docs" / "plans" / "a.md").write_text("# A2\n", encoding="utf-8")
    subprocess.run(
        ["git", "commit", "-q", "-am", "edit plan"], cwd=tmp_path, check=True
    )
    assert verify.is_docs_fast_only(tmp_path, "master") is True
    assert verify.is_docs_fast_only(tmp_path, "nonexistent-ref") is False

    # Locked normative doc change -> docs_fast False
    (tmp_path / "docs" / "要件定義" / "01_scope.md").write_text(
        "# S2\n", encoding="utf-8"
    )
    subprocess.run(["git", "commit", "-q", "-am", "edit req"], cwd=tmp_path, check=True)
    assert verify.is_docs_fast_only(tmp_path, "master") is False


def test_check_python_quality_fails_on_skipped_tests(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "tools").mkdir()
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")

    def _fake_run(cmd: Any, repo_root: Path) -> tuple[int, str]:
        if "-m" in cmd and "pytest" in cmd:
            return 0, "10 passed, 1 skipped in 0.10s"
        return 0, "ok"

    monkeypatch.setattr(verify, "_run_tool", _fake_run)
    errors = verify.check_python_quality(tmp_path)
    assert len(errors) == 1
    assert "unapproved skipped/xfail" in errors[0]


def test_verify_cli_isolated_mode_passes_on_clean_repo(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("# Clean\n", encoding="utf-8")
    script = Path(__file__).resolve().parents[2] / "tools" / "verify.py"
    proc = subprocess.run(
        [sys.executable, "-I", str(script), "--repo-root", str(tmp_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert "ALL CHECKS PASSED" in proc.stdout


def test_is_unlocked_doc_path_blocks_bypass_and_normative_docs() -> None:
    assert verify._is_unlocked_doc_path("docs/plans/a.md") is True
    assert verify._is_unlocked_doc_path("docs/要件定義/handoff_basic_design.md") is True
    assert verify._is_unlocked_doc_path("docs/要件定義/todo.md") is True
    assert verify._is_unlocked_doc_path("Docs/要件定義/01_scope.md") is False
    assert (
        verify._is_unlocked_doc_path("DOCS/要件定義/calibration_parameters.md") is False
    )
    assert verify._is_unlocked_doc_path("docs/要件定義/glossary.md") is False
    assert verify._is_unlocked_doc_path("docs/evil.py") is False


def test_check_docs_gate_handles_invalid_utf8_and_repo_escape(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "bad.md").write_bytes(b"\xff\xfe\xfd")
    (tmp_path / "docs" / "escape.md").write_text(
        "[outside](../../../../../../etc/passwd)\n", encoding="utf-8"
    )
    errors = verify.check_docs_gate(tmp_path, ["docs/bad.md", "docs/escape.md"])
    assert any("invalid UTF-8" in e and "docs/bad.md" in e for e in errors)
    assert any("broken relative link" in e and "docs/escape.md" in e for e in errors)


def test_check_python_quality_ignores_zero_skipped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "tools").mkdir()
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")

    def _fake_run(cmd: Any, repo_root: Path) -> tuple[int, str]:
        if "-m" in cmd and "pytest" in cmd:
            return 0, "10 passed, 0 skipped in 0.10s"
        return 0, "ok"

    monkeypatch.setattr(verify, "_run_tool", _fake_run)
    assert verify.check_python_quality(tmp_path) == []


def test_check_docs_gate_enforces_requirements_toc_completeness(tmp_path: Path) -> None:
    req_dir = tmp_path / "docs" / "要件定義"
    sub_dir = req_dir / "sub"
    sub_dir.mkdir(parents=True)
    (req_dir / "01_scope.md").write_text("# Scope\n", encoding="utf-8")
    (req_dir / "todo.md").write_text("# Todo\n", encoding="utf-8")
    (req_dir / "unlisted.md").write_text("# Unlisted\n", encoding="utf-8")
    (sub_dir / "nested.md").write_text("# Nested\n", encoding="utf-8")
    (req_dir / "main.md").write_text(
        "# Index\n"
        "- [scope](./01_scope.md)\n"
        "- [todo](todo.md#section)\n"
        "`[inline](./unlisted.md)`\n"
        "```md\n"
        "[fenced](./sub/nested.md)\n"
        "```\n"
        "![img](./unlisted.md)\n",
        encoding="utf-8",
    )

    rel_paths = [
        "docs/要件定義/main.md",
        "docs/要件定義/01_scope.md",
        "docs/要件定義/todo.md",
        "docs/要件定義/unlisted.md",
        "docs/要件定義/sub/nested.md",
    ]
    errors = verify.check_docs_gate(tmp_path, rel_paths)
    assert any(
        "missing TOC entry in docs/要件定義/main.md for: docs/要件定義/unlisted.md" in e
        for e in errors
    )
    assert any(
        "missing TOC entry in docs/要件定義/main.md for: docs/要件定義/sub/nested.md"
        in e
        for e in errors
    )
    assert not any("01_scope.md" in e for e in errors)
    assert not any("todo.md" in e for e in errors)


def test_check_docs_gate_requirements_toc_passes_on_complete_index(
    tmp_path: Path,
) -> None:
    req_dir = tmp_path / "docs" / "要件定義"
    req_dir.mkdir(parents=True)
    (req_dir / "01_scope.md").write_text("# Scope\n", encoding="utf-8")
    (req_dir / "todo.md").write_text("# Todo\n", encoding="utf-8")
    (req_dir / "main.md").write_text(
        '- [scope](<./01_scope.md>)\n- [todo](./todo.md "ToDo")\n',
        encoding="utf-8",
    )
    rel_paths = [
        "docs/要件定義/main.md",
        "docs/要件定義/01_scope.md",
        "docs/要件定義/todo.md",
    ]
    assert verify.check_docs_gate(tmp_path, rel_paths) == []


def test_check_docs_gate_requirements_toc_rejects_case_mismatch_and_missing_index(
    tmp_path: Path,
) -> None:
    req_dir = tmp_path / "docs" / "要件定義"
    req_dir.mkdir(parents=True)
    (req_dir / "01_scope.md").write_text("# Scope\n", encoding="utf-8")

    # Missing main.md -> fail-closed
    missing_errors = verify.check_docs_gate(tmp_path, ["docs/要件定義/01_scope.md"])
    assert any(
        "missing required TOC index: docs/要件定義/main.md" in e for e in missing_errors
    )

    # Case-mismatched link must not satisfy TOC entry
    (req_dir / "main.md").write_text("- [scope](./01_SCOPE.md)\n", encoding="utf-8")
    case_errors = verify.check_docs_gate(
        tmp_path, ["docs/要件定義/main.md", "docs/要件定義/01_scope.md"]
    )
    assert any(
        "missing TOC entry in docs/要件定義/main.md for: docs/要件定義/01_scope.md" in e
        for e in case_errors
    )
