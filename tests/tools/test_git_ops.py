"""tools.github_pr.git_ops の安全 Git 操作向け単体・境界値テスト。
認証環境変数注入・Windows GCM バイパス抑止・保護ブランチや強制 push 拒否を検証する。
"""

from __future__ import annotations

import pytest

from tools.github_pr.auth import build_basic_auth_value
from tools.github_pr.git_ops import (
    GITHUB_EXTRAHEADER_KEY,
    GitCommandResult,
    GitOpsError,
    build_authenticated_git_env,
    fetch_remote,
    parse_github_repo_url,
    push_branch,
)


class FakeGitRunner:
    def __init__(self, results: list[GitCommandResult]) -> None:
        self._results = list(results)
        self.calls: list[tuple[list[str], dict[str, str], float]] = []

    def __call__(
        self, args: list[str], *, env: dict[str, str], timeout: float
    ) -> GitCommandResult:
        self.calls.append((args, env, timeout))
        return self._results.pop(0)


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://github.com/minetan1229/milcy_alg_v2.git", "minetan1229/milcy_alg_v2"),
        ("https://github.com/minetan1229/milcy_alg_v2", "minetan1229/milcy_alg_v2"),
        ("https://github.com/o/mygit.git", "o/mygit"),
        ("git@github.com:minetan1229/milcy_alg_v2.git", "minetan1229/milcy_alg_v2"),
        (
            "ssh://git@github.com/minetan1229/milcy_alg_v2.git",
            "minetan1229/milcy_alg_v2",
        ),
    ],
)
def test_parse_github_repo_url_valid(url: str, expected: str) -> None:
    assert parse_github_repo_url(url) == expected


def test_parse_github_repo_url_rejects_non_github_without_leaking_userinfo() -> None:
    secret_url = "https://user:super_secret_pw@gitlab.example.com/o/r.git"
    with pytest.raises(GitOpsError) as exc_info:
        parse_github_repo_url(secret_url)
    assert "super_secret_pw" not in str(exc_info.value)


def test_build_authenticated_git_env_preserves_existing_and_strips_traces() -> None:
    base = {
        "PATH": "/usr/bin",
        "GIT_TRACE": "1",
        "GIT_TRACE_CURL": "1",
        "GIT_CURL_VERBOSE": "1",
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "safe.directory",
        "GIT_CONFIG_VALUE_0": "*",
    }
    env = build_authenticated_git_env("tok_xyz", base_env=base)
    assert "GIT_TRACE" not in env
    assert "GIT_TRACE_CURL" not in env
    assert "GIT_CURL_VERBOSE" not in env
    assert env["GIT_TERMINAL_PROMPT"] == "0"
    assert env["GIT_CONFIG_NOSYSTEM"] == "1"
    assert env["GIT_CONFIG_COUNT"] == "4"
    assert env["GIT_CONFIG_KEY_0"] == "safe.directory"
    assert env["GIT_CONFIG_KEY_1"] == "credential.helper"
    assert env["GIT_CONFIG_VALUE_1"] == ""
    assert env["GIT_CONFIG_KEY_2"] == GITHUB_EXTRAHEADER_KEY
    assert env["GIT_CONFIG_VALUE_2"] == ""
    assert env["GIT_CONFIG_KEY_3"] == GITHUB_EXTRAHEADER_KEY
    assert env["GIT_CONFIG_VALUE_3"] == (
        f"AUTHORIZATION: basic {build_basic_auth_value('tok_xyz')}"
    )


@pytest.mark.parametrize(
    "bad_branch",
    [
        "master",
        "Master",
        "MAIN",
        "Develop",
        "main",
        "develop",
        "--force",
        "+HEAD:feat",
        ":delete-me",
        "",
        "HEAD",
        "head",
        "HeAd/sub",
        "@",
        "@/sub",
        "HEAD~1",
        "feat..bar",
        "feat@{0}",
        "feat^1",
        "feat\\bar",
        "feat*glob",
        "feat?glob",
        "feat[0]",
        "feat]bar",
        "feat//bar",
        "/feat",
        "feat/",
        "feat/.hidden",
        "feat/trailing.",
        "foo.lock/bar",
        "feat.lock",
        "refs/tags/v1",
        "refs/remotes/origin/master",
        "refs/heads/",
        "feat\x00bar",
        "feat\x7fbar",
    ],
)
def test_push_branch_rejects_unsafe_or_protected_branches(bad_branch: str) -> None:
    runner = FakeGitRunner([GitCommandResult(0, "https://github.com/o/r.git\n", "")])
    with pytest.raises(GitOpsError):
        push_branch("tok_xyz", branch=bad_branch, runner=runner)


def test_push_branch_allows_header_prefix_and_uses_explicit_refspec() -> None:
    runner = FakeGitRunner(
        [
            GitCommandResult(0, "https://github.com/o/r.git\n", ""),
            GitCommandResult(0, "refs/heads/HEADER-fix\n", ""),
            GitCommandResult(0, "ok\n", ""),
        ]
    )
    res = push_branch("tok_xyz", branch="HEADER-fix", runner=runner)
    assert res["branch"] == "HEADER-fix"
    assert runner.calls[1][0] == [
        "rev-parse",
        "--verify",
        "--symbolic-full-name",
        "--end-of-options",
        "refs/heads/HEADER-fix",
    ]
    assert runner.calls[2][0] == [
        "push",
        "-u",
        "--",
        "origin",
        "refs/heads/HEADER-fix:refs/heads/HEADER-fix",
    ]


