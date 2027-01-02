"""tools/verify.py の違反サンプル fixture に対する自己テストおよび境界値テスト。
秘密/衛生・LF/BOM/衝突・文書ゲート・docs_fast 判定・JUnit 構造化集計を検証する。
"""

from __future__ import annotations

import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import Any

import pytest

from tools import verify


def test_check_text_and_paths_detects_bom_crlf_utf8_nfd_symlink_and_collision(
    tmp_path: Path,
) -> None:
    (tmp_path / "bom.txt").write_bytes(b"\xef\xbb\xbfhello\n")
    (tmp_path / "crlf.txt").write_bytes(b"a\r\nb\r\n")
    (tmp_path / "win.bat").write_bytes(b"echo ok\r\n")
    (tmp_path / "bad_utf8.txt").write_bytes(b"\xff\xfe\xfd")
    (tmp_path / "utf16.txt").write_bytes(b"\xff\xfeh\x00i\x00")
    (tmp_path / "ok.txt").write_text("clean\n", encoding="utf-8")
    (tmp_path / "link.txt").symlink_to(tmp_path / "ok.txt")

    nfd_name = unicodedata.normalize("NFD", "が.txt")
    errors = verify.check_text_and_paths(
        tmp_path,
        [
            "bom.txt",
            "crlf.txt",
            "win.bat",
            "bad_utf8.txt",
            "utf16.txt",
            "ok.txt",
            "link.txt",
            "Dup.txt",
            "dup.txt",
            nfd_name,
            "CON.txt",
        ],
    )
    joined = "\n".join(errors)
    assert "UTF-8 BOM" in joined
    assert "non-LF" in joined
    assert "win.bat" not in joined
    assert "invalid UTF-8" in joined
    assert "utf16.txt" in joined
    assert "symlink is not allowed" in joined
    assert "case collision" in joined
    assert "not NFC" in joined
    assert "Windows reserved" in joined


def test_check_secrets_and_hygiene_detects_leaks_even_with_nul_byte(
    tmp_path: Path,
) -> None:
    fake_pat = "github_pat_" + "A" * 24
    fake_home = "/" + "Users/alice/repo"
    fake_uri = "file" + ":///tmp/a.txt"
    (tmp_path / "leak.txt").write_bytes(f"\x00token={fake_pat}\n".encode())
    (tmp_path / "path.txt").write_text(f"{fake_home}\n{fake_uri}\n", encoding="utf-8")
    (tmp_path / "clean.txt").write_text("relative/path.md\n", encoding="utf-8")

    errors = verify.check_secrets_and_hygiene(
        tmp_path, ["leak.txt", "path.txt", "clean.txt"]
    )
    assert any("github_pat" in e and "leak.txt" in e for e in errors)
    assert any("unix_home_or_sandbox" in e and "path.txt" in e for e in errors)
    assert any("file_uri" in e and "path.txt" in e for e in errors)
    assert not any("clean.txt" in e for e in errors)


def test_check_docs_gate_links_fences_inline_escape_and_cal_allowlist(
    tmp_path: Path,
) -> None:
    req_dir = tmp_path / "docs" / "要件定義"
    req_dir.mkdir(parents=True)
    (req_dir / "target_(1).md").write_text("# Target\n", encoding="utf-8")
    (req_dir / "space file.md").write_text("# Space\n", encoding="utf-8")
    (req_dir / "bad.md").write_bytes(b"\xff\xfe\xfd")
    (req_dir / "normal.md").write_text(
        '[ok](./target_(1).md "Title")\n'
        "[sp](./space%20file.md)\n"
        "[bad](./missing.md)\n"
        "[esc](../../../../etc/passwd)\n"
        "[abs](/etc/passwd)\n"
        "[TBD]\n"
        "``[TBD]``\n"
        "~~~\n"
        "[TODO]\n"
        "~~~\n"
        "````\n"
        "```\n"
        "[FIXME]\n"
        "````\n",
        encoding="utf-8",
    )
    (req_dir / "handoff_basic_design.md").write_text(
        "[ok](./target_(1).md)\n[TBD]\n", encoding="utf-8"
    )
    (req_dir / "calibration_parameters.md").write_text(
        "# Title\n"
        "body [TBD]\n"
        "### CAL-001\n"
        "- **what_tbd**: [TBD]\n"
        "- **what_tbd**: [TODO]\n",
        encoding="utf-8",
    )

    (req_dir / "main.md").write_text(
        "- [t](./target_(1).md)\n"
        "- [sp](./space%20file.md)\n"
        "- [b](./bad.md)\n"
        "- [n](./normal.md)\n"
        "- [h](./handoff_basic_design.md)\n"
        "- [c](./calibration_parameters.md)\n",
        encoding="utf-8",
    )

    rel_paths = [
        "docs/要件定義/main.md",
        "docs/要件定義/target_(1).md",
        "docs/要件定義/space file.md",
        "docs/要件定義/bad.md",
        "docs/要件定義/normal.md",
        "docs/要件定義/handoff_basic_design.md",
        "docs/要件定義/calibration_parameters.md",
    ]
    errors = verify.check_docs_gate(tmp_path, rel_paths)
    assert any("missing.md" in e for e in errors)
    assert any("escapes repo root" in e for e in errors)
    assert any("absolute markdown link" in e for e in errors)
    assert any("non-UTF-8 markdown" in e for e in errors)
    assert any("normal.md:6" in e and "[TBD]" in e for e in errors)
    assert not any("normal.md:7" in e for e in errors)
    assert not any("normal.md:9" in e for e in errors)
    assert not any("normal.md:13" in e for e in errors)
    assert not any("handoff_basic_design.md" in e for e in errors)
    assert any("calibration_parameters.md:2" in e and "[TBD]" in e for e in errors)
    assert not any("calibration_parameters.md:4" in e for e in errors)
    assert any("calibration_parameters.md:5" in e and "[TODO]" in e for e in errors)


