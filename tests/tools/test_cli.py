"""tools/pr_ops.py CLI エントリポイントの動作および境界値テスト。
直接起動・例外時の秘密マスク・標準入力読込・部分成功時の出力契約を検証する。
"""

from __future__ import annotations

import io
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from tools import pr_ops
from tools.github_pr.api import GitHubApiError
from tools.github_pr.merge_guard import ProtectedPathMergeError


def test_cli_direct_script_help_runs() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    proc = subprocess.run(
        [sys.executable, str(repo_root / "tools" / "pr_ops.py"), "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert "list-prs" in proc.stdout
    assert "push" in proc.stdout


def test_cli_masks_secret_on_error_without_traceback(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    secret = "pat_live_secret_98765"
    monkeypatch.setenv("GITHUB_TOKEN", secret)

    def _boom(args: Any, token: str) -> Any:
        raise RuntimeError(f"failed with {token}")

    monkeypatch.setattr(pr_ops, "_dispatch", _boom)
    code = pr_ops.main(["--repo", "o/r", "list-prs"])
    captured = capsys.readouterr()
    assert code == 1
    assert secret not in captured.err
    assert "Traceback" not in captured.err
    assert "***" in captured.err


def test_cli_body_file_stdin_and_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "tok_test")
    captured_bodies: list[str] = []

    def _fake_comment(client: Any, repo: str, pr: int, body: str) -> dict[str, Any]:
        captured_bodies.append(body)
        return {
            "id": 1,
            "html_url": "https://github.com/o/r/pull/1",
            "created_at": "2026-12-30T00:00:00Z",
        }

    monkeypatch.setattr(pr_ops, "comment_pr", _fake_comment)
    monkeypatch.setattr(sys, "stdin", io.StringIO("from stdin"))
    assert (
        pr_ops.main(["--repo", "o/r", "comment", "--pr", "1", "--body-file", "-"]) == 0
    )

    body_path = tmp_path / "msg.md"
    body_path.write_text("from file", encoding="utf-8")
    assert (
        pr_ops.main(
            ["--repo", "o/r", "comment", "--pr", "1", "--body-file", str(body_path)]
        )
        == 0
    )
    assert captured_bodies == ["from stdin", "from file"]
    out_lines = [line for line in capsys.readouterr().out.splitlines() if line.strip()]
    assert json.loads("\n".join(out_lines[:5]))["id"] == 1


def test_cli_create_partial_success_reports_created_pr(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "tok_test")

    def _fake_create(*args: Any, **kwargs: Any) -> dict[str, Any]:
        return {
            "number": 42,
            "html_url": "https://github.com/o/r/pull/42",
            "state": "open",
            "draft": False,
            "head_sha": "a" * 40,
        }

    def _fail_labels(*args: Any, **kwargs: Any) -> list[str]:
        raise GitHubApiError("HTTP 422 invalid label", status=422)

    monkeypatch.setattr(pr_ops, "create_pr", _fake_create)
    monkeypatch.setattr(pr_ops, "add_labels", _fail_labels)
    code = pr_ops.main(
        [
            "--repo",
            "o/r",
            "create",
            "--title",
            "New PR",
            "--head",
            "feat/a",
            "--labels",
            "nonexistent",
        ]
    )
    captured = capsys.readouterr()
    assert code == 1
    assert "Partial success" in captured.err
    assert "#42" in captured.err
    assert "https://github.com/o/r/pull/42" in captured.err


def test_cli_close_partial_success_and_invalid_timeout(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "tok_test")

    def _fake_comment(*args: Any, **kwargs: Any) -> dict[str, Any]:
        return {
            "id": 77,
            "html_url": "https://github.com/o/r/pull/3#c77",
            "created_at": "2026-12-30T00:00:00Z",
        }

    def _fail_close(*args: Any, **kwargs: Any) -> dict[str, Any]:
        raise GitHubApiError("HTTP 403 forbidden", status=403)

    monkeypatch.setattr(pr_ops, "comment_pr", _fake_comment)
    monkeypatch.setattr(pr_ops, "close_pr", _fail_close)
    code = pr_ops.main(["--repo", "o/r", "close", "--pr", "3", "--body", "bye"])
    err = capsys.readouterr().err
    assert code == 1
    assert "Partial success" in err
    assert "id=77" in err

    code2 = pr_ops.main(["--repo", "o/r", "--timeout", "0", "list-prs"])
    err2 = capsys.readouterr().err
    assert code2 == 1
    assert "timeout" in err2


def test_cli_accepts_global_flags_after_subcommand(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "tok_test")
    monkeypatch.setattr(pr_ops, "list_open_prs", lambda *a, **kw: [{"number": 10}])
    code = pr_ops.main(["list-prs", "--repo", "o/r", "--compact"])
    assert code == 0
    assert capsys.readouterr().out.strip() == '[{"number":10}]'


def test_cli_create_posts_coderabbit_review_comment_by_default(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "tok_test")
    posted: list[tuple[str, int, str]] = []

    def _fake_create(*args: Any, **kwargs: Any) -> dict[str, Any]:
        return {
            "number": 12,
            "html_url": "https://github.com/o/r/pull/12",
            "state": "open",
            "draft": False,
            "head_sha": "b" * 40,
        }

    def _fake_comment(client: Any, repo: str, pr: int, body: str) -> dict[str, Any]:
        posted.append((repo, pr, body))
        return {
            "id": 901,
            "html_url": "https://github.com/o/r/pull/12#issuecomment-901",
            "created_at": "2026-12-30T00:00:00Z",
        }

    monkeypatch.setattr(pr_ops, "create_pr", _fake_create)
    monkeypatch.setattr(pr_ops, "comment_pr", _fake_comment)

    code = pr_ops.main(
        ["--repo", "o/r", "create", "--title", "New PR", "--head", "feat/cr"]
    )
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["number"] == 12
    assert payload["coderabbit_review_comment_id"] == 901
    assert posted == [("o/r", 12, "@coderabbitai review")]


@pytest.mark.parametrize(
    "extra_flag",
    ["--draft", "--no-coderabbit-review"],
)
def test_cli_create_skips_coderabbit_review_when_draft_or_disabled(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    extra_flag: str,
) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "tok_test")
    called = False

    def _fake_create(*args: Any, **kwargs: Any) -> dict[str, Any]:
        return {
            "number": 13,
            "html_url": "https://github.com/o/r/pull/13",
            "state": "open",
            "draft": extra_flag == "--draft",
            "head_sha": "c" * 40,
        }

    def _fail_if_called(*args: Any, **kwargs: Any) -> dict[str, Any]:
        nonlocal called
        called = True
        raise AssertionError("comment_pr should not be called")

    monkeypatch.setattr(pr_ops, "create_pr", _fake_create)
    monkeypatch.setattr(pr_ops, "comment_pr", _fail_if_called)

    code = pr_ops.main(
        [
            "--repo",
            "o/r",
            "create",
            "--title",
            "Skip CR",
            "--head",
            "feat/skip",
            extra_flag,
        ]
    )
    assert code == 0
    assert called is False
    payload = json.loads(capsys.readouterr().out)
    assert "coderabbit_review_comment_id" not in payload


def test_cli_create_partial_success_when_coderabbit_comment_fails(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "tok_test")

    def _fake_create(*args: Any, **kwargs: Any) -> dict[str, Any]:
        return {
            "number": 44,
            "html_url": "https://github.com/o/r/pull/44",
            "state": "open",
            "draft": False,
            "head_sha": "d" * 40,
        }

    def _fail_comment(*args: Any, **kwargs: Any) -> dict[str, Any]:
        raise GitHubApiError("HTTP 403 forbidden", status=403)

    monkeypatch.setattr(pr_ops, "create_pr", _fake_create)
    monkeypatch.setattr(pr_ops, "comment_pr", _fail_comment)

    code = pr_ops.main(
        ["--repo", "o/r", "create", "--title", "Fail CR", "--head", "feat/fail"]
    )
    captured = capsys.readouterr()
    assert code == 1
    assert "Partial success" in captured.err
    assert "#44" in captured.err
    assert "https://github.com/o/r/pull/44" in captured.err
    assert "CodeRabbit" in captured.err


def test_cli_merge_returns_exit_1_when_protected_path_blocked(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "tok_secret_merge")

    def _fail_merge(*args: Any, **kwargs: Any) -> dict[str, Any]:
        raise ProtectedPathMergeError(
            "Refused automated merge of PR #5: protected/evaluation path(s) modified "
            "(tools/pr_ops.py [evaluation_or_governance])."
        )

    monkeypatch.setattr(pr_ops, "merge_pr", _fail_merge)
    code = pr_ops.main(["--repo", "o/r", "merge", "--pr", "5", "--sha", "a" * 40])
    captured = capsys.readouterr()
    assert code == 1
    assert "Refused automated merge" in captured.err
    assert "Traceback" not in captured.err
    assert "tok_secret_merge" not in captured.err