def test_push_branch_rejects_symbolic_ref_alias_to_protected_branch() -> None:
    runner = FakeGitRunner(
        [
            GitCommandResult(0, "https://github.com/o/r.git\n", ""),
            GitCommandResult(0, "refs/heads/master\n", ""),
        ]
    )
    with pytest.raises(GitOpsError, match="unexpected ref"):
        push_branch("tok_xyz", branch="alias-branch", runner=runner)


def test_push_branch_rejects_ssh_and_unsafe_remote_urls() -> None:
    for bad_url in (
        "git@github.com:o/r.git\n",
        "http://github.com/o/r.git\n",
        "https://user:pass@github.com/o/r.git\n",
        "https://@github.com/o/r.git\n",
        "https://github.com:8443/o/r.git\n",
        "https://github.com:abc/o/r.git\n",
        "https://github.com/o/r.git?foo=1\n",
        "https://github.com/o/r.git?\n",
        "https://github.com/o/r.git#frag\n",
    ):
        runner = FakeGitRunner([GitCommandResult(0, bad_url, "")])
        with pytest.raises(GitOpsError):
            push_branch("tok_xyz", branch="feat/test", runner=runner)


def test_push_branch_masks_secret_in_error_output() -> None:
    token = "pat_secret_12345"
    b64 = build_basic_auth_value(token)
    runner = FakeGitRunner(
        [
            GitCommandResult(0, "https://github.com/o/r.git\n", ""),
            GitCommandResult(0, "refs/heads/feat/test\n", ""),
            GitCommandResult(1, "", f"fatal: auth failed for {token} and {b64}"),
        ]
    )
    with pytest.raises(GitOpsError) as exc_info:
        push_branch(token, branch="feat/test", runner=runner)
    msg = str(exc_info.value)
    assert token not in msg
    assert b64 not in msg


def test_fetch_remote_success() -> None:
    runner = FakeGitRunner(
        [
            GitCommandResult(0, "https://github.com/o/r.git\n", ""),
            GitCommandResult(0, "", "From https://github.com/o/r"),
        ]
    )
    res = fetch_remote("tok_xyz", remote="origin", refspec="master", runner=runner)
    assert res["remote"] == "origin"
    assert res["refspec"] == "master"
    assert runner.calls[1][0] == ["fetch", "--", "origin", "master"]


def test_push_branch_rejects_refs_heads_protected_and_invalid_timeout() -> None:
    for ref in ("refs/heads/master", "refs/heads/main", "refs/heads/develop"):
        runner = FakeGitRunner(
            [GitCommandResult(0, "https://github.com/o/r.git\n", "")]
        )
        with pytest.raises(GitOpsError, match="protected"):
            push_branch("tok_xyz", branch=ref, runner=runner)

    with pytest.raises(ValueError, match="timeout"):
        push_branch("tok_xyz", branch="feat/a", timeout=0.0, runner=FakeGitRunner([]))


def test_mask_occurs_before_truncation_at_output_boundary() -> None:
    from tools.github_pr.git_ops import MAX_OUTPUT_CHARS

    token = "pat_boundary_secret_token_999"
    prefix = "x" * (MAX_OUTPUT_CHARS - 5)
    runner = FakeGitRunner(
        [
            GitCommandResult(0, "https://github.com/o/r.git\n", ""),
            GitCommandResult(0, "refs/heads/feat/a\n", ""),
            GitCommandResult(1, "", prefix + token + "tail"),
        ]
    )
    with pytest.raises(GitOpsError) as exc_info:
        push_branch(token, branch="feat/a", runner=runner)
    assert "pat_boundary" not in str(exc_info.value)


def test_build_authenticated_git_env_rejects_bad_config_count() -> None:
    with pytest.raises(GitOpsError, match="integer"):
        build_authenticated_git_env("tok", base_env={"GIT_CONFIG_COUNT": "abc"})
    with pytest.raises(GitOpsError, match="non-negative"):
        build_authenticated_git_env("tok", base_env={"GIT_CONFIG_COUNT": "-1"})


def test_remote_url_error_masks_token_in_push_and_fetch() -> None:
    token = "pat_remote_err_secret_123"
    runner_push = FakeGitRunner(
        [GitCommandResult(2, "", f"fatal: bad remote with {token}")]
    )
    with pytest.raises(GitOpsError) as exc_push:
        push_branch(token, branch="feat/a", runner=runner_push)
    assert token not in str(exc_push.value)
    assert "***" in str(exc_push.value)

    runner_fetch = FakeGitRunner(
        [GitCommandResult(2, "", f"fatal: bad remote with {token}")]
    )
    with pytest.raises(GitOpsError) as exc_fetch:
        fetch_remote(token, runner=runner_fetch)
    assert token not in str(exc_fetch.value)
    assert "***" in str(exc_fetch.value)