def _init_git_repo(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True
    )
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)


def test_is_unlocked_doc_path_blocks_bypass_and_normative_docs() -> None:
    assert verify._is_unlocked_doc_path("docs/plans/roadmap.md") is True
    assert verify._is_unlocked_doc_path("docs/要件定義/handoff_basic_design.md") is True
    assert verify._is_unlocked_doc_path("docs/要件定義/todo.md") is True
    assert verify._is_unlocked_doc_path("docs/evil.py") is False
    assert verify._is_unlocked_doc_path("docs/holdout_final/note.md") is False
    assert (
        verify._is_unlocked_doc_path("docs/要件定義/01_scope_and_roadmap.md") is False
    )
    assert verify._is_unlocked_doc_path("docs/要件定義/main.md") is False
    assert verify._is_unlocked_doc_path("docs/要件定義/traceability_matrix.md") is False
    assert verify._is_unlocked_doc_path("docs/要件定義/glossary.md") is False
    assert (
        verify._is_unlocked_doc_path("docs/要件定義/acceptance_checklist.md") is False
    )
    assert (
        verify._is_unlocked_doc_path("docs/要件定義/calibration_parameters.md") is False
    )
    assert verify._is_unlocked_doc_path("tools/verify.py") is False


def test_is_docs_fast_only_enforces_locked_case_dirty_and_injection(
    tmp_path: Path,
) -> None:
    _init_git_repo(tmp_path)
    (tmp_path / "docs" / "plans").mkdir(parents=True)
    (tmp_path / "docs" / "要件定義").mkdir(parents=True)
    (tmp_path / "docs" / "plans" / "a.md").write_text("# A\n", encoding="utf-8")
    (tmp_path / "docs" / "要件定義" / "01_Scope.MD").write_text(
        "# S\n", encoding="utf-8"
    )
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=tmp_path, check=True)
    subprocess.run(["git", "branch", "-M", "master"], cwd=tmp_path, check=True)

    subprocess.run(["git", "checkout", "-q", "-b", "docs/ok"], cwd=tmp_path, check=True)
    (tmp_path / "docs" / "plans" / "a.md").write_text("# A2\n", encoding="utf-8")
    subprocess.run(
        ["git", "commit", "-q", "-am", "edit plan"], cwd=tmp_path, check=True
    )
    assert verify.is_docs_fast_only(tmp_path, "master") is True
    assert verify.is_docs_fast_only(tmp_path, "-n") is False
    assert verify.is_docs_fast_only(tmp_path, "nonexistent-ref") is False

    (tmp_path / "untracked.py").write_text("x = 1\n", encoding="utf-8")
    assert verify.is_docs_fast_only(tmp_path, "master") is False
    (tmp_path / "untracked.py").unlink()

    (tmp_path / "docs" / "要件定義" / "01_Scope.MD").write_text(
        "# S2\n", encoding="utf-8"
    )
    subprocess.run(["git", "commit", "-q", "-am", "edit req"], cwd=tmp_path, check=True)
    assert verify.is_docs_fast_only(tmp_path, "master") is False


def test_check_python_quality_uses_junit_xml_without_stdout_false_positive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "tools").mkdir()
    monkeypatch.setattr(verify, "_resolve_tool", lambda name: f"/usr/bin/{name}")

    def _run_with_fake_stdout(cmd: Any, repo_root: Path) -> tuple[int, str]:
        for arg in cmd:
            if isinstance(arg, str) and arg.startswith("--junitxml="):
                xml_path = Path(arg.split("=", 1)[1])
                xml_path.write_text(
                    '<testsuite tests="5" skipped="0" failures="0" errors="0"/>',
                    encoding="utf-8",
                )
                return 0, "note: 1 skipped fixture string\n5 passed in 0.05s"
        return 0, "ok"

    monkeypatch.setattr(verify, "_run_tool", _run_with_fake_stdout)
    assert verify.check_python_quality(tmp_path) == []

    def _run_with_real_skip(cmd: Any, repo_root: Path) -> tuple[int, str]:
        for arg in cmd:
            if isinstance(arg, str) and arg.startswith("--junitxml="):
                xml_path = Path(arg.split("=", 1)[1])
                xml_path.write_text(
                    '<testsuite tests="5" skipped="1" failures="0" errors="0"/>',
                    encoding="utf-8",
                )
                return 0, "4 passed, 1 skipped in 0.05s"
        return 0, "ok"

    monkeypatch.setattr(verify, "_run_tool", _run_with_real_skip)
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
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    assert proc.returncode == 0
    assert "ALL CHECKS PASSED" in proc.stdout


def test_docs_gate_checks_bullet_depth_anchors_case_and_inline_triple_backticks(
    tmp_path: Path,
) -> None:
    (tmp_path / "my file.md").write_text("# Target Heading\n", encoding="utf-8")
    (tmp_path / "doc.md").write_text(
        "# Top\n"
        "- level 1\n"
        "  - level 2\n"
        "    - level 3 invalid\n"
        '```inline code``` [ok](<./my file.md> "Title")\n'
        "[good-anchor](<./my file.md#target-heading>)\n"
        "[bad-anchor](<./my file.md#missing-heading>)\n"
        "[bad-self](#nope)\n"
        "[good-self](#top)\n",
        encoding="utf-8",
    )
    errors = verify.check_docs_gate(tmp_path, ["doc.md", "my file.md"])
    assert any("max 2 levels" in e for e in errors)
    assert any("broken anchor link" in e and "missing-heading" in e for e in errors)
    assert any("broken anchor link" in e and "#nope" in e for e in errors)
    assert not any("my file.md" in e and "broken relative" in e for e in errors)
    assert not any("target-heading" in e for e in errors)
    assert not any("#top" in e for e in errors)


def test_parse_nul_name_status_handles_rename_copy_and_invalid_utf8() -> None:
    raw = b"R100\x00docs/old.md\x00docs/new.md\x00C090\x00a.md\x00b.md\x00"
    assert verify._parse_nul_name_status(raw) == [
        "docs/old.md",
        "docs/new.md",
        "a.md",
        "b.md",
    ]
    assert verify._parse_nul_name_status(b"M\x00\xff\xfe\x00") is None


def test_inspect_junit_xml_edge_cases_and_deselected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert verify._inspect_junit_xml(tmp_path / "missing.xml") == [
        "pytest did not produce junitxml report"
    ]
    bad_xml = tmp_path / "bad.xml"
    bad_xml.write_text("<testsuite", encoding="utf-8")
    assert any(
        "invalid pytest JUnit XML" in e for e in verify._inspect_junit_xml(bad_xml)
    )
    zero_xml = tmp_path / "zero.xml"
    zero_xml.write_text(
        '<testsuite tests="0" skipped="0" failures="0" errors="0"/>',
        encoding="utf-8",
    )
    assert verify._inspect_junit_xml(zero_xml) == ["pytest collected 0 tests"]
    wrapped_ok = tmp_path / "wrapped_ok.xml"
    wrapped_ok.write_text(
        "<testsuites>"
        '<testsuite tests="2" skipped="0" failures="0" errors="0"/>'
        "</testsuites>",
        encoding="utf-8",
    )
    assert verify._inspect_junit_xml(wrapped_ok) == []
    wrapped_fail = tmp_path / "wrapped_fail.xml"
    wrapped_fail.write_text(
        "<testsuites>"
        '<testsuite tests="2" skipped="0" failures="1" errors="0"/>'
        "</testsuites>",
        encoding="utf-8",
    )
    assert verify._inspect_junit_xml(wrapped_fail) == [
        "pytest reported failures=1, errors=0"
    ]
    wrapped_err = tmp_path / "wrapped_err.xml"
    wrapped_err.write_text(
        "<testsuites>"
        '<testsuite tests="2" skipped="0" failures="0" errors="1"/>'
        "</testsuites>",
        encoding="utf-8",
    )
    assert verify._inspect_junit_xml(wrapped_err) == [
        "pytest reported failures=0, errors=1"
    ]

    (tmp_path / "tools").mkdir()
    monkeypatch.setattr(verify, "_resolve_tool", lambda name: f"/usr/bin/{name}")

    def _run_deselected(cmd: Any, repo_root: Path) -> tuple[int, str]:
        for arg in cmd:
            if isinstance(arg, str) and arg.startswith("--junitxml="):
                Path(arg.split("=", 1)[1]).write_text(
                    '<testsuite tests="2" skipped="0" failures="0" errors="0"/>',
                    encoding="utf-8",
                )
                return 0, "2 passed, 1 deselected in 0.05s"
        return 0, "ok"

    monkeypatch.setattr(verify, "_run_tool", _run_deselected)
    assert any("deselected" in e for e in verify.check_python_quality(tmp_path))


def test_check_docs_gate_enforces_requirements_toc_completeness(tmp_path: Path) -> None:
    req_dir = tmp_path / "docs" / "要件定義"
    sub_dir = req_dir / "sub"
    sub_dir.mkdir(parents=True)
    (req_dir / "01_scope.md").write_text("# Scope\n", encoding="utf-8")
    (req_dir / "todo.md").write_text("# Todo\n## section\n", encoding="utf-8")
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

    missing_errors = verify.check_docs_gate(tmp_path, ["docs/要件定義/01_scope.md"])
    assert any(
        "missing required TOC index: docs/要件定義/main.md" in e for e in missing_errors
    )

    (req_dir / "main.md").write_text("- [scope](./01_SCOPE.md)\n", encoding="utf-8")
    case_errors = verify.check_docs_gate(
        tmp_path, ["docs/要件定義/main.md", "docs/要件定義/01_scope.md"]
    )
    assert any(
        "missing TOC entry in docs/要件定義/main.md for: docs/要件定義/01_scope.md" in e
        for e in case_errors
    )


def test_check_docs_gate_requirements_toc_handles_nested_badge_escaped_bang_and_nfd(
    tmp_path: Path,
) -> None:
    import unicodedata
    import urllib.parse

    req_dir = tmp_path / "docs" / "要件定義"
    req_dir.mkdir(parents=True)
    (req_dir / "badge_target.md").write_text("# Badge\n", encoding="utf-8")
    (req_dir / "escaped_target.md").write_text("# Escaped\n", encoding="utf-8")
    (req_dir / "ガイダンス.md").write_text("# Guide\n", encoding="utf-8")
    (req_dir / "img.png").write_bytes(b"png")

    (req_dir / "main.md").write_text(
        "- [![badge](./img.png)](./badge_target.md)\n"
        "- \\![not-an-image](./escaped_target.md)\n"
        "- [guide](./ガイダンス.md)\n",
        encoding="utf-8",
    )
    rel_paths = [
        "docs/要件定義/main.md",
        "docs/要件定義/badge_target.md",
        "docs/要件定義/escaped_target.md",
        "docs/要件定義/ガイダンス.md",
        "docs/要件定義/img.png",
    ]
    assert verify.check_docs_gate(tmp_path, rel_paths) == []

    nfd_quoted = urllib.parse.quote(unicodedata.normalize("NFD", "ガイダンス.md"))
    toc_errors = verify._check_requirements_toc(
        tmp_path,
        ["docs/要件定義/main.md", "docs/要件定義/ガイダンス.md"],
        parsed_index={"docs/要件定義/main.md": [(1, f"- [guide](./{nfd_quoted})")]},
    )
    assert toc_errors == []


def test_check_requirements_toc_fails_closed_when_index_unparsed(
    tmp_path: Path,
) -> None:
    req_dir = tmp_path / "docs" / "要件定義"
    req_dir.mkdir(parents=True)
    (req_dir / "main.md").write_text("# Main\n", encoding="utf-8")
    (req_dir / "01_scope.md").write_text("# Scope\n", encoding="utf-8")

    errors = verify._check_requirements_toc(
        tmp_path,
        ["docs/要件定義/main.md", "docs/要件定義/01_scope.md"],
        parsed_index={},
    )
    assert errors == ["failed to parse required TOC index: docs/要件定義/main.md"]
